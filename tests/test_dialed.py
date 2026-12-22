"""Tests für Dialed. Start: python -m pytest tests -q  (siehe README)"""
import functools, http.server, json, math, threading
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
KEY = 'espresso-tagebuch-v2'
OLD = 'espresso-tagebuch-v1'
TABS = ['shot', 'eval', 'sim', 'beans']


class Handler(http.server.SimpleHTTPRequestHandler):
    fail = False      # True: Server antwortet mit 500
    patch = None      # ersetzt den Titel in index.html (simuliertes Update)

    def log_message(self, *a): pass

    def do_GET(self):
        if Handler.fail:
            self.send_error(500); return
        if Handler.patch and self.path in ('/', '/index.html'):
            body = (ROOT / 'index.html').read_text('utf8').replace('<title>Dialed</title>', '<title>%s</title>' % Handler.patch).encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(body))); self.end_headers()
            self.wfile.write(body); return
        super().do_GET()


@pytest.fixture(scope='session')
def base():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d/' % srv.server_port
    srv.shutdown()


@pytest.fixture(scope='session')
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
        yield b
        b.close()


class App:
    def __init__(self, browser, base):
        self.browser, self.base, self.ctxs, self.errors = browser, base, [], []

    def open(self, data=None, now=None, old=None, raw=None, init=None, **kw):
        opts = dict(viewport={'width': 412, 'height': 915}, has_touch=True, is_mobile=True, device_scale_factor=2,
                    locale='de-DE', timezone_id='Europe/Berlin')
        opts.update(kw)
        ctx = self.browser.new_context(**opts)
        self.ctxs.append(ctx)
        ctx.route('**/cdn.jsdelivr.net/**', lambda r: r.fulfill(status=200, content_type='text/css', body=''))
        seed = {}
        if data is not None: seed[KEY] = json.dumps(data)
        if raw is not None: seed[KEY] = raw
        if old is not None: seed[OLD] = json.dumps(old)
        ctx.add_init_script('if(!localStorage.getItem("_seed")){localStorage.setItem("_seed","1");var s=%s;for(var k in s)localStorage.setItem(k,s[k]);}' % json.dumps(seed))
        if init: ctx.add_init_script(init)
        p = ctx.new_page()
        p.on('pageerror', lambda e: self.errors.append(str(e)))
        p.set_default_timeout(5000)
        if now:
            p.clock.install(time=now)
        p.goto(self.base)
        return p


@pytest.fixture
def app(browser, base):
    a = App(browser, base)
    yield a
    for c in a.ctxs: c.close()
    Handler.fail = False; Handler.patch = None
    assert a.errors == []


def store(p): return json.loads(p.evaluate('localStorage.getItem("%s")' % KEY) or '{}')
def tab(p, v): p.click('nav.tabs button[data-v=%s]' % v)
def toast(p): return p.inner_text('#toast')
def open_prep(p):
    if not p.is_visible('#prepFields'): p.click('#prepToggle')
def hist(p):
    tab(p, 'eval')
    if not p.evaluate('document.getElementById("histDetails").open'): p.click('#histSummary')
def fill(p, **kw):
    open_prep(p)
    for k, v in kw.items(): p.fill('#' + k, str(v))
def imp(p, obj, raw=None):
    p.set_input_files('#imp', {'name': 'x.json', 'mimeType': 'application/json', 'buffer': (raw if raw is not None else json.dumps(obj)).encode()})
    p.wait_for_selector('#toast:not([hidden])')
