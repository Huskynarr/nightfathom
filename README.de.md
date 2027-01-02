# Nightfathom: Schlaf messen mit der Azure Kinect

[English](README.md) | **Deutsch**

[![Tests](https://github.com/Huskynarr/nightfathom/actions/workflows/tests.yml/badge.svg)](https://github.com/Huskynarr/nightfathom/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/Huskynarr/nightfathom?sort=semver&label=release)](https://github.com/Huskynarr/nightfathom/releases/latest)
[![ZIP herunterladen](https://img.shields.io/badge/download-ZIP-blue.svg)](https://github.com/Huskynarr/nightfathom/releases/latest/download/nightfathom.zip)
[![Python 3.9 bis 3.14](https://img.shields.io/badge/Python-3.9%20%E2%80%93%203.14-blue.svg)](https://www.python.org/downloads/)
[![Windows 10, 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4.svg)](#windows-10-und-11)
[![Debian, Ubuntu](https://img.shields.io/badge/Linux-Debian%20%7C%20Ubuntu-e95420.svg)](#debian-und-ubuntu)
[![Oberfläche: GNOME, KDE Plasma](https://img.shields.io/badge/Desktop-GNOME%20%7C%20KDE%20Plasma-4a86cf.svg)](#das-fenster)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Pull Requests willkommen](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Betreut von @Huskynarr](https://img.shields.io/badge/maintainer-%40Huskynarr-blue.svg)](https://github.com/Huskynarr)
[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-ff69b4.svg)](https://github.com/sponsors/Huskynarr)

Nightfathom macht aus der Tiefenkamera Azure Kinect einen Schlaftracker. Er misst Atemfrequenz, Bewegung, Atempausen und
vermuteten Traumschlaf, ganz ohne Kontakt und ohne ein einziges Bild zu speichern. Das Programm merkt selbst, wann jemand im Bett
liegt und wann er aufgestanden ist. Morgens liegt der Bericht bereit, auch als PowerPoint-Präsentation. Bedienen kannst du es in
einem Fenster oder im Terminal.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/overview.de-dark.png">
  <img alt="Übersicht mit drei Nächten: ein Streifen je Nacht, dazu Zeit im Bett, Ruhe, Atemzüge pro Minute und Atempausen" src="docs/overview.de.png">
</picture>

*Die Diagramme auf dieser Seite zeigen simulierte Nächte. Zum Namen: „fathom“ ist ein altes englisches Tiefenmaß, und „to fathom“
heißt ergründen.*

## So läuft eine Nacht

1. **Abends** startet der Computer das Programm zur eingestellten Zeit. Es wartet, bis jemand im Bett atmet.
2. **Nachts** speichert es ein grobes Abstandsraster aus 40 × 36 Werten, fünfmal pro Sekunde. Das sind rund 15 MB pro Stunde.
   Kurz ins Bad gehen stört nicht.
3. **Morgens** ab 5 Uhr hört es auf, sobald das Bett 20 Minuten leer ist, wertet die Nacht aus und erneuert die Übersicht.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/depth.de-dark.png">
  <img alt="Tiefenbilder vom leeren Bett und vom selben Bett mit jemandem darin, daneben das grobe Raster, das gespeichert wird" src="docs/depth.de.png">
</picture>

Das sieht die Kinect wirklich: Abstände statt Bilder (dunkel = nah, grau = keine Messung). Das Raster rechts ist alles, was von
einem Bild übrig bleibt.

## Installieren

Du brauchst eine Azure Kinect DK mit Netzteil an einem USB-3-Anschluss und Python 3.9 bis 3.14.

### Windows 10 und 11

Öffne PowerShell oder die Eingabeaufforderung und führe diese Zeilen nacheinander aus:

```
py -m pip install "nightfathom[all] @ https://github.com/Huskynarr/nightfathom/releases/latest/download/nightfathom.zip"
py -m nightfathom menu
```

Danach steht Nightfathom im Startmenü. Weiter geht es mit dem [ersten Abend](#der-erste-abend).

Ist auch Python 3.15 oder neuer installiert, schreib `py -3.14` statt `py`, denn das Kamera-Paket unterstützt das noch nicht.

### Debian und Ubuntu

```
sudo apt install pipx
pipx install "nightfathom[all] @ https://github.com/Huskynarr/nightfathom/releases/latest/download/nightfathom.zip"
pipx ensurepath
```

Öffne ein neues Terminal und führe `nightfathom menu` aus. GNOME und KDE zeigen Nightfathom dann bei deinen Apps. Läuft deine
Oberfläche mit X11 statt Wayland, braucht das Fenster noch `sudo apt install libxcb-cursor0`.

Für die Kinect braucht es noch die Bibliothek von Microsoft und die Erlaubnis, die Kamera zu benutzen:

```
wget https://packages.microsoft.com/ubuntu/18.04/prod/pool/main/libk/libk4a1.4/libk4a1.4_1.4.1_amd64.deb
sudo apt install ./libk4a1.4_1.4.1_amd64.deb
nightfathom udev | sudo tee /etc/udev/rules.d/70-azure-kinect.rules
```

Danach die Kamera neu einstecken.

### Der erste Abend

1. Unter **Einstellungen** wählst du den Ordner für die Nächte, zum Beispiel auf einer externen SSD.
2. Unter **Kamera** richtest du die Kamera aus. Gut ist: Oberkörper in der Bildmitte, 1 bis 2 m Abstand, Blick schräg von oben, nichts
   im Weg. Vom Fußende oder von der Seite geht beides. **Testbild in 60 s** gibt dir Zeit zum Hinlegen, und ein Ton sagt dir, wann das
   Bild entsteht.
3. Unter **Heute Nacht** schaltest du **Jeden Abend um 22:30** ein. Du musst angemeldet sein, der Bildschirm darf aus sein. Der Computer
   bleibt wach, bis die Nacht ausgewertet ist. Oder du drückst **Nacht starten**, wenn du ins Bett gehst.

![Skizze: Die Kamera steht am Fußende und schaut aus 1 bis 2 m schräg von oben auf den Oberkörper](docs/setup.de.svg)

Dasselbe im Terminal, ganz ohne Fenster:

```
py -m nightfathom setup --folder D:/Schlaf
py -m nightfathom preview 60
py -m nightfathom schedule 22:30
```

**Ohne Kamera ausprobieren:** `demo` macht simulierte Nächte und rechnet dafür einige Minuten.

**Weniger installieren:** `all` steht für `camera` (die Kinect in Windows), `export` (PowerPoint) und `gui` (das Fenster, rund 85 MB).
Brauchst du nur einen Teil davon, schreib zum Beispiel `nightfathom[camera,export]`.

**Aktualisieren:** Die Zeile mit `pip install` noch einmal ausführen, bei pipx mit `--force`. Nächte und Einstellungen bleiben, wie
sie sind.

## Das Fenster

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/window.de-dark.png">
  <img alt="Das Fenster: Nacht starten, automatischer Start jeden Abend, Kennzahlen und Verlauf der letzten Nacht, Meldungen" src="docs/window.de.png">
</picture>

- **Heute Nacht:** starten und beenden, automatischer Start, die letzte Nacht und was gerade passiert. Das Fenster kannst du schließen,
  die Nacht läuft weiter.
- **Nächte:** jede Nacht mit ihrem Bericht. Öffnen oder exportieren als PowerPoint, PDF, Bilder oder Tabelle.
- **Kamera:** das Tiefenbild live. Zieh mit der Maus über das Bett, falls sich daneben etwas bewegt, zum Beispiel ein Ventilator oder
  ein Haustier.
- **Einstellungen:** Ordner, Ende der Nacht, Uhr, Sprache und Farben.

Es sieht so aus, wie Windows, GNOME oder KDE eingestellt sind, und alles darin gibt es auch als Befehl im Terminal.

## Befehle

Vor jedem Befehl steht in Windows `py -m nightfathom` und in Linux `nightfathom`. Sie funktionieren in PowerShell, in der
Eingabeaufforderung und in jeder Linux-Shell.

| Befehl | Was er tut |
| --- | --- |
| `ui` | Das Fenster öffnen. |
| `menu` | Das Fenster ins Startmenü oder zu den Apps bringen, mit `--off` wieder entfernen. |
| `setup --folder D:/Schlaf` | Festlegen, wo die Nächte landen. Weitere Einstellungen stehen in `nightfathom.ini` in deinem Benutzerordner. |
| `preview 60` | Das Tiefenbild zeigen und nach 60 Sekunden ein Testbild machen. |
| `night` | Auf Atmung warten, aufnehmen, morgens auswerten. Das startet auch die Planung. |
| `status` | Was gerade läuft, wann die nächste Nacht startet und wie die letzte war. |
| `stop` | Die laufende Nacht sofort beenden und auswerten, auch wenn sie im Hintergrund läuft. |
| `record` | Sofort aufnehmen, bis du Q drückst. Mit `--minutes 5` zum Testen. |
| `analyze` | Die letzte Nacht neu auswerten, mit `--all` jede. |
| `overview` | Die Seite mit allen Nächten öffnen. |
| `export` | Die letzte Nacht als PowerPoint und PDF, dazu alle Nächte als Tabelle. Mit `--all` für jede Nacht. |
| `doctor` | Druckfertige Zusammenfassung der letzten 3 Nächte für den Arzt, mit `--nights 7` auch mehr. |
| `watch ORDNER` | Schlafphasen aus einem Samsung-Health-Export übernehmen und vergleichen. |
| `schedule 22:30` | Jeden Abend von selbst starten, mit `--off` wieder abschalten. In Windows ist das eine Aufgabe, in Linux ein systemd-Timer. |

## Exportieren

![Vier Folien einer Nacht: Titelbild mit dem Abstandsraster, Kennzahlen, vermuteter Traumschlaf und was auffiel](docs/slides.de.png)

Aus jeder Nacht wird auch eine Präsentation mit fünf Folien. Du findest sie in der Übersicht unter **Export**, zusammen mit der
Tabelle aller Nächte und dem Arztblatt, falls du eines erstellt hast.

- **PowerPoint:** Die Texte lassen sich ändern, die Diagramme sind Bilder. Folien, die du ergänzt, sehen genauso aus. Hast du eine
  Präsentation geändert, wird sie nie überschrieben, sondern bleibt unter anderem Namen erhalten.
- **PDF:** Dieselben Folien zum Lesen und Weitergeben.
- **Bilder:** `export --format png` macht aus jeder Folie ein Bild.
- **Tabelle:** In `nights.csv` steht eine Zeile pro Nacht mit allen Kennzahlen. Sie öffnet sich in Excel.

`export` erzeugt die Dateien neu, zum Beispiel für alle Nächte mit `--all`, auf hellem Grund mit `--theme light` oder in einem Ordner
deiner Wahl mit `--to C:/Users/du/Desktop`.

## Sprachen und Aussehen

Alles gibt es auf Deutsch und Englisch. Nightfathom richtet sich nach der Sprache deines Systems.

Fenster, Berichte und Übersicht gibt es hell, dunkel und zweimal mit hohem Kontrast. Auch das richtet sich nach Windows, GNOME oder
KDE, samt hohem Kontrast. Das Arztblatt bleibt hell, weil es für Papier gedacht ist.

Von Hand wählst du unter **Einstellungen** > **Darstellung** im Fenster, oder mit `setup --language en --theme contrast-dark` (`auto`,
`light`, `dark`, `contrast-light`, `contrast-dark`). Die Übersicht lässt sich auch oben rechts umschalten.

Eine Sprache ergänzen: [`locales/de.json`](src/nightfathom/locales/de.json) kopieren, die rechte Seite übersetzen und einen Pull
Request öffnen. Code ist dafür nicht nötig, und ein Test meldet, wenn etwas fehlt.

## Was gemessen wird

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/report.de-dark.png">
  <img alt="Nachtbericht mit Verlauf von Bewegung, Atemfrequenz und Schwankung der Atemabstände" src="docs/report.de.png">
</picture>

- **Atmung:** Die Decke hebt sich bei jedem Atemzug um wenige Millimeter. Das Programm sucht Felder, die gemeinsam im
  Atemtakt schwingen. Das klappt auch zugedeckt.
- **Bewegung:** Springt der Abstand in einer Sekunde um mehr als 15 mm, zählt das Feld als bewegt.
- **Atempausen:** Mindestens 10 Sekunden ohne sichtbare Atembewegung, mitten in ruhigem Atem.
- **Vermuteter Traumschlaf:** Im REM-Schlaf wird der Atem unregelmäßig. Das ist eine Schätzung, keine Messung.

Jede Nacht bekommt einen Ordner mit `report.png`, der Präsentation, `timeline.csv` (alle 30 Sekunden, für Excel) und `result.json`.

Liegt neben dem Bett etwas, das sich bewegt (Ventilator, Vorhang, Haustierkorb), grenzt du den Ausschnitt ein, im Fenster unter
**Kamera** oder mit `setup --area 0 12 34 36` (erste Spalte, erste Zeile, letzte Spalte, letzte Zeile). Die Karte im Bericht hilft
dabei.

## Mit der Samsung-Uhr vergleichen

1. In Samsung Health: **Einstellungen** > **Persönliche Daten herunterladen**.
2. Den Ordner `samsunghealth_...` vom Handy auf den PC kopieren.
3. Diesen Ordner im Fenster unter **Einstellungen** > **Samsung-Uhr** wählen und **Jetzt einlesen** drücken, oder
   `py -m nightfathom watch C:/Users/du/Downloads/samsunghealth_...` ausführen.

Bericht, Übersicht und Arztblatt zeigen danach auch die Schlafphasen der Uhr.

## Grenzen

- **Kein Medizinprodukt.** Eine Schlafapnoe lässt sich damit weder feststellen noch ausschließen. Bei obstruktiven Pausen
  bewegt sich der Brustkorb weiter, solche Pausen kann die Kamera übersehen.
- Luftstrom, Sauerstoff, Puls, Hirnströme und Schnarchen werden nicht gemessen.
- Ausgelegt ist es für eine Person. Zu zweit im Bild ist nicht klar, wessen Atem gezählt wird.
- **Stand der Prüfung:** Die Auswertung ist an zwei echten Nächten einer Person und an simulierten Nächten geprüft,
  der automatische Ablauf bisher nur in der Simulation. In Linux lief alles nur mit einer simulierten Kamera, nicht mit einer
  echten Kinect. Nach jeder Änderung probieren Tests die Befehle in PowerShell 5.1 und 7, Debian und Ubuntu aus, und das Fenster in
  Windows, GNOME, KDE Plasma und X11.

## Datenschutz

Die Farbkamera bleibt aus, Ton wird nicht aufgenommen. Das Tiefenbild wird im Arbeitsspeicher auf 40 × 36 Werte verkleinert und
dann verworfen. Das Programm schickt nichts ins Internet. Aufnahmen, Berichte, Präsentationen und Uhr-Exporte stehen in der
`.gitignore`, und ein Test schlägt an, falls sie trotzdem im Repository landen.

## Mitmachen

Ideen, Fehlermeldungen, Übersetzungen und Code sind willkommen, auch auf Deutsch. Wie das geht, steht in
[CONTRIBUTING.md](CONTRIBUTING.md) (auf Englisch), für alle gilt der [Verhaltenskodex](CODE_OF_CONDUCT.md). Bitte nie echte
Schlafdaten veröffentlichen. Sicherheits- und Datenschutzprobleme bitte [vertraulich melden](SECURITY.md).

Die Tests brauchen keine Kamera, denn `simulation.py` spielt Nächte mit bekannten Atemzügen, Pausen und Traumphasen im
Zeitraffer ab:

```
py -m pip install -e ".[test]"
py -m pytest
```

## Versionen und Lizenz

Was neu ist, steht im [Changelog](CHANGELOG.md). Die Versionsnummern folgen [Semantic Versioning](https://semver.org/lang/de/): Eine
neue mittlere Zahl bringt neue Funktionen, eine neue letzte Zahl nur Korrekturen. Bis Version 1.0 können sich mit der mittleren
Zahl auch Befehle oder Dateien ändern.

Nightfathom steht unter der [MIT-Lizenz](LICENSE).
