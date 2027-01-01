"""The version in the code, the changelog and the rules for the next version."""

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("release", ROOT / "scripts" / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_version_and_changelog_match():
    version = release.code_version()
    assert release.NUMBER.fullmatch(version) and release.notes(CHANGELOG, version)
    versions = re.findall(r"^## \[(\d.+?)\]", CHANGELOG, re.M)
    assert versions[0] == version and versions == sorted(versions, key=lambda v: tuple(map(int, v.split("."))), reverse=True)
    assert all(f"\n[{name}]: {release.REPOSITORY}/" in CHANGELOG for name in ("Unreleased", *versions))


def test_what_github_asks_for(capsys):
    release.main(["--tag"])
    release.main(["--notes"])
    tag, notes = capsys.readouterr().out.split("\n", 1)
    assert tag == f"v{release.code_version()}" and notes.startswith("### ") and "## [" not in notes


@pytest.mark.parametrize("messages, bump", [
    (["docs: typo", "chore: cleanup"], None),
    (["fix: crash without camera", "docs: typo"], "patch"),
    (["fix: one", "feat(export): slides", "perf: faster"], "minor"),
    (["feat!: new file format"], "major"),
    (["fix: x\n\nBREAKING CHANGE: settings have new names"], "major"),
    (["Merge branch main", "no type at all"], None)])
def test_bump(messages, bump):
    assert release.bump_for(messages) == bump


def test_next_version():
    assert [release.next_version("1.4.2", bump) for bump in ("major", "minor", "patch", "3.0.0")] == ["2.0.0", "1.5.0", "1.4.3", "3.0.0"]
    assert release.next_version("0.9.3", "major") == "0.10.0"


def test_new_section():
    text = (f"# Changelog\n\n## [Unreleased]\n\n### Added\n- x\n\n## [0.1.0] - 2026-01-01\n- y\n\n"
            f"[Unreleased]: {release.REPOSITORY}/compare/v0.1.0...HEAD\n[0.1.0]: {release.REPOSITORY}/releases/tag/v0.1.0\n")
    new = release.new_section(text, "0.1.0", "0.2.0", "2026-02-02")
    assert release.notes(new, "0.2.0") == "### Added\n- x" and release.notes(new, "Unreleased") == "" and release.notes(new, "0.1.0") == "- y"
    assert f"[Unreleased]: {release.REPOSITORY}/compare/v0.2.0...HEAD\n[0.2.0]: {release.REPOSITORY}/compare/v0.1.0...v0.2.0\n" in new
