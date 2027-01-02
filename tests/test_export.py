import copy
import csv
import shutil
import string
import sys
from dataclasses import replace

import matplotlib.image
import pytest

from nightfathom import cli, export, i18n, overview, slides, themes
from nightfathom.analysis import analyze, load_result
from nightfathom.settings import save


@pytest.fixture(scope="module")
def night(recorded):
    s, folder, _messages = recorded
    r = load_result(folder)
    return r if r and "series" in r else analyze(folder, s, say=lambda _text: None)


@pytest.fixture
def own_copy(recorded, night, tmp_path, monkeypatch):
    """The recorded night in a folder of its own: (settings, folder)."""
    s, folder, _messages = recorded
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))
    monkeypatch.setattr(cli.webbrowser, "open", lambda _page: None)
    copy = tmp_path / "ssd" / folder.name
    shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("presentation*", "part_*"))
    s = replace(s, folder=tmp_path / "ssd", fallback=tmp_path / "ssd")
    save(s)
    return s, copy


def test_fragment_of_a_font_is_not_used(tmp_path, monkeypatch):
    """There are computers on which "Segoe UI" leads to a font without umlauts."""
    from fontTools import subset, ttLib
    from matplotlib import font_manager

    font = ttLib.TTFont(f"{matplotlib.get_data_path()}/fonts/ttf/DejaVuSansMono.ttf")
    fragment = subset.Subsetter()
    fragment.populate(text=string.printable)
    fragment.subset(font)
    for record in font["name"].names:
        if record.nameID in (1, 16):
            record.string = "Segoe UI"
    font.save(tmp_path / "fragment.ttf")

    fonts = copy.copy(font_manager.fontManager)
    fonts.ttflist = [entry for entry in fonts.ttflist if entry.name != "Segoe UI"]
    monkeypatch.setattr(font_manager, "fontManager", fonts)
    before = slides._font()
    fonts.addfont(str(tmp_path / "fragment.ttf"))
    assert "Segoe UI" in {entry.name for entry in fonts.ttflist}
    assert slides._font() == before != "Segoe UI"


def texts(deck):
    return [shape.text_frame.text for sheet in deck.slides for shape in sheet.shapes if shape.has_text_frame]


@pytest.mark.parametrize("language, words", [
    ("en", ("The night at a glance", "15.1", "2 phases that look like REM sleep", "One breathing pause of")),
    ("de", ("Die Nacht im Überblick", "15,1", "2 Phasen, die nach Traumschlaf aussehen", "Eine Atempause von"))])
def test_presentation(night, tmp_path, caplog, language, words):
    from pptx import Presentation
    from pptx.opc.constants import RELATIONSHIP_TYPE
    i18n.use(language)
    files = export.write_presentation(tmp_path, {**night, "watch": None}, ("pptx", "pdf", "png"))
    assert [file.name for file in files] == ["presentation.pptx", "presentation.pdf", *(f"presentation-{i}.png" for i in range(1, 6))]
    deck = Presentation(files[0])
    assert len(deck.slides) == 5 and all(sheet.shapes.title.text_frame.text for sheet in deck.slides)
    everything = "\n".join(texts(deck))
    assert all(word in everything for word in words) and "{" not in everything
    for sheet in deck.slides:                                               # nothing sticks out, every chart is described
        for shape in sheet.shapes:
            assert shape.left >= 0 and shape.top >= 0
            assert shape.left + shape.width <= deck.slide_width and shape.top + shape.height <= deck.slide_height
            if shape.shape_type == 13:
                assert shape._element.nvPicPr.cNvPr.get("descr")
    theme = deck.slide_master.part.part_related_by(RELATIONSHIP_TYPE.THEME).blob.decode("utf-8")       # for slides added by hand
    assert "Segoe UI" in theme and themes.THEMES["dark"]["background"][1:].upper() in theme
    assert files[1].read_bytes()[:5] == b"%PDF-" and matplotlib.image.imread(files[2]).shape[:2] == (1080, 1920)
    assert not caplog.records                                               # no chatter of the font library in the terminal


