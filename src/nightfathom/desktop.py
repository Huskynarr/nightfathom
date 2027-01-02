"""An entry for the window: in the start menu of Windows, among the apps of GNOME and KDE."""

from __future__ import annotations

import os
import re
import shutil
import sys
import uuid
from pathlib import Path

from nightfathom.i18n import _
from nightfathom.ui import ICON, ID, WINDOWS_ID

BASE = (Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") if sys.platform == "win32"
        else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"))


def entry() -> Path:
    """The file that makes the entry. It may be missing."""
    if sys.platform == "win32":
        return BASE / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Nightfathom.lnk"
    return BASE / "applications" / f"{ID}.desktop"


def add() -> Path:
    file = entry()
    file.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        python = Path(sys.executable)
        windowless = python.with_name("pythonw.exe")     # without a console window
        write_link(file, windowless if windowless.exists() else python, "-m nightfathom.ui", ICON.with_suffix(".ico"), _about())
        return file
    _icon().parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ICON, _icon())
    os.utime(_icon().parents[2])                         # newer than a list of icons that may exist, so that nobody trusts that list
    file.write_text(desktop_file(), encoding="utf-8")
    return file


def remove():
    entry().unlink(missing_ok=True)
    if sys.platform != "win32":
        _icon().unlink(missing_ok=True)


def _about() -> str:
    return _("Breathing and movement at night, without images")


# ------------------------------------------------------------------ GNOME and KDE
def _icon() -> Path:
    return BASE / "icons" / "hicolor" / "scalable" / "apps" / f"{ID}.svg"


def desktop_file(python=None) -> str:
    """https://specifications.freedesktop.org/desktop-entry-spec, which wants paths to be escaped twice."""
    python = str(python or sys.executable)
    escaped = lambda text: text.replace("\\", "\\\\")
    command = escaped(re.sub(r'(["`$\\])', r"\\\1", python)).replace("%", "%%")
    return f"""[Desktop Entry]
Type=Application
Name=Nightfathom
Comment={_about()}
Exec="{command}" -m nightfathom.ui
TryExec={escaped(python)}
Icon={ID}
Terminal=false
Categories=Utility;
Keywords={_("sleep;night;breathing;Kinect;")}
StartupWMClass=Nightfathom
"""


# ------------------------------------------------------------------ Windows
def write_link(file: Path, program: Path, arguments: str, icon: Path, description: str):
    """A shortcut. It gets the same ID as the window, so that the taskbar knows that the two belong together."""
    import ctypes
    from ctypes import POINTER, c_int, c_ushort, c_void_p, c_wchar_p, cast, pointer

    class GUID(ctypes.Structure):
        _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    class Key(ctypes.Structure):
        _fields_ = [("group", GUID), ("number", ctypes.c_ulong)]

    class Text(ctypes.Structure):                        # a PROPVARIANT of the kind 31, VT_LPWSTR
        _fields_ = [("kind", c_ushort), ("reserved", c_ushort * 3), ("text", c_wchar_p), ("unused", c_void_p)]

    guid = lambda text: GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

    def call(thing, position, *values):
        """Methods of COM objects have no names, only a position in a table. Raises OSError if something fails."""
        table = cast(cast(thing, POINTER(c_void_p))[0], POINTER(c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *map(type, values))(table[position])(thing, *values)

    def other_side(thing, name):                         # IUnknown::QueryInterface
        found = c_void_p()
        call(thing, 0, pointer(guid(name)), pointer(found))
        return found

    ole32 = ctypes.OleDLL("ole32")
    ole32.CoInitialize(None)
    try:
        link = c_void_p()
        ole32.CoCreateInstance(pointer(guid("00021401-0000-0000-C000-000000000046")), None, 1,
                               pointer(guid("000214F9-0000-0000-C000-000000000046")), pointer(link))           # ShellLink, IShellLinkW
        call(link, 20, c_wchar_p(str(program)))          # SetPath
        call(link, 11, c_wchar_p(arguments))
        call(link, 17, c_wchar_p(str(icon)), c_int(0))
        call(link, 7, c_wchar_p(description))
        call(link, 9, c_wchar_p(str(Path.home())))       # where it starts
        properties = other_side(link, "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")                                  # IPropertyStore
        key = Key(guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5)                                            # System.AppUserModel.ID
        call(properties, 6, pointer(key), pointer(Text(kind=31, text=WINDOWS_ID)))
        call(properties, 7)                              # Commit
        storage = other_side(link, "0000010B-0000-0000-C000-000000000046")                                     # IPersistFile
        call(storage, 6, c_wchar_p(str(file)), c_int(1))
        for thing in (storage, properties, link):
            call(thing, 2)                               # Release
    finally:
        ole32.CoUninitialize()
