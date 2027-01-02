import json
import sys
import time
from dataclasses import replace
from datetime import datetime, time as clock
from unittest.mock import Mock

import numpy as np
import pytest

from nightfathom import camera, cli, kinect_linux, night, schedule, settings, status, storage
from nightfathom.analysis import recording_quality


def test_status_is_optional_and_lock_is_exclusive():
    for value in ([], {"state": "unknown"}, {"state": "waiting", "valid_until": "inf"},
                  {"state": "waiting", "since": [], "valid_until": time.time() + 60}):
        status.FILE.write_text(json.dumps(value))
        assert status.read() is None
    with status.exclusive() as first, status.exclusive() as second:
        assert first and not second
    with status.exclusive() as third:
        assert third


def test_invalid_settings_preserved(tmp_path):
    file = tmp_path / "nightfathom.ini"
    file.write_text("missing section")
    with pytest.raises(SystemExit, match="nightfathom.ini:1"):
        settings.load(file)
    assert file.read_text() == "missing section"


def test_storage_limit(s, monkeypatch):
    writer = storage.Writer(s.folder, s.folder, 1000)
    monkeypatch.setattr(storage, "MAX_BUFFER_SECONDS", 10)
    monkeypatch.setattr(storage, "PART_SECONDS", 10)
    monkeypatch.setattr(np, "savez_compressed", Mock(side_effect=OSError("full")))
    with pytest.raises(storage.BufferFull):
        for i in range(10 * camera.FPS):
            writer.add(1000 + i / camera.FPS, np.zeros(camera.GRID, np.uint16))
    with pytest.raises(OSError):
        writer.finish(lambda _: None)


def test_short_recovery_reports_original(s):
    writer = storage.Writer(s.folder, s.fallback, 1000)
    original = writer.folder
    for i in range(90 * camera.FPS):
        writer.add(1000 + i / camera.FPS, np.zeros(camera.GRID, np.uint16))
    assert writer.save()
    writer.add(1090, np.zeros(camera.GRID, np.uint16))
    writer._rescue()
    assert writer.finish(lambda _: None) == original
    assert (writer.folder / "part_0001.npz").exists()
    assert list(cli.report_folders(s)) == [original]


def test_gaps_break_still_stretches():
    present = np.ones(150, bool)
    present[64:70] = False
    actual = recording_quality(present, 1, np.ones(5, bool), np.array([0, 0, 0, 0, 1]))
    assert actual == {"coverage_percent": 96, "missing_s": 6, "longest_gap_s": 6, "longest_still_s": 60,
                      "still_segments": [0, 2]}


def test_regularity_across_midnight_and_split_nights():
    def night_range(start, end):
        return None, dict(start=start, end=end, status="c", segment_s=30)

    first = night_range("2026-01-01T23:50", "2026-01-02T03:00")
    second = night_range("2026-01-02T04:00", "2026-01-02T07:00")
    assert cli.regularity([first, second]) is None
    summary = cli.regularity([first, second, night_range("2026-01-03T00:10", "2026-01-03T07:20")])
    assert "00:00" in summary and "07:10" in summary and "10 and 10" in summary


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="requires tzset")
@pytest.mark.parametrize("day", ["2026-03-28", "2026-10-24"])
def test_wake_time_across_clock_change(day, s, monkeypatch):
    try:
        with monkeypatch.context() as patch:
            patch.setenv("TZ", "Europe/Berlin")
            time.tzset()
            start = datetime.fromisoformat(day + "T22:00").timestamp()
            watcher = night.Watcher(replace(s, earliest_end=clock(1, 30)), start)
            assert datetime.fromtimestamp(watcher.earliest_end).time() == clock(1, 30)
    finally:
        time.tzset()


def test_invalid_depth_and_image_release():
    assert not camera.shrink(np.full((8, 8), 7000, np.uint16)).any()
    device = object.__new__(kinect_linux.Device)
    device._handle = None
    lib = device._k4a = Mock()
    lib.k4a_device_get_capture.return_value = 0
    lib.k4a_capture_get_depth_image.return_value = 11
    lib.k4a_image_get_width_pixels.side_effect = ValueError
    with pytest.raises(ValueError):
        device.get_capture(100)
    lib.k4a_image_release.assert_called_once_with(11)


@pytest.mark.skipif(sys.platform == "win32", reason="systemd only")
def test_restore_timer(monkeypatch):
    schedule.UNITS.mkdir()
    timer = schedule.UNITS / "nightfathom.timer"
    timer.write_bytes(b"previous")
    monkeypatch.setattr(schedule, "_systemctl", Mock(side_effect=SystemExit(1)))
    with pytest.raises(SystemExit):
        schedule.turn_on(clock(22))
    assert timer.read_bytes() == b"previous"
    assert not (schedule.UNITS / "nightfathom.service").exists()


def test_duplicate_export_names_do_not_overwrite(s, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "load", lambda: s)
    with pytest.raises(SystemExit, match="same folder name"):
        cli.main(["export", "a/night", "b/night", "--format", "pdf", "--to", str(tmp_path)])


def test_lost_preview_connection(s):
    from nightfathom.preview import preview

    device = Mock()
    device.depth_image.side_effect = camera.CameraError("disconnected")
    with pytest.raises(SystemExit, match="disconnected"):
        preview(s, camera=device)
    device.close.assert_called_once_with()


def test_full_lead_survives_temporary_write_error(s, monkeypatch):
    writer = storage.Writer(s.folder, s.folder, 1000)
    grid = np.zeros(camera.GRID, np.uint16)
    n = night.LEAD_S * camera.FPS
    with monkeypatch.context() as patch:
        locked = Mock(side_effect=PermissionError("locked"))
        patch.setattr(np, "savez_compressed", locked)
        for i in range(n):
            writer.add(1000 + i / camera.FPS, grid, lead=True)
        assert locked.call_count == 1
    for i in range(n, n + 10 * camera.FPS):
        writer.add(1000 + i / camera.FPS, grid)
    times, _ = storage.unpack(writer.folder / "part_0000.npz")
    assert len(times) == n + 10 * camera.FPS
