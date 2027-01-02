# Nightfathom: contactless sleep tracking with an Azure Kinect

**English** | [Deutsch](README.de.md)

[![Tests](https://github.com/Huskynarr/nightfathom/actions/workflows/tests.yml/badge.svg)](https://github.com/Huskynarr/nightfathom/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/Huskynarr/nightfathom?sort=semver&label=release)](https://github.com/Huskynarr/nightfathom/releases/latest)
[![Download ZIP](https://img.shields.io/badge/download-ZIP-blue.svg)](https://github.com/Huskynarr/nightfathom/releases/latest/download/nightfathom.zip)
[![Python 3.9 to 3.14](https://img.shields.io/badge/Python-3.9%20%E2%80%93%203.14-blue.svg)](https://www.python.org/downloads/)
[![Windows 10, 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4.svg)](#windows-10-and-11)
[![Debian, Ubuntu](https://img.shields.io/badge/Linux-Debian%20%7C%20Ubuntu-e95420.svg)](#debian-and-ubuntu)
[![Desktop: GNOME, KDE Plasma](https://img.shields.io/badge/Desktop-GNOME%20%7C%20KDE%20Plasma-4a86cf.svg)](#the-window)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Pull requests welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Maintainer: @Huskynarr](https://img.shields.io/badge/maintainer-%40Huskynarr-blue.svg)](https://github.com/Huskynarr)
[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-ff69b4.svg)](https://github.com/sponsors/Huskynarr)

Nightfathom turns an Azure Kinect depth camera into a sleep tracker. It measures breathing rate, movement, breathing pauses and
likely REM sleep, without touching you. Nightly recordings store no camera images. It notices by itself when someone is in bed and when
they got up. In the morning the report is ready, as a PowerPoint presentation too. You can use it in a window or in the terminal.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/overview-dark.png">
  <img alt="Overview of three nights: one strip per night, with time in bed, calm time, breaths per minute and breathing pauses" src="docs/overview.png">
</picture>

*The charts on this page show simulated nights. About the name: a fathom is an old measure of depth, and to fathom something means to
understand it.*

## How a night works

1. **In the evening** the computer starts the program at the time you chose. It waits until someone breathes in the bed.
2. **At night** it stores a coarse grid of 40 × 36 distances, five times per second. That is about 15 MB per hour.
   A short trip to the bathroom does no harm.
3. **In the morning**, from 5 a.m. on, it stops once the bed has been empty for 20 minutes, analyzes the night and updates the
   overview.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/depth-dark.png">
  <img alt="Depth images of an empty bed and of the same bed with someone in it, and the coarse grid that is stored" src="docs/depth.png">
</picture>

This is what the Kinect really sees: distances, not pictures (dark = close, gray = no measurement). The grid on the right is
everything kept from each frame during a night.

## Install

You need an Azure Kinect DK with its power supply on a USB 3 port, and Python 3.9 to 3.14.

### Windows 10 and 11

Open PowerShell or the command prompt and run these lines one after the other:

```
py -m pip install "nightfathom[all] @ https://github.com/Huskynarr/nightfathom/releases/latest/download/nightfathom.zip"
py -m nightfathom menu
```

Now Nightfathom is in the start menu. Go on with [the first evening](#the-first-evening).

If Python 3.15 or newer is installed as well, write `py -3.14` instead of `py`, because the camera package does not support it yet.

### Debian and Ubuntu

```
sudo apt install pipx
pipx install "nightfathom[all] @ https://github.com/Huskynarr/nightfathom/releases/latest/download/nightfathom.zip"
pipx ensurepath
```

Open a new terminal and run `nightfathom menu`. GNOME and KDE then show Nightfathom among your apps. If your desktop uses X11 instead
of Wayland, the window also needs `sudo apt install libxcb-cursor0`.

The Kinect also needs Microsoft's library and permission to use the camera:

```
wget https://packages.microsoft.com/ubuntu/18.04/prod/pool/main/libk/libk4a1.4/libk4a1.4_1.4.1_amd64.deb
sudo apt install ./libk4a1.4_1.4.1_amd64.deb
nightfathom udev | sudo tee /etc/udev/rules.d/70-azure-kinect.rules
```

Then plug in the camera again.

### The first evening

1. Under **Settings**, choose the folder for the nights, for example on an external drive.
2. Under **Camera**, align the camera. A good view has your upper body in the middle of the image, 1 to 2 m away, seen at an angle
   from above, with nothing in between. The foot end or the side of the bed both work. **Test image in 60 s** gives you time to lie
   down, and a sound tells you when the image is taken.
3. Under **Tonight**, turn on **Every evening at 22:30**. You have to be signed in, the screen may be off. The computer stays awake
   until the night is analyzed. Or press **Start the night** whenever you go to bed.

![Sketch: the camera stands at the foot of the bed and looks down at the upper body from 1 to 2 m away](docs/setup.svg)

The same in the terminal, without a window:

```
py -m nightfathom setup --folder D:/Sleep
py -m nightfathom preview 60
py -m nightfathom schedule 22:30
```

**Try it without a camera:** `demo` makes simulated nights, which takes a few minutes.

**Install less:** `all` stands for `camera` (the Kinect in Windows), `export` (PowerPoint) and `gui` (the window, about 85 MB). If you
only need some of them, write for example `nightfathom[camera,export]`.

**Update:** Run the line with `pip install` again, with pipx add `--force`. Your nights and settings stay as they are.

## The window

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/window-dark.png">
  <img alt="The window: start the night, automatic start every evening, key figures and course of the last night, messages" src="docs/window.png">
</picture>

- **Tonight:** start and stop, automatic start, the last night, and what is going on right now. You can close the window, the night
  goes on.
- **Nights:** every night with its report. Open or export it as PowerPoint, PDF, images or table.
- **Camera:** the live depth image. Drag the mouse over the bed if something next to it moves, for example a fan or a pet.
- **Settings:** folders, end of the night, watch, language and colors.
- **About:** version, source code, authors, license, and everything Nightfathom is built with.

It follows the appearance of Windows, GNOME or KDE, and everything in it is also a command in the terminal.

## Commands

Put `py -m nightfathom` in front of every command in Windows, and `nightfathom` in Linux. They work in PowerShell, in the command
prompt and in every shell of Linux.

| Command | What it does |
| --- | --- |
| `ui` | Open the window. |
| `menu` | Put the window into the start menu or among your apps, `--off` removes it again. |
| `setup --folder D:/Sleep` | Decide where the nights go. More settings are in `nightfathom.ini` in your home folder. |
| `preview 60` | Show the depth image, and take a test image after 60 seconds. |
| `night` | Wait for breathing, record, analyze in the morning. This is what the schedule starts. |
| `status` | What the running night is doing, when the next one starts, and the last result. |
| `stop` | End the running night now and analyze it, even if it runs in the background. |
| `record` | Record right away until you press Q. Use `--minutes 5` for a test. |
| `analyze` | Analyze the last night again, or every night with `--all`. |
| `overview` | Open the page with all nights. |
| `export` | Last night as PowerPoint and PDF, and all nights as a table. Use `--all` for every night. |
| `doctor` | Printable summary of the last 3 nights for your doctor, or more with `--nights 7`. |
| `watch FOLDER` | Import sleep stages from a Samsung Health export and compare them. |
| `schedule 22:30` | Start automatically every evening, `--off` turns it off again. Windows uses a task, Linux a systemd timer. |

If you get up at 4:30 a.m. and stay up, the default settings end the night around 5:02 a.m. After a camera gap of more
than three seconds, detection starts again with fresh readings.
A paused recording allows two extra minutes for a return to bed. Existing tasks keep the old missed-start check until you run `schedule` again with your preferred time. Timed recordings can continue past noon.

When you run `setup`, relative folder names are saved as full paths. Use a positive number for `--minutes`,
`--nights` and `empty_minutes`. The preview delay can be zero.
If `empty_minutes` is zero or negative, the program warns and uses 20 minutes.

## Export

![Four slides of one night: cover with the grid of distances, key figures, likely REM sleep, and what stood out](docs/slides.png)

Every night also becomes a presentation with five slides. You find it in the overview under **Export**, together with the table of
all nights and the doctor's summary, if you have made one.

- **PowerPoint:** The texts can be edited, the charts are pictures. Slides you add get the same look. A presentation you have
  changed is never overwritten, it is kept under another name.
- **PDF:** The same slides for reading and sharing.
- **Images:** `export --format png` makes one image per slide.
- **Table:** `nights.csv` has one line per night with all key figures. It opens in Excel.

`export` makes these files again, for example for all nights with `--all`, on a light background with `--theme light`, or in a folder
of your choice with `--to C:/Users/you/Desktop`.

With `--to`, presentation filenames include the recording folder name, for example
`2026-01-14_22-00-00 presentation.pdf`. This keeps two recordings from one evening separate.
If PowerPoint locks a presentation, automatic analysis still tries to update the PDF.

### Reading the numbers

- In `nights.csv`, coverage is the share of the recording between the first and last usable frames with data.
  Gaps up to three seconds are filled in. Longer gaps count towards missing time and can include a deliberate pause.
  They also break a still stretch, which counts only complete 30-second periods in bed without detected movement.
  Run `analyze` again to fill these columns for older recordings.
- With at least two evenings, `overview` prints typical bed and rise times and how much they vary.
  Each evening counts once, from the first to the last occupied period. Times are grouped from noon to noon.
  The figures are medians and median absolute deviations in minutes. Time in bed is not a measure of sleep duration.
- When the clocks change, `timeline.csv` includes the local UTC offset. Charts keep the starting offset to show elapsed time.

### If a recording is interrupted

The main and fallback folders are the same by default. Choose a different drive for the main folder with `setup --folder PATH`
to protect against a drive failure. After three failed saves the recorder tries the separate fallback folder.
Look in the log for the folder marked `_recovered`. Damaged parts are skipped where possible.
After 15 minutes of unsaved live frames (excluding up to 15 minutes of buffered lead frames) the recorder stops for a final save attempt. Unsaved data can be lost.
If the recovered tail is under 90 seconds, the report uses the original folder when enough data is still available there.
Copy the matching parts into the original folder and run `analyze ORIGINAL_FOLDER`. Check the combined report before removing copies.
Recordings started in the same second and repeated demos get separate folders.

`watch PATH` imports the comparison once. To include it when you repeat the analysis, use `setup --watch PATH`.

## Languages and appearance

Everything comes in English and German. Nightfathom follows the language of your system.

Window, reports and overview come in light, dark and two high-contrast themes. They follow Windows, GNOME or KDE, including their high
contrast. The doctor's summary stays light because it is made for paper.

To choose by hand, use **Settings** > **Appearance** in the window, or `setup --language de --theme contrast-dark` (`auto`, `light`,
`dark`, `contrast-light`, `contrast-dark`). The overview can also be switched in its top right corner.

To add a language, copy [`locales/de.json`](src/nightfathom/locales/de.json), translate the right-hand side and open a pull
request. No code is needed, and a test tells you if something is missing.

## What it measures

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/report-dark.png">
  <img alt="Nightly report with movement, breathing rate and the variation of breath intervals over time" src="docs/report.png">
</picture>

- **Breathing:** With every breath the blanket rises by a few millimeters. The program looks for tiles that swing together at a
  breathing rhythm. This works under a blanket too.
- **Movement:** A tile counts as moving when its distance jumps by more than 15 mm within a second.
- **Breathing pauses:** At least 10 seconds without visible breathing movement in the middle of calm breathing.
- **Likely REM sleep:** In REM sleep breathing becomes irregular. This is an estimate, not a measurement.

Every night gets a folder with `report.png`, the presentation, `timeline.csv` (every 30 seconds, for Excel) and `result.json`.

Likely REM periods stop where the timeline marks an empty bed or missing data. Pause durations count only the samples
in the detected interval. Run `analyze` again to update older results.
Only movements during time in bed count towards the totals. Batch analysis and export continue past a short recording and report failure at the end.
Short twitches count only during likely sleep, and the doctor’s sheet shows them per hour of it. Sleep is likely when larger or longer
movements take up at most 15% of the ten minutes around it. That leaves out the time before falling asleep, and lying awake at night.
Likely REM periods start half an hour after falling asleep at the earliest.
The doctor’s sheet shows up to three nights per table. On small screens you can scroll each table sideways.

If something next to the bed moves (a fan, a curtain, a pet's basket), narrow down the area in the window under **Camera**, or with
`setup --area 0 12 34 36` (first column, first row, last column, last row). The map in the report helps with that.

## Compare it with a Samsung watch

1. In Samsung Health: **Settings** > **Download personal data**.
2. Copy the folder `samsunghealth_...` from the phone to the PC.
3. Choose this folder in the window under **Settings** > **Samsung watch** and press **Import now**, or run
   `py -m nightfathom watch C:/Users/you/Downloads/samsunghealth_...`

Report, overview and doctor's summary then show the sleep stages of the watch as well.

The comparison uses sleep stages that overlap the recording. A bad timestamp in one row no longer hides other
usable rows.
If one ZIP in a folder is damaged, the other exports can still be read.

## Limits

- **Not a medical device.** It can neither confirm nor rule out sleep apnea. During obstructive pauses the chest keeps moving, so
  the camera can miss them.
- It does not measure air flow, oxygen, pulse, brain waves or snoring.
- It is made for one person. With two people in view it is unclear whose breathing is counted.
- **What has been tested:** the analysis on three real nights of one person and on simulated nights, the automatic recording only
  in the simulation so far. In Linux everything has run with a simulated camera only, not with a real Kinect. After every change, tests
  use the commands in PowerShell 5.1 and 7, Debian and Ubuntu, and the window in Windows, GNOME, KDE Plasma and X11.

## Privacy

The color camera stays off and no sound is recorded. During a night, the depth image is reduced to 40 × 36 values in memory and then thrown away.
The program sends nothing to the internet. Recordings, reports, presentations and watch exports are listed in `.gitignore`, and a
test fails if they end up in the repository anyway.

The `preview` command and the test image button in the window save a depth image as `depth.png` in the recordings folder.
The next test image replaces it. You can delete this file after aligning the camera.

## Contribute

Ideas, bug reports, translations and code are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how it works, and everyone
follows the [code of conduct](CODE_OF_CONDUCT.md). Please never post real sleep data. Report security and privacy problems
[privately](SECURITY.md).

The tests need no camera, because `simulation.py` plays nights with known breaths, pauses and dreams in time lapse:

```
py -m pip install -e ".[test]"
py -m pytest
```

## Versions and license

The [changelog](CHANGELOG.md) says what is new. Version numbers follow [Semantic Versioning](https://semver.org): a new middle
number brings new features, a new last number only fixes. Until version 1.0 a new middle number may also change commands or files.

Nightfathom is published under the [MIT license](LICENSE).
