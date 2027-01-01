"""Prepare a release according to semantic versioning.

    python scripts/release.py          next version from the commits since the last one
    python scripts/release.py minor    or choose it: major, minor, patch, or a number like 1.0.0

With --tag it only prints the tag of the version in the code, with --notes its part of the changelog. GitHub uses both.

Commits follow Conventional Commits: "feat:" makes a minor version, "fix:" and "perf:" a patch, a "!" before the colon or
"BREAKING CHANGE" a major one. Before 1.0.0 a breaking change only raises the minor version.
"""

from __future__ import annotations

import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[1]
CODE, CHANGELOG = ROOT / "src" / "nightfathom" / "__init__.py", ROOT / "CHANGELOG.md"
REPOSITORY = "https://github.com/Huskynarr/nightfathom"
NUMBER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def git(*arguments) -> str:
    return subprocess.run(["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def code_version() -> str:
    return re.search(r'__version__ = "(.+)"', CODE.read_text(encoding="utf-8"))[1]


def bump_for(messages) -> str | None:
    """Which kind of version do these commit messages ask for?"""
    kinds = set()
    for message in messages:
        head = re.match(r"(\w+)(\([^)]+\))?(!)?: ", message)
        if (head and head[3]) or re.search(r"^BREAKING[ -]CHANGE: ", message, re.M):
            kinds.add("major")
        elif head:
            kinds.add({"feat": "minor", "fix": "patch", "perf": "patch"}.get(head[1]))
    return next((kind for kind in ("major", "minor", "patch") if kind in kinds), None)


def next_version(version: str, bump: str) -> str:
    if NUMBER.fullmatch(bump):
        return bump
    major, minor, patch = map(int, version.split("."))
    if bump == "major" and major == 0:
        bump = "minor"
    return {"major": f"{major + 1}.0.0", "minor": f"{major}.{minor + 1}.0", "patch": f"{major}.{minor}.{patch + 1}"}[bump]


def notes(changelog: str, version: str) -> str:
    """The section of one version, without its heading and without the link list at the end."""
    section = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", changelog, re.M | re.S)
    return section[1].strip() if section else ""


def new_section(changelog: str, old: str, new: str, today: str) -> str:
    """Turn "Unreleased" into the new version and keep the links at the end up to date."""
    changelog = changelog.replace("## [Unreleased]\n", f"## [Unreleased]\n\n## [{new}] - {today}\n", 1)
    return changelog.replace(f"[Unreleased]: {REPOSITORY}/compare/v{old}...HEAD",
                             f"[Unreleased]: {REPOSITORY}/compare/v{new}...HEAD\n[{new}]: {REPOSITORY}/compare/v{old}...v{new}", 1)


def main(arguments):
    changelog = CHANGELOG.read_text(encoding="utf-8")
    if arguments == ["--tag"]:
        return print(f"v{code_version()}")
    if arguments == ["--notes"]:
        text = notes(changelog, code_version())
        if not text:
            raise SystemExit(f"CHANGELOG.md has no section for {code_version()}.")
        return print(text)

    if git("status", "--porcelain"):
        raise SystemExit("There are changes that are not committed yet.")
    old = code_version()
    if not git("tag", "--list", f"v{old}"):
        raise SystemExit(f"v{old} is not published yet, or its tag is missing here: git fetch --tags")
    bump = arguments[0] if arguments else bump_for(git("log", f"v{old}..HEAD", "--format=%B%x00").split("\0\n"))
    if not bump:
        raise SystemExit(f"Nothing since v{old} that needs a new version.")
    if not notes(changelog, "Unreleased"):
        raise SystemExit('Please describe the changes under "Unreleased" in CHANGELOG.md first.')
    new = next_version(old, bump)
    CHANGELOG.write_text(new_section(changelog, old, new, f"{date.today():%Y-%m-%d}"), encoding="utf-8")
    CODE.write_text(CODE.read_text(encoding="utf-8").replace(f'"{old}"', f'"{new}"'), encoding="utf-8")
    git("commit", "-am", f"chore(release): v{new}")
    git("tag", "-a", f"v{new}", "-m", f"v{new}")
    print(f"v{old} -> v{new}. Publish it with: git push origin main v{new}\n"
          f"Or push only main, and then press Run workflow on {REPOSITORY}/actions/workflows/release.yml")


if __name__ == "__main__":
    main(sys.argv[1:])
