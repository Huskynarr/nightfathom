import csv
import json
import shutil
from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest

from conftest import at
from nightfathom import doctor, i18n, overview
from nightfathom.analysis import CALM, EMPTY, analyze, likely_asleep, likely_dreams, movement_events, twitches_in_series
from nightfathom.page import evening_of, in_bed


@pytest.fixture(scope="module")
def result(recorded):
    s, folder, _messages = recorded
    stages = [{"stage": "rem", "start": at("04:31"), "end": at("04:45")}, {"stage": "light", "start": at("04:45"), "end": at("05:30")},
              {"stage": "rem", "start": at("05:30"), "end": at("05:44")}, {"stage": "awake", "start": at("05:44"), "end": at("05:59")}]
    return analyze(folder, s, stages, lambda _text: None)


def minutes(text):
    return (datetime.fromisoformat(text).timestamp() - at("03:30")) / 60


def test_time_in_bed(result):
    assert result["in_bed_min"] == pytest.approx(124, abs=3)                # 20 to 80 and 86 to 150
    start, end = in_bed(result)
    assert f"{start:%H:%M}" in ("03:49", "03:50") and f"{end:%H:%M}" in ("06:00", "06:01")
    assert f"{evening_of(result):%d.%m.}" == "14.01."                       # four in the morning belongs to the evening before


def test_breathing_and_pause(result):
    assert result["breathing"]["median"] == pytest.approx(15, abs=1.2) and result["signal_percent"] > 90
    assert len(result["pauses"]) == 1
    assert minutes(result["pauses"][0]["time"]) == pytest.approx(105, abs=0.5)
    assert result["pauses"][0]["seconds"] == pytest.approx(14, abs=3)


def test_dreams_and_watch(result):
    assert [round(minutes(p["start"]), -1) for p in result["dreams"]] == [60, 120]
    assert result["watch"]["rem_phases"] == result["watch"]["rem_found"] == 2
    assert result["watch"]["kappa_rem"] > 0.5
    assert result["watch"]["minutes"] == {"awake": 15, "light": 45, "deep": 0, "rem": 28}


