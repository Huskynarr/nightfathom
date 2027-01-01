# Tiefschlaf

Misst Schlaf mit einer Azure Kinect: Atmung, Bewegung und Atempausen, ganz ohne Kontakt und ohne ein einziges Bild zu
speichern. Das Programm merkt selbst, wann jemand im Bett liegt und wann er aufgestanden ist. Morgens liegt der Bericht bereit.

![Übersicht mit drei Nächten: ein Streifen je Nacht, dazu Zeit im Bett, Ruhe, Atemzüge pro Minute und Atempausen](docs/uebersicht.png)

*Alle Bilder hier zeigen simulierte Nächte.*

## So läuft eine Nacht

1. **Abends** startet Windows das Programm zur eingestellten Zeit. Es wartet, bis jemand im Bett atmet.
2. **Nachts** speichert es ein grobes Abstandsraster aus 40 × 36 Werten, fünfmal pro Sekunde. Das sind rund 15 MB pro Stunde.
   Kurz ins Bad gehen stört nicht.
3. **Morgens** ab 5 Uhr hört es auf, sobald das Bett 20 Minuten leer ist, wertet die Nacht aus und erneuert die Übersicht.

## Installieren

Du brauchst eine Azure Kinect DK mit Netzteil an einem USB-3-Anschluss, Windows 10 oder 11 und Python 3.9 bis 3.14.
Lade das Projekt herunter (grüner Knopf **Code** > **Download ZIP**), entpacke es und öffne dort eine Eingabeaufforderung:

```
py -m pip install ".[kamera]"
py -m tiefschlaf einrichten --ordner D:/Schlafaufnahmen
py -m tiefschlaf vorschau 60
py -m tiefschlaf planen 22:30
```

- `einrichten` legt fest, wo die Nächte landen. Weitere Einstellungen stehen in `tiefschlaf.ini` in deinem Benutzerordner.
- `vorschau 60` zeigt das Tiefenbild und gibt dir 60 Sekunden, dich hinzulegen. Gut ist: Oberkörper in der Bildmitte,
  1 bis 2 m Abstand, Blick schräg von oben, nichts im Weg.
- `planen 22:30` startet jeden Abend um 22:30 Uhr im Hintergrund. Du musst bei Windows angemeldet sein, der Bildschirm
  darf aus sein. Der PC bleibt wach, bis die Nacht ausgewertet ist. Wieder abschalten: `planen --aus`.

Ohne Kamera ausprobieren: `py -m pip install .` und danach `py -m tiefschlaf demo` (rechnet einige Minuten).

## Befehle

| Befehl | Was er tut |
| --- | --- |
| `nacht` | Auf Atmung warten, aufnehmen, morgens auswerten. Das startet auch die Planung. |
| `stopp` | Die laufende Nacht sofort beenden und auswerten, auch wenn sie im Hintergrund läuft. |
| `aufnahme` | Sofort aufnehmen, bis du Q drückst. Mit `--minuten 5` zum Testen. |
| `auswertung` | Die letzte Nacht neu auswerten, mit `--alle` jede. |
| `uebersicht` | Die Seite mit allen Nächten öffnen. |
| `arzt` | Druckfertige Zusammenfassung der letzten 3 Nächte, mit `--naechte 7` auch mehr. |
| `uhr ORDNER` | Schlafphasen aus einem Samsung-Health-Export übernehmen und vergleichen. |
| `planen 22:30` | Jeden Abend automatisch starten, mit `--aus` wieder abschalten. |

Vor jedem Befehl steht `py -m tiefschlaf`.

## Was gemessen wird

![Nachtbericht mit Verlauf von Bewegung, Atemfrequenz und Schwankung der Atemabstände](docs/nachtbericht.png)

- **Atmung:** Die Decke hebt sich bei jedem Atemzug um wenige Millimeter. Das Programm sucht Felder, die gemeinsam im
  Atemtakt schwingen. Das klappt auch zugedeckt.
- **Bewegung:** Springt der Abstand in einer Sekunde um mehr als 15 mm, zählt das Feld als bewegt.
- **Atempausen:** Mindestens 10 Sekunden ohne sichtbare Atembewegung, mitten in ruhigem Atem.
- **Vermuteter Traumschlaf:** Im REM-Schlaf wird der Atem unregelmäßig. Das ist eine Schätzung, keine Messung.

Jede Nacht bekommt einen Ordner mit `bericht.png`, `verlauf.csv` (alle 30 Sekunden, für Excel) und `ergebnis.json`.

Liegt neben dem Bett etwas, das sich bewegt (Ventilator, Vorhang, Haustierkorb), grenzt du den Ausschnitt ein:
`einrichten --bereich 0 12 34 36` (erste Spalte, erste Zeile, letzte Spalte, letzte Zeile). Die Karte im Bericht hilft dabei.

## Mit der Samsung-Uhr vergleichen

1. In Samsung Health: **Einstellungen** > **Persönliche Daten herunterladen**.
2. Den Ordner `samsunghealth_...` vom Handy auf den PC kopieren.
3. `py -m tiefschlaf uhr C:/Users/du/Downloads/samsunghealth_...`

Bericht, Übersicht und Arztblatt zeigen danach auch die Schlafphasen der Uhr.

## Grenzen

- **Kein Medizinprodukt.** Eine Schlafapnoe lässt sich damit weder feststellen noch ausschließen. Bei obstruktiven Pausen
  bewegt sich der Brustkorb weiter, solche Pausen kann die Kamera übersehen.
- Luftstrom, Sauerstoff, Puls, Hirnströme und Schnarchen werden nicht gemessen.
- Ausgelegt ist es für eine Person. Zu zweit im Bild ist nicht klar, wessen Atem gezählt wird.
- **Stand der Prüfung:** Die Auswertung ist an zwei echten Nächten einer Person und an simulierten Nächten geprüft,
  der automatische Ablauf bisher nur in der Simulation.

## Datenschutz

Die Farbkamera bleibt aus, Ton wird nicht aufgenommen. Das Tiefenbild wird im Arbeitsspeicher auf 40 × 36 Werte verkleinert und dann
verworfen. Das Programm schickt nichts ins Internet. Aufnahmen, Berichte und Uhr-Exporte stehen in der `.gitignore`, und
ein Test schlägt an, falls sie trotzdem im Repository landen.

## Mitmachen

```
py -m pip install -e ".[test]"
py -m pytest
```

Die Tests brauchen keine Kamera: `simulation.py` spielt Nächte mit bekannten Atemzügen, Pausen und Traumphasen im Zeitraffer
ab. Der Code liegt in `src/tiefschlaf`, der Ablauf in `automatik.py`, die Atemerkennung in `atmung.py`.

Lizenz: [MIT](LICENSE)

## In English

Tiefschlaf ("deep sleep", and *Tiefe* means depth) tracks sleep with an Azure Kinect depth camera. It starts every evening,
waits until someone breathes in bed, records a 40 × 36 distance grid at 5 Hz (about 15 MB per hour, no images), stops in the
morning and writes a report with breathing rate, movement, breathing pauses and likely REM phases. Try it without a camera:
`py -m pip install .`, then `py -m tiefschlaf demo`. The interface is in German. It is not a medical device.
