# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.14.0] - 2027-01-02

### Added
- The page About in the window: version, source code, authors, license, and all dependencies with their versions and licenses. One
  button copies the versions for a bug report.

## [0.13.0] - 2027-01-02

### Added
- Recording coverage, missing time, longest gap and longest still stretch in the nightly table.
- Typical bed and rise times and their variation in the overview command.

### Fixed
- Keep recordings apart, report failed saves and recover usable parts after drive failures.
- Stop paused nights after an early wake-up. Run `schedule` again to use the chosen start time when checking for missed starts.
- Use the recording folder name for `export --to` and update the PDF even when PowerPoint is locked during analysis.
- Keep events out of gaps, and continue batch analysis after an unreadable night.
- Keep usable Samsung Health data when another export is damaged. Only compare matching sleep stages.
- Keep setup paths stable and reject invalid limits. Non-positive `empty_minutes` falls back to 20 minutes.
- Breathing pauses came out 0.2 s too long. Run `analyze` again to correct older nights, a pause of just 10 s can drop out.
- Short twitches no longer count while somebody lies awake, above all before falling asleep. The doctor's sheet shows them per hour of
  likely sleep instead of per night. Likely REM sleep starts half an hour after falling asleep at the earliest, no longer after going
  to bed. Run `analyze` again to correct older nights.
- PDF and images of the presentation no longer show boxes instead of umlauts on computers where the name Segoe UI leads to an
  incomplete font.

## [0.12.0] - 2027-01-02

### Added
- A window for Windows, GNOME and KDE, next to the commands in the terminal. Start and stop the night and see what it is doing, set the
  automatic start, look at every night with its report, export, import the watch, change the settings. Open it with
  `py -m nightfathom ui`, or put it into the start menu with `py -m nightfathom menu`
- Align the camera with a live depth image, choose the part that counts with the mouse, and take a test image with a countdown
- `nightfathom[all]` installs everything at once: camera, PowerPoint and window
- Tests on GitHub use the window in Windows, GNOME, KDE Plasma and X11, and attach pictures of it

### Fixed
- `stop` and the key Q work at once while the camera is missing, before it took up to a minute
- The PDF export no longer prints remarks about fonts

## [0.11.0] - 2027-01-02

### Added
- Debian and Ubuntu: installation with pipx, automatic start with a systemd timer of your user, the computer stays awake during the
  night, and reports follow dark mode and high contrast of GNOME and KDE. The Kinect is used through Microsoft's library `libk4a`,
  and `udev` prints the rule that gives access to it. Tested with a simulated camera only
- `status` shows what the running night is doing, when the next one starts, and the last result
- `--no-open` keeps commands from opening their results in the browser
- Installation with a single line, without downloading and unpacking anything

### Changed
- Only one night can run at a time, so that two programs do not fight for the camera

## [0.10.0] - 2027-01-02

### Added
- Every night as a presentation with five slides: PowerPoint with editable texts, PDF, or images with `export --format png`.
  PowerPoint needs one more package: `py -m pip install ".[camera,export]"`
- `nights.csv`, a table of all nights for Excel
- Export menu in the overview, and links to the slides of every night
- The curves of the night in `result.json`, one value every 30 seconds
- New versions are published automatically on GitHub, see "Publish a version" in the contributing guide

### Changed
- The project is called Nightfathom now, before it was Tiefschlaf. The commands start with `py -m nightfathom`. Settings from
  `tiefschlaf.ini` are still read, and `schedule` replaces the old task in Windows
- The dark theme has the same night blue as the slides
- A clear message when a file is still open in Excel or PowerPoint

## [0.9.0] - 2027-01-01

First version, still under the name Tiefschlaf.

### Added
- Automatic nights: starts every evening, waits for someone to breathe in the bed, records, stops in the morning
- Analysis of breathing rate, movement, breathing pauses, twitches and likely REM sleep
- Overview of all nights, nightly report and a printable summary for a doctor's appointment
- Import of sleep stages from Samsung Health and comparison with the Kinect
- English and German
- Light, dark and high-contrast themes that follow Windows
- Simulated nights for trying it out and for the tests, no camera needed

[Unreleased]: https://github.com/Huskynarr/nightfathom/compare/v0.14.0...HEAD
[0.14.0]: https://github.com/Huskynarr/nightfathom/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/Huskynarr/nightfathom/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/Huskynarr/nightfathom/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/Huskynarr/nightfathom/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/Huskynarr/nightfathom/compare/4965d82...v0.10.0
[0.9.0]: https://github.com/Huskynarr/nightfathom/tree/4965d82
