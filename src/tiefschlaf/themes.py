"""Colors of reports and pages: light and dark, both also with high contrast.

One table for everything: the pages turn it into CSS variables, the nightly report uses it in Matplotlib.
In the high-contrast themes every mark stands out from the background and from its neighbor by at least 3:1.
"""

from __future__ import annotations

import sys

THEMES = {
    "light": {
        "background": "#ffffff", "ink": "#191919", "gray": "#5f6368", "line": "#e3e5e8", "axis": "#c2c6cc", "tile": "#f5f6f8",
        "frame": "#f5f6f8", "calm": "#a9cdf7", "restless": "#e8642a", "dream": "#6a4ce2", "breath": "#1f6fca",
        "dots": "#b6d5f8", "empty": "#e7e7e7", "far": "#ffffff", "near": "#d6d6d6", "heat": ("#cce3fd", "#257de0", "#0e3d7e")},
    "dark": {
        "background": "#12161c", "ink": "#eef1f5", "gray": "#a3abb6", "line": "#2b323c", "axis": "#4a5462", "tile": "#1a2029",
        "frame": "#1a2029", "calm": "#35618f", "restless": "#f08a54", "dream": "#a594ff", "breath": "#7fb6f5",
        "dots": "#426d9c", "empty": "#262d37", "far": "#1d232c", "near": "#3a4350", "heat": ("#274a72", "#4d92dc", "#d5e8ff")},
    "contrast-light": {
        "background": "#ffffff", "ink": "#000000", "gray": "#000000", "line": "#767676", "axis": "#000000", "tile": "#ffffff",
        "frame": "#000000", "calm": "#3b82e6", "restless": "#4d0a00", "dream": "#7a00b8", "breath": "#003e9e",
        "dots": "#767676", "empty": "#ffffff", "far": "#ffffff", "near": "#c8c8c8", "heat": ("#8fbdf7", "#1a63d8", "#001f52")},
    "contrast-dark": {
        "background": "#000000", "ink": "#ffffff", "gray": "#ffffff", "line": "#8c8c8c", "axis": "#ffffff", "tile": "#000000",
        "frame": "#ffffff", "calm": "#1f68dc", "restless": "#ffe14d", "dream": "#ff8cff", "breath": "#8fd0ff",
        "dots": "#a0a0a0", "empty": "#000000", "far": "#000000", "near": "#4a4a4a", "heat": ("#0b4db8", "#4da3ff", "#ffffff")},
}
CSS_NAMES = ("background", "ink", "gray", "line", "tile", "frame", "calm", "restless", "dream", "breath")
_chosen = {"name": "auto"}


def use(name: str = "auto"):
    _chosen["name"] = name


def chosen() -> str:
    """What the settings say: "auto" or the name of a theme."""
    return _chosen["name"]


def system_theme() -> str:
    """The theme that matches the appearance of Windows at this moment."""
    if sys.platform != "win32":
        return "light"
    import ctypes
    import winreg

    class HighContrast(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("flags", ctypes.c_uint), ("scheme", ctypes.c_wchar_p)]

    user32, info = ctypes.windll.user32, HighContrast(size=ctypes.sizeof(HighContrast))
    if user32.SystemParametersInfoW(0x42, info.size, ctypes.byref(info), 0) and info.flags & 1:      # SPI_GETHIGHCONTRAST
        color = user32.GetSysColor(5)                    # window background, blue-green-red
        return "contrast-dark" if sum(color >> shift & 255 for shift in (0, 8, 16)) < 3 * 128 else "contrast-light"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"


def active() -> tuple[str, dict]:
    """(name, colors) for images, which cannot adapt by themselves later."""
    name = system_theme() if chosen() == "auto" else chosen()
    return name, THEMES[name]


def css(name: str) -> str:
    return "".join(f"--{key}:{THEMES[name][key]};" for key in CSS_NAMES)


def adaptive_css() -> str:
    """Variables for a page that follows the system, until data-theme names a theme."""
    free = ":root:not([data-theme])"
    return "\n".join([
        f":root{{{css('light')}color-scheme:light}}",
        f"@media (prefers-color-scheme:dark){{{free}{{{css('dark')}color-scheme:dark}}}}",
        f"@media (prefers-contrast:more),(forced-colors:active){{{free}{{{css('contrast-light')}}}}}",
        f"@media (prefers-contrast:more) and (prefers-color-scheme:dark),(forced-colors:active) and (prefers-color-scheme:dark)"
        f"{{{free}{{{css('contrast-dark')}}}}}",
        *(f':root[data-theme="{name}"]{{{css(name)}color-scheme:{name.split("-")[-1]}}}' for name in THEMES),
    ])
