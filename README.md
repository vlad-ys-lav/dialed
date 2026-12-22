# Dialed

Espresso-Tagebuch mit Simulator. Gebaut für eine Lelit Mara X V2 und eine DF54 (Nullpunkt bei −5).

## Was die App kann

- **Eintragen:** Shot in drei Schritten erfassen (vor, während, nach dem Shot). Gleiche Reihenfolge wie die Papiervorlage.
- **Shot-Timer:** Start und Stopp von Hand oder „Pumpe hören“ (Test, an der echten Maschine noch nicht geprüft). Das Mikrofon misst nur den Pegel im tiefen Band (40 bis 220 Hz). Nichts wird aufgenommen oder gespeichert.
- **Auswertung:** Zeitleiste des Shots, Ratio, Fluss, Temperatur, Empfehlung für den nächsten Shot, Extraktions-Chart.
- **Simulator:** Regler für Mahlgrad, Input, Output, Temperatur, Shot-Nummer, Aufheizzeit und Röstalter. Ein Modell sagt Zeit und Geschmack voraus. Es startet mit Barista-Wissen und lernt aus jedem Shot.
- **Bohnen und Profil:** Bohnen-Datenbank und Geschmacksprofil nach Röstgrad, Aufbereitung, Herkunft und Aroma.

## Installieren (Android, z. B. Pixel 8)

1. Öffne die GitHub-Pages-Adresse in Chrome.
2. Tippe auf das Menü (⋮) und dann auf „App installieren“.
3. Dialed liegt jetzt als App auf dem Homescreen und funktioniert auch offline.

## Daten

- Die Daten liegen nur auf dem Gerät (localStorage). Es gibt keinen Server.
- **Sichern:** Auswertung → Alle Shots → „Daten exportieren“. Je nach Browser öffnet sich das Teilen-Menü oder die Datei landet unter „Downloads“.
- **Mit Claude arbeiten:** Schick die Export-Datei an Claude, zum Beispiel mit „Kalibriere den Simulator“ oder „Erstelle mein Geschmacksprofil“. Importiere die Datei, die zurückkommt.
- **Neue Bohne:** Schick Claude Name oder Link der Bohne. Claude gibt dir eine Datei zum Importieren.

## Dateiformat (für Import)

```json
{
  "app": "dialed",
  "shots": [ { "id": "s…", "date": "2026-12-21T08:14", "beanId": "b…", "grind": 10, "dose": 18, "yield": 38, "firstDrop": 9, "endTime": 28, "...": "..." } ],
  "beans": [ { "id": "b…", "name": "…", "roaster": "…", "level": "hell", "origin": "…", "process": "…", "flavor": "Kirsche, Kakao", "roast": "2026-12-05" } ],
  "meta": {
    "model":   { "priors": { "endTime": { "mean": [9 Werte], "sd": [9 Werte], "sigma": 3 } }, "note": "…", "updated": "…" },
    "profile": { "text": "…", "next": ["…"], "updated": "…" }
  }
}
```

Beim Import werden Bohnen mit gleicher `id` aktualisiert; leere Felder überschreiben dabei nichts. Shots mit bekannter `id` bleiben unverändert.

## Tests

```
pip install pytest playwright && playwright install chromium
python -m pytest tests -q
```

Die Tests starten einen lokalen Server und bedienen die App in Chromium (412 × 915, Touch). Deine echten Daten bleiben unberührt.
Bei jeder Änderung an der App die Version `CACHE` in `sw.js` erhöhen.
