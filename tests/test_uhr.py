import zipfile
from datetime import datetime, timezone

from tiefschlaf.uhr import lies_export

NAME = "com.samsung.health.sleep_stage.20260115120000.csv"
# So sieht der Export aus: Datenart vor den Spaltennamen, UTC, ein Komma zu viel am Zeilenende
NEU = ("com.samsung.health.sleep_stage,6450004,3\r\n"
       "start_time,sleep_id,end_time,stage,time_offset,datauuid\r\n"
       "2026-01-15 03:31:00.000,a,2026-01-15 03:45:00.000,40004,UTC+0100,x1,\r\n"
       "2026-01-15 03:05:00.000,a,2026-01-15 03:31:00.000,40002,UTC+0100,x2,\r\n"
       "2026-01-15 03:45:00.000,a,2026-01-15 03:50:00.000,49999,UTC+0100,x3,\r\n")
ALT = ("com.samsung.health.sleep_stage.stage,com.samsung.health.sleep_stage.start_time,com.samsung.health.sleep_stage.end_time\n"
       "40003,1768446000000,1768446600000\n40001,,\n")


def utc(text):
    return datetime.strptime(text, "%H:%M").replace(year=2026, month=1, day=15, tzinfo=timezone.utc).timestamp()


def test_ordner_und_zip(tmp_path):
    ordner = tmp_path / "samsunghealth_test_20260115120000"
    ordner.mkdir()
    (ordner / NAME).write_bytes(b"\xef\xbb\xbf" + NEU.encode())
    (ordner / "com.samsung.shealth.sleep.20260115120000.csv").write_text("anderes")
    erwartet = [{"art": "leicht", "von": utc("03:05"), "bis": utc("03:31")}, {"art": "rem", "von": utc("03:31"), "bis": utc("03:45")}]
    assert lies_export(tmp_path) == erwartet == lies_export(ordner / NAME)
    with zipfile.ZipFile(tmp_path / "export.zip", "w") as z:
        z.writestr(f"samsunghealth_test/{NAME}", NEU)
    assert lies_export(tmp_path) == erwartet == lies_export(tmp_path / "export.zip")      # doppelt zählt einmal
    assert lies_export(tmp_path, von=utc("03:40")) == erwartet[1:] and lies_export(tmp_path, bis=utc("03:00")) == []


def test_aelteres_format(tmp_path):
    (tmp_path / NAME).write_text(ALT)
    assert lies_export(tmp_path) == [{"art": "tief", "von": 1768446000, "bis": 1768446600}]


def test_kein_export(tmp_path):
    (tmp_path / NAME).write_text("leer")
    assert lies_export(tmp_path) == []
