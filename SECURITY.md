# Security policy

Tiefschlaf records health data in a bedroom, so security and privacy problems are taken seriously.

## Supported versions

Fixes go into the latest version on the `main` branch. Older versions are not maintained.

## Report a problem

Please **do not open a public issue**. Use GitHub's private form instead, only the maintainer can read it:
<https://github.com/Huskynarr/tiefschlaf/security/advisories/new>

Describe what happens, how to reproduce it and what it could lead to. Please do not attach real sleep data. Expect a first answer
within about a week. If you like, you will be credited once the fix is published.

## What counts

- Sleep data leaves the computer, or ends up somewhere the user does not expect it
- The camera records although it should not, for example after `stop` or `schedule --off`
- A prepared recording, settings file or watch export runs code or overwrites files
- The scheduled task can be used to start something else

Problems in the Kinect driver or in Python packages are best reported to their own projects.
