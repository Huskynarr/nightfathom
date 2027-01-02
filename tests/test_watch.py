import zipfile
import zlib
from datetime import datetime, timezone

import pytest

from nightfathom.watch import read_export

NAME = "com.samsung.health.sleep_stage.20260115120000.csv"
# This is what the export looks like: kind of data above the column names, UTC, one comma too many at the end of a line
NEW = ("com.samsung.health.sleep_stage,6450004,3\r\n"
       "start_time,sleep_id,end_time,stage,time_offset,datauuid\r\n"
       "2026-01-15 03:31:00.000,a,2026-01-15 03:45:00.000,40004,UTC+0100,x1,\r\n"
       "2026-01-15 03:05:00.000,a,2026-01-15 03:31:00.000,40002,UTC+0100,x2,\r\n"
       "2026-01-15 03:45:00.000,a,2026-01-15 03:50:00.000,49999,UTC+0100,x3,\r\n")
OLD = ("com.samsung.health.sleep_stage.stage,com.samsung.health.sleep_stage.start_time,com.samsung.health.sleep_stage.end_time\n"
       "40003,1768446000000,1768446600000\n40001,,\n")


def utc(text):
    return datetime.strptime(text, "%H:%M").replace(year=2026, month=1, day=15, tzinfo=timezone.utc).timestamp()


def test_folder_and_zip(tmp_path):
    folder = tmp_path / "samsunghealth_test_20260115120000"
    folder.mkdir()
    (folder / NAME).write_bytes(b"\xef\xbb\xbf" + NEW.encode())
    (folder / "com.samsung.shealth.sleep.20260115120000.csv").write_text("something else")
    expected = [{"stage": "light", "start": utc("03:05"), "end": utc("03:31")}, {"stage": "rem", "start": utc("03:31"), "end": utc("03:45")}]
    assert read_export(tmp_path) == expected == read_export(folder / NAME)
    with zipfile.ZipFile(tmp_path / "samsunghealth_test.zip", "w") as z:
        z.writestr(f"samsunghealth_test/{NAME}", NEW)
    assert read_export(tmp_path) == expected == read_export(tmp_path / "samsunghealth_test.zip")       # twice counts once
    assert read_export(tmp_path, start=utc("03:40")) == expected[1:] and read_export(tmp_path, end=utc("03:00")) == []


def test_older_format(tmp_path):
    (tmp_path / NAME).write_text(OLD)
    assert read_export(tmp_path) == [{"stage": "deep", "start": 1768446000, "end": 1768446600}]


def test_no_export(tmp_path):
    (tmp_path / NAME).write_text("empty")
    (tmp_path / "broken.zip").write_text("not a zip file, and none of our business")
    assert read_export(tmp_path) == []


def test_ignore_incomplete_tables_and_invalid_intervals(tmp_path):
    (tmp_path / NAME).write_text("start_time,end_time\n1,2\n")
    (tmp_path / (NAME + ".csv")).write_text(
        "start_time,end_time,stage\nbad,1000,40004\n5000,1000,40004\n1000,3000,40002\n")
    assert read_export(tmp_path) == [{"stage": "light", "start": 1, "end": 3}]


def test_corrupt_zip_does_not_hide_valid_export(tmp_path, capsys):
    (tmp_path / "samsunghealth_broken.zip").write_bytes(b"bad")
    (tmp_path / NAME).write_text(NEW)
    assert len(read_export(tmp_path)) == 2
    assert "samsunghealth_broken.zip" in capsys.readouterr().out


def test_corrupt_payload_and_bad_encoding(tmp_path, monkeypatch):
    (tmp_path / NAME).write_text(NEW)
    (tmp_path / (NAME + ".csv")).write_bytes(b"\xff")
    archive = tmp_path / "samsunghealth_payload.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(NAME, NEW)

    def damaged(*args):
        raise zlib.error("damaged stream")

    monkeypatch.setattr(zipfile.ZipFile, "read", damaged)
    assert len(read_export(tmp_path)) == 2
    from nightfathom import cli
    monkeypatch.setenv("NIGHTFATHOM_INI", str(tmp_path / "own.ini"))
    with pytest.raises(SystemExit, match="I cannot read the watch export"):
        cli.main(["watch", str(archive)])
