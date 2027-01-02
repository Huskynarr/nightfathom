"""What the window says about authors, licenses and packages has to stay true."""

import re
from importlib.metadata import PackageNotFoundError, metadata
from pathlib import Path

import pytest

from nightfathom import about

ROOT = Path(__file__).parents[1]


def test_every_dependency_is_listed():
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    always = re.search(r"^dependencies = \[\n(.*?)^\]", project, re.M | re.S)[1]
    optional = re.findall(r"^(?:camera|export|gui|all) = \[(.*)\]", project, re.M)
    assert len(optional) == 4
    assert set(re.findall(r'"([\w-]+)', " ".join([always, *optional]))) == {package for _name, package, *_rest in about._packages()}


@pytest.mark.parametrize("package, license", [(package, license) for _name, package, _purpose, license, _page in about._packages()])
def test_licenses(package, license):
    try:
        found = metadata(package)
    except PackageNotFoundError:
        pytest.skip(f"{package} is not installed")
    text = " ".join([str(found.get("License-Expression")), str(found.get("License")), *(found.get_all("Classifier") or [])])
    assert {"PSF": "Python Software Foundation"}.get(license, license.split("-")[0]) in text       # older versions only say "BSD License"


def test_license_of_nightfathom():
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith(f"{about.LICENSE} License")
    assert f'license = "{about.LICENSE}"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