def test_watch_on_the_slides(night, tmp_path):
    from pptx import Presentation
    watch = {"minutes": {}, "rem": [{"start": night["dreams"][0]["start"], "end": night["dreams"][0]["end"]},
                                    {"start": night["dreams"][1]["end"], "end": night["dreams"][1]["end"]}],
             "rem_phases": 2, "rem_found": 1, "start_offset_min": [1, None], "kappa_rem": 0.5}
    export.write_presentation(tmp_path, {**night, "watch": watch}, ("pptx",))
    everything = "\n".join(texts(Presentation(tmp_path / "presentation.pptx")))
    assert "1 of 2 REM phases of the watch found" in everything and "at most 1 min apart" in everything


def test_quiet_night_without_findings(night):
    """No pauses, no twitches, no dreams, hardly any signal: fewer rows, but no crash."""
    n = len(night["status"])
    quiet = {**night, "pauses": [], "twitches": [], "dreams": [], "watch": None, "breathing": {"median": None, "p10": None, "p90": None},
             "series": {"breathing": [None] * n, "variation": [None] * n, "moving_s": [0] * n}}
    deck = slides.slides_for(quiet)
    assert deck[2].title == "No clear sign of REM sleep"
    for slide in deck:
        slides._figure(slide, themes.THEMES["light"])


def test_table(own_copy):
    s, _folder = own_copy
    i18n.use("de")
    [head, row] = list(csv.reader(export.write_table(s).read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    values = dict(zip(head, row))
    assert values["Abend"] == "2026-01-14" and values["Atemzüge pro Minute"] == "15,1" and values["Atempausen"] == "1"
    assert values["REM-Phasen der Uhr"] in ("", "2")


def test_command_and_overview(own_copy, tmp_path, capsys):
    s, folder = own_copy
    before = overview.write(s).read_text(encoding="utf-8")
    assert "presentation" not in before and 'href="nights.csv"' in before
    cli.main(["export"])
    page = (s.folder / "overview.html").read_text(encoding="utf-8")
    assert page.count(f'href="{folder.name}/presentation.pptx"') == 2 and page.count(f'href="{folder.name}/presentation.pdf"') == 2
    cli.main(["export", "--format", "png", "--to", str(tmp_path / "out"), "--theme", "light"])
    images = sorted((tmp_path / "out").iterdir())
    assert len(images) == 5 and images[0].name == f"{folder.name} presentation-1.png"
    assert matplotlib.image.imread(images[1])[0, 0, :3].tolist() == [1, 1, 1]


def test_without_the_powerpoint_package(own_copy, monkeypatch, capsys):
    s, folder = own_copy
    monkeypatch.setattr(export, "find_spec", lambda _name: None)
    cli.main(["export"])
    assert "pip install python-pptx" in capsys.readouterr().out
    assert (folder / "presentation.pdf").exists() and not (folder / "presentation.pptx").exists()
    with pytest.raises(SystemExit, match=r"python-pptx"):
        cli.main(["export", "--format", "pptx"])


def test_files_that_are_open_in_excel(own_copy, monkeypatch):
    s, _folder = own_copy

    def locked(*_arguments, **_options):
        raise PermissionError(13, "Permission denied", "nights.csv")

    messages = []
    monkeypatch.setattr(export, "write_table", locked)
    assert overview.write(s, messages.append).exists() and "nights.csv is open in another program" in messages[0]
    with pytest.raises(SystemExit, match=r"I cannot write nights\.csv"):
        cli.main(["export", "--format", "csv"])


def test_changed_presentation_is_kept(own_copy, night):
    from pptx import Presentation
    _s, folder = own_copy
    file, messages = folder / "presentation.pptx", []
    export.write_presentation(folder, night, ("pptx",), say=messages.append)
    export.write_presentation(folder, night, ("pptx",), say=messages.append)
    assert messages == [] and not list(folder.glob("*-changed*"))
    deck = Presentation(file)
    deck.core_properties.last_modified_by = "Tiefschlaf"                    # written by us, before the new name
    deck.save(file)
    export.write_presentation(folder, night, ("pptx",), say=messages.append)
    assert messages == []
    for name in ("presentation-changed.pptx", "presentation-changed-2.pptx"):
        deck = Presentation(file)
        deck.slides[0].shapes.title.text_frame.text, deck.core_properties.last_modified_by = name, "Somebody"
        deck.save(file)
        export.write_presentation(folder, night, ("pptx",), say=messages.append)
        assert texts(Presentation(folder / name))[0] == name and name in messages[-1]
        assert name not in texts(Presentation(file))


def test_new_analysis_renews_the_slides(recorded, tmp_path, monkeypatch):
    s, folder, _messages = recorded
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "nightfathom.ini"))
    monkeypatch.setattr(cli.webbrowser, "open", lambda _page: None)
    copy = tmp_path / "ssd" / folder.name
    shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("presentation*"))
    save(replace(s, folder=tmp_path / "ssd", fallback=tmp_path / "ssd"))
    cli.main(["analyze"])
    assert (copy / "presentation.pptx").exists() and "presentation.pdf" in (tmp_path / "ssd" / "overview.html").read_text(encoding="utf-8")


