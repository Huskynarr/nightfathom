"""Every file the guides link to has to exist, in the repository as well."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("guide", sorted(ROOT.glob("*.md")), ids=lambda guide: guide.name)
def test_links(guide):
    links = re.findall(r"(?:\]\(|src(?:set)?=\")(?!https?:|#)([^)#\"]+)", guide.read_text(encoding="utf-8"))
    assert [link for link in links if not (ROOT / link).exists()] == []
