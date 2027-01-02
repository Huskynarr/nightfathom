# Contributing to Nightfathom

Thanks for your interest! Issues and pull requests are welcome in English or German. Everyone who takes part follows the
[code of conduct](CODE_OF_CONDUCT.md).

## Please never post sleep data

Recordings, reports, presentations, `result.json`, `timeline.csv`, `nights.csv` and watch exports are health data. Keep them out
of issues, pull requests and commits. To show a problem, describe it, or use a simulated night from `py -m nightfathom demo`. An
automatic check rejects such files in the repository.

## Good places to start

- **Translate it.** See below, no programming needed.
- **Test it with your own Kinect** and tell us what works and what does not, especially the automatic recording.
- **Support other hardware,** for example another depth camera or watch.

## Set up

You need Python 3.9 or newer, but no camera.

```
git clone https://github.com/Huskynarr/nightfathom
cd nightfathom
py -m pip install -e ".[test]"
py -m pytest
```

On Linux and macOS use `python3` instead of `py`. The tests take about four minutes. The window is tested without showing it. To watch the
tests click, set the variable `NIGHTFATHOM_UI` to `windows`, `wayland` or `xcb`.

To try a command without a camera, set the variable `NIGHTFATHOM_CAMERA`. With `simulated` every command plays a short night in time
lapse, with `live` somebody lies in the bed in real time. `tests/cli` uses this to try the installed program in PowerShell
(`smoke.ps1`) and in Debian or Ubuntu (`smoke.sh`).

`tests/desktop` opens the window on a whole desktop: `windows.ps1` from the start menu of Windows, `linux.sh` in GNOME, KDE Plasma or X11
without a screen. GitHub runs all of them and attaches pictures to every run, so you can see what a change looks like elsewhere.

## Where things are

| File in `src/nightfathom` | Job |
| --- | --- |
| `camera.py`, `kinect_linux.py`, `simulation.py` | The real Kinect (Windows and Linux) and the simulated one. They offer `open`, `read`, `close`, `now` and `sleep`. |
| `night.py`, `storage.py`, `status.py` | Wait, record, stop, save the night in small parts, and tell other windows about it |
| `breathing.py`, `pauses.py` | Find breathing, movement and breathing pauses in the grid of distances |
| `analysis.py`, `report.py` | Key figures and the nightly report |
| `overview.py`, `doctor.py`, `page.py` | The HTML pages |
| `slides.py`, `export.py` | The slides of a night as PowerPoint, PDF and images, and the table of all nights |
| `watch.py` | Import and compare the sleep stages of a watch |
| `cli.py`, `settings.py`, `schedule.py` | Commands, settings file, automatic start with the Task Scheduler or systemd |
| `ui/`, `desktop.py` | The window, one file per page, and its entry in the start menu. It runs the same commands as the terminal. |
| `i18n.py`, `locales/`, `themes.py` | Languages and colors |
| `about.py` | Authors, license and dependencies, as the window lists them |

To support another camera, write a class with the same five methods that returns the 40 × 36 grid. Nothing else needs to change.

## Add or improve a translation

1. Copy `src/nightfathom/locales/de.json` to your language code, for example `fr.json`.
2. Translate the right-hand side of every line. Leave everything in curly brackets as it is.
3. Adjust `name` and `formats` at the top: what the language calls itself, decimal sign, percent, CSV separator, dates, names of weekdays
   and months.
4. Look at the result with `py -m nightfathom setup --language fr` and `py -m nightfathom demo --nights 1`.

`py -m pytest tests/test_languages.py` tells you what is missing.

## Rules for code

- Every text a person can see goes through `_("English text")` and into every file in `locales/`.
- Colors come from `themes.py` only, and in the window from the system. Tests check that text and marks stay readable in every theme.
- New measurements need a test with a simulated night whose true values are known.
- Only NumPy and Matplotlib as dependencies, and no internet access at run time. That is a promise to the users. The packages for
  the camera, for PowerPoint and for the window (Qt) are optional, everything else has to work without them.
- Code, comments and commit messages are in English.

## Commits and versions

Version numbers follow [Semantic Versioning](https://semver.org), and the commit messages decide about the next one. They follow
[Conventional Commits](https://www.conventionalcommits.org):

| The message starts with | Next version | Example |
| --- | --- | --- |
| `fix:` or `perf:` | 1.4.2 → 1.4.3 | `fix(watch): read exports without a time zone` |
| `feat:` | 1.4.2 → 1.5.0 | `feat(export): table of all nights` |
| `feat!:`, or `BREAKING CHANGE:` further down | 1.4.2 → 2.0.0 | `feat!: new names for the settings` |
| `docs:`, `style:`, `refactor:`, `test:`, `build:`, `ci:`, `chore:` | no new version | `docs: explain the camera angle` |

A change is breaking if existing commands, options, settings or recordings stop working, or if values disappear from `result.json`,
`timeline.csv` or `nights.csv`. Before version 1.0.0 it only raises the middle number.

## Pull requests

- The title starts with a type like a commit message, for example `feat:` or `fix(watch):`. It becomes the message of the squashed
  commit, and GitHub checks it.
- One topic per pull request. For larger changes please open an issue first.
- The tests have to pass on Windows and Linux. GitHub runs them for you.
- If the behavior changes, update `README.md` and `README.de.md`, and add a line to `CHANGELOG.md` under "Unreleased".

By contributing you agree that your work is published under the [MIT license](LICENSE).

## Publish a version

For maintainers:

1. Check that `CHANGELOG.md` describes everything new under "Unreleased".
2. Run `py scripts/release.py`. It finds the next version from the commits since the last one, moves the entries of the changelog
   there, and makes the commit. To choose yourself, add `major`, `minor`, `patch` or a number.
3. Run `git push origin main`.

GitHub does the rest. As soon as a new version number is on `main`, it runs the tests, creates the tag and publishes the version with
its part of the changelog, the zip and the Python package. If something goes wrong on the way, you can try again with
**Run workflow** under [Actions > Release](https://github.com/Huskynarr/nightfathom/actions/workflows/release.yml).