def test_failed_export_does_not_stop_the_night(monkeypatch, tmp_path):
    messages = []
    monkeypatch.setattr(export, "write_presentation", lambda *_a, **_k: 1 / 0)
    cli._slides(tmp_path, {"in_bed_min": 400}, messages.append)
    assert all("ZeroDivisionError: division by zero" in message for message in messages)
    assert any("pdf:" in message for message in messages) and sys.exc_info()[0] is None


def test_two_exports_same_evening(tmp_path, monkeypatch):
    monkeypatch.setattr(slides, "slides_for", lambda r: [])
    monkeypatch.setattr(slides, "write_pdf", lambda deck, file, color: file.touch())
    result = {"status": "x", "segment_s": 30, "start": "2026-01-14T22:00", "end": "2026-01-15T06:00"}
    for name in ("2026-01-14_22-00-00", "2026-01-15_02-00-00"):
        export.write_presentation(tmp_path / name, dict(result, recording=name), ("pdf",), target=tmp_path)
    assert len(list(tmp_path.glob("*.pdf"))) == 2


def test_export_from_current_directory(tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(slides, "slides_for", lambda r: [])
    monkeypatch.setattr(slides, "write_pdf", lambda deck, file, color: file.touch())
    result = {"status": "c", "segment_s": 30, "start": "2026-01-14T22:00", "end": "2026-01-15T06:00"}
    [file] = export.write_presentation(Path("."), result, ("pdf",), target=tmp_path)
    assert file.name == f"{tmp_path.name} presentation.pdf"


def test_locked_powerpoint_does_not_block_pdf(monkeypatch, tmp_path):
    def write(folder, result, formats, **kwargs):
        if "pptx" in formats:
            raise PermissionError("locked")
        (folder / "presentation.pdf").touch()

    monkeypatch.setattr(export, "powerpoint_possible", lambda: True)
    monkeypatch.setattr(export, "write_presentation", write)
    cli._slides(tmp_path, {"in_bed_min": 400}, print)
    assert (tmp_path / "presentation.pdf").exists()


def test_local_wake_time_on_cover_and_doctor_sheet(night):
    from nightfathom import doctor

    result = dict(night, local_bed_times=["2026-10-24T22:00:00+02:00", "2026-10-25T06:17:00+01:00"])
    assert "06:17" in doctor.page([result])
    cover = slides.slides_for(result)[0]
    assert any("6:17" in item[-1].get("text", "") for item in cover.items)
