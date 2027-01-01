# Contributing to Tiefschlaf

Thanks for your interest! Issues and pull requests are welcome in English or German. Everyone who takes part follows the
[code of conduct](CODE_OF_CONDUCT.md).

## Please never post sleep data

Recordings, reports, `result.json`, `timeline.csv` and watch exports are health data. Keep them out of issues, pull requests and
commits. To show a problem, describe it, or use a simulated night from `py -m tiefschlaf demo`. An automatic check rejects such
files in the repository.

## Good places to start

- **Translate it.** See below, no programming needed.
- **Test it with your own Kinect** and tell us what works and what does not, especially the automatic recording.
- **Support other hardware,** for example another depth camera or watch.

## Set up

You need Python 3.9 or newer, but no camera.

```
git clone https://github.com/Huskynarr/tiefschlaf
cd tiefschlaf
py -m pip install -e ".[test]"
py -m pytest
```

On Linux and macOS use `python3` instead of `py`. The tests take about two minutes.

## Where things are

| File in `src/tiefschlaf` | Job |
| --- | --- |
| `camera.py`, `simulation.py` | The real and the simulated Kinect. Both offer `open`, `read`, `close`, `now` and `sleep`. |
| `night.py`, `storage.py` | Wait, record, stop, and save the night in small parts |
| `breathing.py`, `pauses.py` | Find breathing, movement and breathing pauses in the grid of distances |
| `analysis.py`, `report.py` | Key figures and the nightly report |
| `overview.py`, `doctor.py`, `page.py` | The HTML pages |
| `watch.py` | Import and compare the sleep stages of a watch |
| `cli.py`, `settings.py`, `schedule.py` | Commands, settings file, Windows Task Scheduler |
| `i18n.py`, `locales/`, `themes.py` | Languages and colors |

To support another camera, write a class with the same five methods that returns the 40 × 36 grid. Nothing else needs to change.

## Add or improve a translation

1. Copy `src/tiefschlaf/locales/de.json` to your language code, for example `fr.json`.
2. Translate the right-hand side of every line. Leave everything in curly brackets as it is.
3. Adjust `formats` at the top: decimal sign, percent, CSV separator, dates, names of weekdays and months.
4. Look at the result with `py -m tiefschlaf setup --language fr` and `py -m tiefschlaf demo --nights 1`.

`py -m pytest tests/test_languages.py` tells you what is missing.

## Rules for code

- Every text a person can see goes through `_("English text")` and into every file in `locales/`.
- Colors come from `themes.py` only. A test checks that text and marks stay readable in every theme.
- New measurements need a test with a simulated night whose true values are known.
- Only NumPy and Matplotlib as dependencies, and no internet access at run time. That is a promise to the users.
- Code, comments and commit messages are in English.

## Pull requests

- One topic per pull request. For larger changes please open an issue first.
- The tests have to pass on Windows and Linux. GitHub runs them for you.
- If the behavior changes, update `README.md` and `README.de.md`, and add a line to `CHANGELOG.md` under "Unreleased".

By contributing you agree that your work is published under the [MIT license](LICENSE).