def shot(i=1, **kw):
    s = dict(id='s%d' % i, date='2026-12-%02dT08:%02d' % (1 + (i // 60) % 28, i % 60), beanId='b1', onSince='07:20', reheated=False, tempLevel='I', puck='feucht',
             sour=0, sweet=3, body=3, score=4, note='', shotNo=1, grind=10, dose=18, firstDrop=8, pressure=6, endTime=28, yield_=36, maxTemp=93, peakPressure=9)
    s.update(kw); s['yield'] = s.pop('yield_'); return s
def bean(i=1, **kw):
    b = dict(id='b%d' % i, name='Bohne %d' % i, roaster='Röster', level='mittel', origin='Brasilien', process='natural', flavor='Kakao, Nuss', roast='2026-11-20', opened='', price=25, rating=None, notes='')
    b.update(kw); return b
def data(shots=(), beans=None): return dict(shots=list(shots), beans=[bean()] if beans is None else beans, meta=dict(model=None, profile=None))
def no_nan(p):
    for v in TABS:
        tab(p, v)
        html = p.evaluate('document.querySelector("main").innerHTML')
        for bad in ('NaN', 'undefined', 'Infinity', '>null'):
            assert bad not in html, (v, bad, html[max(0, html.find(bad) - 80):html.find(bad) + 40])


# ---------- Start, Shots ----------
@pytest.mark.parametrize('scheme', ['light', 'dark'])
def test_leerer_start(app, scheme):
    p = app.open(color_scheme=scheme)
    no_nan(p)
    assert p.evaluate('document.documentElement.scrollWidth') <= 412
    assert 'Noch kein Shot' in (tab(p, 'eval') or p.inner_text('#hero'))

def test_shot_anlegen_aendern_loeschen(app):
    p = app.open(data())
    open_prep(p); p.select_option('#bean', 'b1')
    fill(p, grind='10', dose='18', endTime='28', firstDrop='8')
    p.fill('#yield', '36'); p.click('#saveBtn')
    s = store(p)['shots']
    assert len(s) == 1 and s[0]['yield'] == 36 and s[0]['beanId'] == 'b1' and s[0]['date']
    p.click('#heroEdit'); p.fill('#endTime', '30'); p.click('#saveBtn')
    s2 = store(p)['shots']
    assert len(s2) == 1 and s2[0]['id'] == s[0]['id'] and s2[0]['endTime'] == 30
    hist(p); p.on('dialog', lambda d: d.accept()); p.click('[data-del]')
    assert store(p)['shots'] == []
    p.reload(); no_nan(p)

def test_pflichtfelder(app):
    p = app.open(data()); p.click('#saveBtn')
    assert 'Es fehlt' in toast(p) and not store(p).get('shots')

def test_vorbereitung_klappt_ein(app):
    p = app.open(data([shot(1, date='2026-12-22T08:00')]), now='2026-12-22T08:30:00+01:00')
    assert p.is_visible('#prepSummary') and not p.is_visible('#prepFields')
    p.click('#prepToggle')
    assert p.is_visible('#prepFields') and not p.is_visible('#prepSummary')

def test_aendern_behaelt_fremde_felder(app):
    """legacyId, unbekannte Bohne und leere Bewertung dürfen beim Ändern nicht verloren gehen oder erfunden werden."""
    s = shot(1, legacyId='77', beanId='weg', beanName='Alte Bohne', score=None, sweet=None, extra='x')
    p = app.open(data([s]), old=[{'id': 77, 'dose': 18, 'yield': 36, 'time': 28, 'date': s['date']}])
    tab(p, 'eval'); p.click('#heroEdit'); p.fill('#note', 'neu'); p.click('#saveBtn')
    n = store(p)['shots'][0]
    assert n['note'] == 'neu' and n['extra'] == 'x'
    assert n.get('legacyId') == '77' and n['beanId'] == 'weg' and n['beanName'] == 'Alte Bohne'
    assert n['score'] is None and n['sweet'] is None
    assert p.evaluate('document.getElementById("migrate").hidden')

def test_loeschen_waehrend_aendern(app):
    p = app.open(data([shot(1), shot(2)])); p.on('dialog', lambda d: d.accept())
    tab(p, 'eval'); p.click('#heroEdit'); hist(p); p.click('[data-del=s2]'); tab(p, 'shot')
    assert p.inner_text('#formTitle') == 'Neuer Shot'

def test_negativer_mahlgrad(app):
    p = app.open(data()); fill(p, grind='-2', dose='18', endTime='28'); p.fill('#yield', '36')
    assert '3,0 über Nullpunkt' in p.inner_text('#grindHint')
    p.click('#saveBtn'); assert store(p)['shots'][0]['grind'] == -2
    no_nan(p); tab(p, 'sim')
    assert p.input_value('#sl-grind') == '-2'

@pytest.mark.parametrize('locale', ['de-DE', 'en-US'])
def test_komma(app, locale):
    p = app.open(data(), locale=locale); open_prep(p)
    for k, v in dict(grind='9,5', dose='18,2', endTime='27,5', firstDrop='7,5').items():
        p.fill('#' + k, ''); p.click('#' + k); p.keyboard.type(v)
    p.fill('#yield', ''); p.click('#yield'); p.keyboard.type('36,4')
    p.click('#saveBtn'); s = store(p)['shots'][0]
    assert (s['grind'], s['dose'], s['endTime'], s['firstDrop'], s['yield']) == (9.5, 18.2, 27.5, 7.5, 36.4)
    p.click('#heroEdit'); assert p.input_value('#dose') == '18,2'
    p.click('[data-step=dose][data-d="0.1"]'); p.click('#saveBtn')
    assert store(p)['shots'][0]['dose'] == 18.3

@pytest.mark.parametrize('field,val', [('dose', '0'), ('dose', '-18'), ('yield', '0'), ('yield', '99999'), ('endTime', '0'), ('endTime', '-3'), ('endTime', '10000'), ('firstDrop', '50'), ('maxTemp', '900'), ('pressure', '-1')])
def test_absurde_werte_abgelehnt(app, field, val):
    p = app.open(data()); fill(p, dose='18', endTime='28'); p.fill('#yield', '36'); p.fill('#' + field, val)
    p.click('#saveBtn')
    assert not store(p).get('shots') and p.is_visible('#toast')

def test_gespeicherte_absurde_zeit_friert_nicht_ein(app):
    p = app.open(data([shot(1, endTime=3000000)])); tab(p, 'eval')
    assert p.evaluate('document.querySelectorAll("#hero line").length') < 200
    no_nan(p)

@pytest.mark.parametrize('n', [1, 2, 200])
def test_anzahl_shots(app, n):
    p = app.open(data([shot(i, grind=8 + i % 5, endTime=22 + i % 15, sour=i % 5 - 2) for i in range(1, n + 1)]))
    no_nan(p); hist(p)
    assert p.locator('#tbl tr').count() == n + 1
    for o in p.evaluate('[...document.getElementById("colorBy").options].map(o=>o.value)'):
        p.select_option('#colorBy', o); assert 'NaN' not in p.inner_html('#legend')

def test_unvollstaendige_alte_shots(app):
    p = app.open(data([dict(id='a', dose=18), dict(id='b', date='2026-12-01T08:00', dose=18, sour=-1, **{'yield': 36})], []))
    no_nan(p); tab(p, 'eval')
    assert 'ist schnell' not in p.inner_text('#hero') and 'Sauer und schnell' not in p.inner_text('#hero')


# ---------- Zeit ----------
def test_app_bleibt_ueber_nacht_offen(app):
    p = app.open(data([shot(1, date='2026-12-21T08:00')]), now='2026-12-21T23:50:00+01:00')
    assert p.input_value('#date') == '2026-12-21T23:50' and p.input_value('#shotNo') == '2'
    p.clock.fast_forward('08:00:00')
    p.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
    assert p.input_value('#date') == '2026-12-22T07:50' and p.input_value('#shotNo') == '1'

def test_datum_laeuft_bis_shot_mit(app):
    """App um 7:00 offen, Maschine an 7:05, Shot um 7:40: Aufheizzeit 35 min, nicht 1435."""
    p = app.open(data(), now='2026-12-21T07:00:00+01:00')
    p.clock.fast_forward('40:00')
    fill(p, onSince='07:05', dose='18', endTime='28')
    assert '35 min' in p.inner_text('#heatHint')
    p.fill('#yield', '36'); p.click('#saveBtn')
    assert store(p)['shots'][0]['date'] == '2026-12-21T07:40'

def test_eigenes_datum_bleibt(app):
    p = app.open(data(), now='2026-12-21T07:00:00+01:00')
    fill(p, date='2026-12-20T09:15', dose='18', endTime='28'); p.fill('#yield', '36'); p.click('#saveBtn')
    assert store(p)['shots'][0]['date'] == '2026-12-20T09:15'

def test_zwei_shots_gleiche_minute(app):
    p = app.open(data(), now='2026-12-21T07:00:00+01:00')
    fill(p, dose='18', endTime='28'); p.fill('#yield', '36'); p.click('#saveBtn'); tab(p, 'shot')
    assert p.input_value('#shotNo') == '2'

@pytest.mark.parametrize('date,on,warm', [('2026-12-22T00:20', '23:50', '30'), ('2026-12-21T08:00', '07:20', '40'), ('2026-12-21T08:00', '08:01', '0')])
def test_aufheizzeit(app, date, on, warm):
    p = app.open(data([shot(1, date=date, onSince=on)])); hist(p)
    assert p.locator('#tbl tr:nth-child(2) td:nth-child(13)').inner_text() == warm

@pytest.mark.parametrize('tz', ['Europe/Berlin', 'America/Los_Angeles', 'Asia/Tokyo'])
def test_roestalter_kurz_nach_mitternacht(app, tz):
    p = app.open(data([shot(1, date='2026-12-06T00:30')], [bean(roast='2026-12-05')]), timezone_id=tz); tab(p, 'eval')
    assert 'Bohne erst 1 Tage alt' in p.inner_text('#hero')

def test_neue_packung_macht_alte_shots_nicht_negativ(app):
    p = app.open(data([shot(1)], [bean(roast='2026-12-20', opened='2026-12-21')])); tab(p, 'eval')
    assert '-' not in p.inner_text('.advice ul').replace('−', '-')
    p.select_option('#colorBy', 'roastDays'); assert '-' not in p.inner_text('#legend')


# ---------- Bohnen ----------
def test_bohne_anlegen_aendern_loeschen(app):
    p = app.open(data([], [])); p.on('dialog', lambda d: d.accept()); tab(p, 'beans'); p.click('#beanFormTitle')
    p.fill('#bName', 'Guji'); p.fill('#bPrice', '32,50'); p.fill('#bRoast', '2026-12-05'); p.click('#beanForm [type=submit]')
    b = store(p)['beans'][0]; assert b['name'] == 'Guji' and b['price'] == 32.5
    p.click('[data-bedit]'); p.fill('#bOrigin', 'Äthiopien'); p.click('#beanForm [type=submit]')
    b2 = store(p)['beans']; assert len(b2) == 1 and b2[0]['origin'] == 'Äthiopien' and b2[0]['id'] == b['id'] and b2[0]['price'] == 32.5
    p.click('[data-bedit]'); p.click('[data-bdel]')
    assert store(p)['beans'] == [] and p.inner_text('#beanFormTitle') == 'Bohne selbst anlegen'

def test_bohne_mit_shots_nicht_loeschbar(app):
    p = app.open(data([shot(1)])); tab(p, 'beans')
    assert p.locator('[data-bdel]').count() == 0 and p.locator('[data-bedit]').count() == 1


# ---------- Import / Export / Speicher ----------
def test_export_und_reimport(app):
    d = data([shot(1), shot(2)], [bean(notes='meine Notiz', rating=4)]); p = app.open(d); hist(p)
    with p.expect_download() as dl: p.click('#exp')
    txt = Path(dl.value.path()).read_text('utf8'); e = json.loads(txt)
    assert e['app'] == 'dialed' and len(e['shots']) == 2
    imp(p, None, txt); p.wait_for_timeout(100)
    s = store(p); assert s['beans'] == d['beans'] and sorted(s['shots'], key=lambda x: x['id']) == d['shots']
    q = app.open(); imp(q, None, txt); q.wait_for_timeout(100)
    assert len(store(q)['shots']) == 2 and store(q)['beans'] == d['beans']

@pytest.mark.parametrize('err,dl', [('NotAllowedError', True), ('AbortError', False)])
def test_export_wenn_teilen_nicht_geht(app, err, dl):
    p = app.open(data([shot(1)]), init='navigator.canShare=()=>true;navigator.share=()=>Promise.reject(new DOMException("x","%s"));' % err)
    got = []; p.on('download', lambda d: got.append(d.suggested_filename)); hist(p); p.click('#exp'); p.wait_for_timeout(400)
    assert bool(got) == dl

def test_import_leere_felder_ueberschreiben_nichts(app):
    p = app.open(data([], [bean(notes='meine Notiz', rating=4)]))
    imp(p, dict(app='dialed', beans=[dict(id='b1', name='Bohne 1', notes='', rating=None, origin='  ', variety='Bourbon', price='28,5')], shots=[], meta={'model': None, 'profile': {}}))
    b = store(p)['beans'][0]
    assert (b['notes'], b['rating'], b['origin'], b['variety'], b['price']) == ('meine Notiz', 4, 'Brasilien', 'Bourbon', 28.5)

@pytest.mark.parametrize('raw', ['{kaputt', '', 'null', '[]', '{"foo":1}', '{"beans":[{"id":"x","name":"X"}],"shots":{"a":1}}', '"text"'])
def test_kaputte_importdatei(app, raw):
    d = data([shot(1)]); p = app.open(d); imp(p, None, raw); p.wait_for_timeout(50)
    assert 'kein gültiger Export' in toast(p) and store(p) == d

def test_import_mit_text_statt_zahlen(app):
    p = app.open(data()); x = shot(1, dose='18', endTime='28,5', shotNo='1', sour='-1', score='4', onSince=720, note=5); x['yield'] = '36'
    imp(p, dict(app='dialed', beans=[], shots=[x, None, 'x', {'id': 's9'}])); no_nan(p)
    s = [y for y in store(p)['shots'] if y['id'] == 's1'][0]
    assert s['dose'] == 18 and s['endTime'] == 28.5 and s['sour'] == -1

def test_import_200_shots_schnell(app):
    p = app.open(data()); t = p.evaluate('performance.now()')
    p.context.new_cdp_session(p).send('Emulation.setCPUThrottlingRate', {'rate': 6})
    p.evaluate('()=>{window.saves=0;const s=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){saves++;return s.call(this,k,v);};}')
    imp(p, dict(app='dialed', beans=[], shots=[shot(i) for i in range(1, 201)]))
    assert p.evaluate('saves') == 1
    ms = p.evaluate('performance.now()') - t
    assert len(store(p)['shots']) == 200 and ms < 2000, ms

def test_xss(app):
    evil = '<img src=x onerror="window.pwned=1">"\''
    s = shot(1, note=evil, puck=evil, beanName=evil, id='s"><img src=x onerror="window.pwned=1">', shotNo=evil, sweet=evil, body=evil, score=evil, sour=evil, tempLevel=evil)
    p = app.open(data([], []))
    imp(p, dict(app='dialed', beans=[bean(name=evil, notes=evil, roaster=evil, origin=evil, flavor=evil, url='javascript:alert(1)', id=evil), bean(2, name=evil, rating=evil, level=evil)],
                shots=[s, shot(2, beanId=evil)], meta={'model': {'note': evil, 'updated': evil}, 'profile': {'text': evil, 'next': [evil], 'updated': evil}}))
    for v in TABS: tab(p, v)
    hist(p)
    for o in ('bean', 'score', 'shotNo'): p.select_option('#colorBy', o)
    p.wait_for_timeout(200)
    assert p.evaluate('window.pwned') is None and p.locator('main img').count() == 0 and p.locator('a[href^=javascript]').count() == 0

FULL = 'var _s=Storage.prototype.setItem;window.full=false;Storage.prototype.setItem=function(k,v){if(window.full)throw new DOMException("voll","QuotaExceededError");return _s.call(this,k,v);};'
def test_voller_speicher(app):
    p = app.open(data([shot(1)]), init=FULL); p.evaluate('window.full=true')
    fill(p, dose='18', endTime='28'); p.fill('#yield', '36'); p.click('#saveBtn')
    assert 'Nicht gespeichert' in toast(p)
    assert 'warn' in p.get_attribute('#sync', 'class')
    hist(p); assert p.locator('#tbl tr').count() == 3
    p.evaluate('window.full=false'); p.click('#heroEdit'); p.click('#saveBtn')
    assert 'warn' not in (p.get_attribute('#sync', 'class') or '') and len(store(p)['shots']) == 2

def test_defekter_speicher_wird_nicht_ueberschrieben(app):
    p = app.open(raw='{"shots":[{"id":"s1"')
    assert 'warn' in p.get_attribute('#sync', 'class')
    fill(p, dose='18', endTime='28'); p.fill('#yield', '36'); p.click('#saveBtn')
    assert '{"shots":[{"id":"s1"' in p.evaluate('Object.values(localStorage)')

def test_zwei_fenster_ueberschreiben_sich_nicht(app):
    p = app.open(data([shot(1)])); q = p.context.new_page(); q.goto(app.base)
    fill(q, dose='18', endTime='28'); q.fill('#yield', '36'); q.click('#saveBtn'); p.wait_for_timeout(200)
    fill(p, dose='18', endTime='29'); p.fill('#yield', '37'); p.click('#saveBtn')
    assert len(store(p)['shots']) == 3

def test_migration_v1_ohne_doppelte_bohnen(app):
    p = app.open(old=[dict(id=i, date='2026-12-0%dT08:00' % i, bean='Guji', dose=18, time=28, grind=10, taste=-1, puck='ok', **{'yield': 36}) for i in (1, 2, 3)])
    hist(p); p.click('#migrate'); p.wait_for_timeout(100); s = store(p)
    assert len(s['shots']) == 3 and len(s['beans']) == 1 and {x['beanId'] for x in s['shots']} == {s['beans'][0]['id']}


# ---------- Rechnungen ----------
@pytest.mark.parametrize('dose,out,fd,end,sour,sweet,body,puck,ratio,flow,ey,tds', [
    # von Hand: 36/18=2,0; 36/(28-8)=1,80; EY=20; TDS=20/2=10
    (18, 36, 8, 28, 0, 3, 3, 'feucht', '1:2,0', '1,80', 20.0, 10.0),
    # 40/16=2,5; 40/16=2,50; EY=20-1,25-5*0,12-0,15=18,0; TDS=18/2,5*(1-0,035)=6,948
    (16, 40, 7, 23, -1, 2, 2, 'feucht', '1:2,5', '2,50', 18.0, 6.948),
    # 30,6/18=1,7; 30,6/30=1,02; EY=20+2,5+8*0,12+0,3-0,3=23,46; TDS=23,46/1,7*1,07=14,766
    (18, 30.6, 10, 40, 2, 5, 5, 'nass', '1:1,7', '1,02', 23.46, 14.766)])
def test_ratio_fluss_extraktion(app, dose, out, fd, end, sour, sweet, body, puck, ratio, flow, ey, tds):
    p = app.open(data([shot(1, dose=dose, yield_=out, firstDrop=fd, endTime=end, sour=sour, sweet=sweet, body=body, puck=puck)]),
                 init='window.arcs=[];var a=CanvasRenderingContext2D.prototype.arc;CanvasRenderingContext2D.prototype.arc=function(x,y,r){arcs.push([x,y,r]);return a.apply(this,arguments);};')
    hist(p); td = p.locator('#tbl tr:nth-child(2) td')
    assert td.nth(6).inner_text() == ratio and td.nth(10).inner_text() == flow
    x, y, _ = p.evaluate('arcs[arcs.length-1]')
    w, h = p.evaluate('[document.getElementById("chart").clientWidth,document.getElementById("chart").clientHeight]')
    cl = lambda v, a, b: max(a, min(b, v))
    assert x == pytest.approx(58 + (cl(ey, 16, 24) - 16) / 8 * (w - 72), abs=.2)
    assert y == pytest.approx(10 + (12 - cl(tds, 7, 12)) / 5 * (h - 52), abs=.2)

def test_extraktion_als_schaetzung(app):
    p = app.open(data([shot(1)])); tab(p, 'eval')
    assert 'geschätzt' in p.inner_text('#v-eval') and 'Refraktometer' in p.inner_text('#v-eval')

def test_statistik_modell_gegen_unabhaengige_rechnung(app):
    """Bayes-Regression der Zeit für 6 Shots, hier mit eigenem Gauss-Löser nachgerechnet."""
    g = [(8, 38), (9, 33), (10, 29), (11, 24), (12, 20), (10, 27)]
    p = app.open(data([shot(i + 1, grind=a, endTime=t) for i, (a, t) in enumerate(g)], [bean(roast='')])); tab(p, 'sim')
    mean = [28, -5, 2.5, .6, -.4, -2, .08, -.08, -1]; sd = [8, 2, 1.5, .4, .5, 2, .1, .1, 1.5]
    X = [[1, a - 10] + [0] * 7 for a, _ in g]; y = [t for _, t in g]; s2 = 9
    A = [[sum(r[i] * r[j] for r in X) + (s2 / sd[i] ** 2 if i == j else 0) for j in range(9)] for i in range(9)]
    b = [sum(r[i] * t for r, t in zip(X, y)) + s2 / sd[i] ** 2 * mean[i] for i in range(9)]
    M = [r[:] + [c] for r, c in zip(A, b)]
    for c in range(9):
        for r in range(9):
            if r != c:
                f = M[r][c] / M[c][c]; M[r] = [u - f * v for u, v in zip(M[r], M[c])]
    beta = [M[i][9] / M[i][i] for i in range(9)]
    res = [t - sum(u * v for u, v in zip(r, beta)) for r, t in zip(X, y)]
    want = beta[0] + sum(res) / (len(res) + 3)
    assert int(p.inner_text('#simOut div:nth-child(1) b')) == round(want)
    p.click('text=Was das Modell gelernt hat')
    zeit = p.locator('#effects tr:nth-child(2) td:nth-child(3)').inner_text().replace('−', '-').replace(',', '.').split()[0]
    assert float(zeit) == pytest.approx(beta[1], abs=.051)
    assert ('%.1f s' % math.sqrt(sum(r * r for r in res) / 6)).replace('.', ',') in p.inner_text('#modelLead')

def test_empfehlung_weniger_output_ist_weniger(app):
    p = app.open(data([shot(1, sour=1, yield_=25)])); tab(p, 'eval')
    assert '25 → 27' not in p.inner_text('.advice') and 'Gröber' in p.inner_text('.advice .main')


# ---------- Simulator ----------
def test_simulator_folgt_geaendertem_shot(app):
    p = app.open(data([shot(1)])); tab(p, 'sim'); assert '10,0' in p.inner_text('#out-grind')
    tab(p, 'eval'); p.click('#heroEdit'); p.fill('#grind', '7'); p.click('#saveBtn'); tab(p, 'sim')
    assert '7,0' in p.inner_text('#out-grind')

def test_simulator_uebernahme_bleibt(app):
    p = app.open(data([shot(1)])); tab(p, 'sim'); p.fill('#sl-grind', '6'); p.click('#simUse'); assert p.input_value('#grind') == '6'
    tab(p, 'beans'); p.click('[data-bopen]'); tab(p, 'shot'); assert p.input_value('#grind') == '6'

def test_simulator_heute_geroestet(app):
    p = app.open(data([], [bean(roast='2026-12-21')]), now='2026-12-21T09:00:00+01:00'); tab(p, 'sim'); p.select_option('#simBean', 'b1')
    assert p.inner_text('#out-roastDays').startswith('2')


@pytest.mark.parametrize('fd', [1, 3, 5, 8, 12])
def test_zeitleiste_beschriftung_nicht_abgeschnitten(app, fd):
    p = app.open(data([shot(1, firstDrop=fd)])); tab(p, 'eval')
    assert p.evaluate('Math.min(...[...document.querySelectorAll("#hero .strip text")].map(e=>e.getBBox().x))') >= -1


# ---------- Bedienung ----------
def test_zielgroessen_44(app):
    p = app.open(data([shot(1, date='2026-12-20T08:00'), shot(2, date='2026-12-22T08:00')])); small = []
    JS = '''()=>{const out=[];document.querySelectorAll('button,select,summary,input[type=range],a').forEach(e=>{if(!e.offsetParent)return;
      e.scrollIntoView({block:'center',inline:'center'});let r=e.getBoundingClientRect();if(e.closest('.f:not(.plain)')&&e.tagName==='SELECT')r=e.closest('.f').getBoundingClientRect();
      const cs=getComputedStyle(e,'::after');let w=r.width,h=r.height;if(cs.content!=='none'&&cs.position==='absolute'){w=parseFloat(cs.width);h=parseFloat(cs.height);}
      if(e.tagName!=='A'&&(w<43.9||h<43.9))out.push((e.id||e.className||e.textContent)+' '+w.toFixed(0)+'x'+h.toFixed(0));});return [...new Set(out)];}'''
    open_prep(p); small += p.evaluate(JS); p.click("#timerStart"); small += p.evaluate(JS); p.click("#timerCancel"); hist(p); small += p.evaluate(JS); tab(p, 'sim'); small += p.evaluate(JS); tab(p, 'beans'); p.click('#beanFormTitle'); small += p.evaluate(JS)
    assert small == []

def test_kontrast(app):
    p = app.open(data([shot(1)])); open_prep(p); bad = []
    JS = '''()=>{const P=c=>{const m=c.match(/[\\d.]+/g).map(Number);return m.length<4?[...m,1]:m;},L=c=>{const f=c.slice(0,3).map(v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4);});return .2126*f[0]+.7152*f[1]+.0722*f[2];};
      const out=[];document.querySelectorAll('body *').forEach(e=>{if(!e.offsetParent&&getComputedStyle(e).position!=='fixed')return;if(e.closest('svg'))return;if(![...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()))return;
      const st=[];for(let x=e;x;x=x.parentElement){const b=P(getComputedStyle(x).backgroundColor);if(b[3]>0){st.push(b);if(b[3]===1)break;}}
      let bg=[255,255,255];st.reverse().forEach(b=>{bg=bg.map((v,i)=>v*(1-b[3])+b[i]*b[3]);});const fg=P(getComputedStyle(e).color),a=L(fg),b=L(bg),r=(Math.max(a,b)+.05)/(Math.min(a,b)+.05),fs=parseFloat(getComputedStyle(e).fontSize),big=fs>=24||(fs>=18.66&&+getComputedStyle(e).fontWeight>=700);
      if(r<(big?3:4.5))out.push((e.id||e.className||e.tagName)+' '+r.toFixed(2));});return [...new Set(out)];}'''
    for v in TABS:
        tab(p, v)
        p.evaluate('document.querySelectorAll("details").forEach(d=>d.open=true)'); bad += p.evaluate(JS)
    assert bad == []

def test_tastatur_fokus_sichtbar(app):
    """Tab durch das Formular: Fokus sichtbar und nicht unter Speicherleiste oder Navigation."""
    p = app.open(data([shot(1)])); open_prep(p); hidden = []; seen = set()
    for _ in range(70):
        p.keyboard.press('Tab')
        r = p.evaluate('''()=>{const e=document.activeElement;if(!e||e===document.body)return null;if(e.closest('nav,.savebar,.appbar'))return [e.id||e.textContent,true,true];
          const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2),b=e.closest('.f:not(.plain)');
          const ring=getComputedStyle(e).outlineStyle!=='none'||(b&&getComputedStyle(b).boxShadow!=='none');return [e.id||e.textContent,!!h&&(h===e||e.contains(h)||h.contains(e)&&!h.closest('.savebar,nav')),ring];}''')
        if not r: break
        seen.add(r[0])
        if not (r[1] and r[2]): hidden.append(r)
    assert {'date', 'dose', 'endTime', 'note', 'saveBtn'} <= seen and hidden == []

def test_enter_springt_weiter(app):
    p = app.open(data()); p.click('#firstDrop'); p.keyboard.press('Enter'); assert p.evaluate('document.activeElement.id') == 'pressure'


# ---------- Service Worker ----------
def reg(p):
    p.evaluate('navigator.serviceWorker.register("sw.js").then(()=>navigator.serviceWorker.ready)')
    p.wait_for_function('navigator.serviceWorker.controller')

def test_offline_und_update(app):
    p = app.open(data([shot(1)])); reg(p); p.reload()
    p.context.set_offline(True); p.reload(); assert p.title() == 'Dialed'
    fill(p, dose='18', endTime='28'); p.fill('#yield', '36'); p.click('#saveBtn'); assert len(store(p)['shots']) == 2
    p.context.set_offline(False); Handler.patch = 'Neu'; p.reload(); assert p.title() == 'Neu'
    p.context.set_offline(True); p.reload(); assert p.title() == 'Neu'

def test_serverfehler_landet_nicht_im_cache(app):
    p = app.open(data([shot(1)])); reg(p); p.reload(); Handler.fail = True; p.reload()
    assert p.title() == 'Dialed'
    Handler.fail = False; p.context.set_offline(True); p.reload(); assert p.title() == 'Dialed'

def test_alter_cache_wird_ersetzt(app):
    p = app.open(data([shot(1)])); p.evaluate('caches.open("dialed-v2").then(c=>c.put("./index.html",new Response("alt")))'); reg(p)
    p.wait_for_function('caches.keys().then(k=>k.length===1&&k[0]!=="dialed-v2")')
    assert len(store(p)['shots']) == 1


# ---------- Shot-Timer "Pumpe hören" ----------
def run_detector(p, segs, step=50, jitter=2):
    """segs: [(Dauer in ms, Pegel in dB)]. Liefert den Endzustand der reinen Erkennungsfunktion."""
    return p.evaluate('''([segs,step,jit])=>{let st=null,t=1000,i=0;for(const [d,l] of segs)for(const e=t+d;t<e;t+=step)st=PumpEar.step(st,l+jit*Math.sin(i++*2.3),t);return st;}''', [segs, step, jitter])

@pytest.mark.parametrize('name,segs,phase,sec', [
    ('normal', [(3000, -70), (28000, -45), (3000, -70)], 'done', 28.0),
    ('kurzer Schlag', [(3000, -70), (200, -30), (3000, -70)], 'wait', None),
    ('kurze Lücke', [(2000, -70), (10000, -45), (1000, -70), (17000, -45), (3000, -70)], 'done', 28.0),
    ('Grundrauschen steigt langsam', [(2000, -70), (20000, -66), (20000, -62), (20000, -58)], 'wait', None),
    ('zu leise', [(2000, -70), (20000, -64)], 'wait', None),
    ('Pumpe lief schon beim Messen', [(15000, -45), (3000, -70)], 'wait', None),
    ('danach neuer Shot', [(5000, -45), (8000, -70), (25000, -45), (3000, -70)], 'done', 25.0),
    ('Stille ohne Signal', [(3000, None), (25000, -45), (3000, None)], 'done', 25.0),
    ('läuft noch', [(2000, -70), (20000, -45)], 'run', None)])
def test_pumpenerkennung(app, name, segs, phase, sec):
    p = app.open(data())
    st = run_detector(p, [(d, -200 if l is None else l) for d, l in segs])
    assert st['phase'] == phase
    if sec: assert (st['end'] - st['start']) / 1000 == pytest.approx(sec, abs=.15)

def test_pegel_nur_tiefes_band(app):
    p = app.open(data())
    f = 'hz=>{const n=4096,sr=48000,a=new Float32Array(n).fill(-100);a[Math.round(hz*2*n/sr)]=-20;return PumpEar.level(a,sr/(2*n));}'
    assert p.evaluate(f, 50) > -25 and p.evaluate(f, 100) > -25 and p.evaluate(f, 1000) < -70
    assert p.evaluate('Number.isFinite(PumpEar.level(new Float32Array(4096).fill(-Infinity),5.86))')

MIC = '''window.stopped=0;navigator.mediaDevices.getUserMedia=async c=>{window.asked=c;const ac=new AudioContext(),d=ac.createMediaStreamDestination(),o=ac.createOscillator(),h=ac.createOscillator(),g=ac.createGain(),q=ac.createGain();
 o.frequency.value=100;h.frequency.value=1500;g.gain.value=0;q.gain.value=.05;o.connect(g).connect(d);h.connect(q).connect(d);o.start();h.start();window.pump=v=>{g.gain.value=v;};
 d.stream.getTracks().forEach(t=>{const s=t.stop.bind(t);t.stop=()=>{stopped++;s();};});return d.stream;};'''
def test_pumpe_hoeren_von_mikrofon_bis_zeitfeld(app):
    p = app.open(data([shot(1)]), init=MIC); p.click('#earBtn')
    p.wait_for_function('document.getElementById("timerMsg").textContent.includes("Warte")')
    p.wait_for_timeout(500); assert p.input_value('#endTime') == ''
    p.evaluate('pump(.4)'); p.wait_for_timeout(4000); assert p.is_visible('#timerStop')
    p.evaluate('pump(0)'); p.wait_for_function('document.getElementById("endTime").value!==""')
    assert float(p.input_value('#endTime').replace(',', '.')) == pytest.approx(4, abs=.4)
    assert p.evaluate('stopped') == 1 and p.evaluate('asked.audio.noiseSuppression') is False
    assert len(store(p)['shots']) == 1

@pytest.mark.parametrize('err,txt', [('NotAllowedError', 'nicht erlaubt'), ('NotFoundError', 'Kein Mikrofon')])
def test_mikrofon_verweigert(app, err, txt):
    p = app.open(data(), init='navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException("x","%s"));' % err)
    p.click('#earBtn'); p.wait_for_function('document.getElementById("timerMsg").textContent.includes("%s")' % txt)
    assert p.is_visible('#timerStart')

def test_ohne_mikrofon_schnittstelle(app):
    p = app.open(data(), init='Object.defineProperty(navigator,"mediaDevices",{value:undefined});')
    p.click('#earBtn'); assert 'nicht verfügbar' in p.inner_text('#timerMsg')

def test_timer_von_hand(app):
    p = app.open(data(), now='2026-12-21T07:00:00+01:00'); p.click('#timerStart'); p.clock.fast_forward(27500); p.click('#timerStop')
    assert float(p.input_value('#endTime').replace(',', '.')) == pytest.approx(27.5, abs=1)
    p.click('#timerStart'); v = p.input_value('#endTime'); p.click('#timerCancel'); assert p.input_value('#endTime') == v

def test_abbrechen_waehrend_erlaubnisfrage(app):
    p = app.open(data(), init=MIC + 'const g0=navigator.mediaDevices.getUserMedia;navigator.mediaDevices.getUserMedia=c=>new Promise(r=>window.allow=()=>r(g0(c)));')
    p.click('#earBtn'); p.click('#timerCancel'); p.evaluate('allow()'); p.wait_for_function('stopped===1')
    assert p.is_visible('#timerStart') and not p.is_visible('#timerCancel')

def test_speichern_stoppt_mikrofon(app):
    p = app.open(data(), init=MIC); p.click('#earBtn'); p.wait_for_function('document.getElementById("timerMsg").textContent.includes("Warte")')
    fill(p, dose='18', endTime='28'); p.fill('#yield', '36'); p.click('#saveBtn'); assert p.evaluate('stopped') == 1

def test_aendern_stoppt_timer(app):
    p = app.open(data([shot(1)])); p.click('#timerStart'); tab(p, 'eval'); p.click('#heroEdit')
    assert not p.is_visible('#timerStop') and p.input_value('#endTime') == '28'

def test_hintergrund_schaltet_mikrofon_aus(app):
    p = app.open(data(), init=MIC); p.click('#earBtn'); p.wait_for_function('document.getElementById("timerMsg").textContent.includes("Warte")')
    p.evaluate('Object.defineProperty(document,"visibilityState",{value:"hidden"});document.dispatchEvent(new Event("visibilitychange"))')
    assert p.evaluate('stopped') == 1 and p.is_visible('#timerStart')