def test_files(recorded, result):
    folder = recorded[1]
    assert json.loads((folder / "result.json").read_text(encoding="utf-8")) == result
    assert (folder / "report.png").stat().st_size > 50_000
    rows = list(csv.reader((folder / "timeline.csv").read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == len(result["status"]) + 1 and rows[60][1] == "calm" and "." in rows[60][2]


@pytest.mark.parametrize("language, words", [
    ("en", ("1 night", "2 of 2", "Sleep measurement at home", "14 Jan 2026", "15.1", "2 nights")),
    ("de", ("1 Nacht", "2 von 2", "Schlafmessung zu Hause", "14.01.2026", "15,1", "2 Nächte"))])
def test_pages(recorded, result, language, words):
    i18n.use(language)
    s, folder, _messages = recorded
    table = overview.write(s).read_text(encoding="utf-8")
    sheet = doctor.write(s).read_text(encoding="utf-8")
    assert f'href="{folder.name}/report.png"' in table and words[0] in table and words[1] in table
    assert all(word in sheet for word in words[2:5]) and f'<html lang="{language}">' in sheet
    mixed = doctor.page([{**result, "watch": None}, result])
    assert mixed.count("<figure>") == 2 and words[5] in mixed
    for html in (table, sheet):                                             # one file, nothing is loaded from elsewhere
        body = html.split("<body>")[1]
        assert "src=" not in html and "@import" not in html and "url(" not in html
        assert "nan" not in body.lower() and "{" not in body.split("</script>")[-1]


def test_wrong_area_finds_nobody(recorded, tmp_path):
    """Area next to the bed: no breathing, no night in the overview, but no crash either."""
    s, folder, _messages = recorded
    copy = tmp_path / "ssd" / folder.name
    shutil.copytree(folder, copy)
    s = replace(s, folder=tmp_path / "ssd", fallback=tmp_path / "ssd", area=(0, 0, 6, 6))
    later = [{"stage": "rem", "start": at("12:00"), "end": at("12:05")}]
    r = analyze(copy, s, later, say=lambda _text: None)
    assert r["watch"] is None
    assert r["in_bed_min"] == 0 and r["breathing"]["median"] is None and r["pauses"] == []
    assert overview.write(s) is None and doctor.write(s) is None


def test_rules_for_dreams():
    status, variation = np.array([CALM] * 400, object), np.full(400, 5.0)
    variation[10:40] = variation[100:130] = variation[145:160] = variation[300:304] = 25
    # Falling asleep does not count, less than 10 min apart belongs together, 2 min are too short
    [(start, end)] = likely_dreams(variation, status)
    assert start == pytest.approx(100, abs=3) and end == pytest.approx(160, abs=3)
    assert likely_dreams(variation, np.array([EMPTY] * 400, object)) == []


def test_twitches_only_in_series():
    area = np.zeros(2000)
    area[[100, 130, 160, 190, 220]] = 5                                     # five, every 30 seconds
    area[[800, 830]] = 5                                                    # only two
    area[1200:1240] = 60                                                    # a turn
    assert twitches_in_series(area) == [99, 129, 159, 189, 219]


def test_dreams_do_not_span_an_empty_bed():
    status = np.full(150, CALM, object)
    status[95:105] = EMPTY
    variation = np.zeros(150)
    variation[70:130] = 20
    assert likely_dreams(variation, status) == [(70, 95), (105, 130)]


def test_only_count_movements_in_bed():
    area = np.zeros(180)
    area[[5, 65]] = 25
    area[[7, 17, 27, 37, 77, 87, 97, 107]] = 5
    in_bed = np.array([False, False, True, True, True, True])
    assert movement_events(area, in_bed, in_bed) == (1, [76, 86, 96, 106])


@pytest.mark.parametrize("awake", [(0, 60), (70, 110)])                     # before falling asleep, or in the middle of the night
def test_twitches_count_only_during_sleep(awake):
    start, end = (60 * minute for minute in awake)
    area, in_bed = np.zeros(3 * 3600), np.ones(360, bool)
    for t in range(10, len(area) - 10, 25):                                 # legs that move for 5 seconds again and again, all night
        area[t:t + 5] = 6
    for t in range(start, end, 60):                                         # awake: 15 seconds of every minute
        area[t + 40:t + 55] = 40
    asleep = likely_asleep(area, in_bed)
    time = np.arange(360) * 30
    assert not asleep[(time >= start + 180) & (time < end - 180)].any()
    assert asleep[(time < start - 180) | (time >= end + 180)].all()
    movements, twitches = movement_events(area, in_bed, asleep)
    assert movements == (end - start) / 60
    assert not any(start + 180 <= t < end - 180 for t in twitches)
    assert len(twitches) == pytest.approx((len(area) - (end - start)) / 25, abs=16)


def test_sleep_in_short_recordings_and_empty_beds():
    assert likely_asleep(np.zeros(95), np.ones(3, bool)).all()
    assert not likely_asleep(np.zeros(95), np.zeros(3, bool)).any()


def test_no_dreams_right_after_falling_asleep():
    variation = np.full(400, 5.0)
    variation[130:155] = variation[230:260] = 25
    asleep = np.arange(400) >= 120                                          # an hour awake in bed before
    [(start, end)] = likely_dreams(variation, np.full(400, CALM, object), asleep)
    assert start == pytest.approx(230, abs=3) and end == pytest.approx(260, abs=3)


def test_truncated_result_does_not_hide_other_nights(s):
    from nightfathom.analysis import analyzed_nights

    for name in ("first", "second"):
        folder = s.folder / name
        folder.mkdir(parents=True)
        (folder / "info.json").write_text("{}")
        (folder / "result.json").write_text("{" if name == "first" else '{"in_bed_min": 90}')
    assert analyzed_nights(s) == [(folder, {"in_bed_min": 90})]


def test_doctor_uses_hourly_rate(result):
    sheet = doctor.page([dict(result, twitches_in_series=40, in_bed_min=600, likely_asleep_min=480)])
    assert "Short twitches in series per hour of likely sleep" in sheet and ">5.0<" in sheet
    assert ">–<" in doctor.page([dict(result, twitches_in_series=0, likely_asleep_min=0)])


def test_doctor_splits_long_tables(result):
    page = doctor.page([result] * 7)
    assert page.count('class="measurements"') == 3
    assert page.count("<figure>") == 7


def test_failed_result_update_keeps_previous_report(tmp_path, monkeypatch):
    from pathlib import Path
    from nightfathom.analysis import _write_result

    result = tmp_path / "result.json"
    result.write_text('{"previous": true}')

    def locked(*args):
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "replace", locked)
    with pytest.raises(PermissionError):
        _write_result(tmp_path, {"new": True})
    assert json.loads(result.read_text()) == {"previous": True}
    assert not list(tmp_path.glob(".result-*.tmp"))
