#!/bin/bash
# Uses the window on a real desktop that only lacks the screen: bash tests/desktop/linux.sh gnome|kde|x11
# Needs the packages that .github/workflows/tests.yml installs. Pictures of the desktop go to the folder screenshots.
set -euo pipefail
desktop=$1
ID=io.github.huskynarr.nightfathom

if [ -z "${NEW_SESSION:-}" ]; then             # a session and a home folder of its own
    HOME=$(mktemp -d) XDG_RUNTIME_DIR=$(mktemp -d)
    export NEW_SESSION=1 HOME XDG_RUNTIME_DIR XDG_CONFIG_HOME="$HOME/.config" XDG_DATA_HOME="$HOME/.local/share" XDG_CACHE_HOME="$HOME/.cache"
    export LC_ALL=C.UTF-8 NIGHTFATHOM_INI="$HOME/nightfathom.ini" PYTHON="${PYTHON:-python}"
    mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" screenshots
    unset DISPLAY WAYLAND_DISPLAY
    case $desktop in
        gnome) export XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=wayland WAYLAND_DISPLAY=nightfathom-test ;;
        kde) export XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=5 XDG_SESSION_TYPE=wayland WAYLAND_DISPLAY=nightfathom-test ;;
        x11) exec xvfb-run -a -s "-screen 0 1280x800x24" env XDG_SESSION_TYPE=x11 dbus-run-session -- bash "$0" x11 ;;
    esac
    exec dbus-run-session -- bash "$0" "$desktop"
fi

trap 'code=$?; [ $code = 0 ] || { echo "FAILED, the last words of the desktop:"; tail -n 30 "$HOME/desktop.log"; }; kill $(jobs -p) 2> /dev/null || true' EXIT
wait_for() {                                   # wait_for "what" command...
    local what=$1
    shift
    for _ in $(seq 120); do "$@" > /dev/null 2>&1 && return; sleep 0.5; done
    echo "MISSING after a minute: $what"
    exit 1
}
call() { gdbus call --session --dest "$1" --object-path "$2" --method "$3" "${@:4}"; }

# ------------------------------------------------------------------ one desktop: start, show_window, photo, dark
case $desktop in
gnome)
    shell() { call org.gnome.Shell /org/gnome/Shell org.gnome.Shell.Eval "$1"; }
    started() { shell 'Main.layoutManager._startingUp' | grep -q false; }
    env -u WAYLAND_DISPLAY gnome-shell --headless --unsafe-mode --virtual-monitor 1440x900 "--wayland-display=$WAYLAND_DISPLAY" &> "$HOME/desktop.log" &
    wait_for "GNOME Shell" started
    shell 'Main.overview.hide()' > /dev/null
    platform=wayland
    show_window() { shell 'global.get_window_actors().map(a => [a.meta_window.get_title(), a.meta_window.get_wm_class()])' | grep -F "[\"Nightfathom\",\"$ID\"]"; }
    photo() { call org.gnome.Shell.Screenshot /org/gnome/Shell/Screenshot org.gnome.Shell.Screenshot.Screenshot false false "$PWD/$1"; }
    dark() { gsettings set org.gnome.desktop.interface color-scheme prefer-dark; }
    ;;
kde)
    cp /usr/share/color-schemes/BreezeLight.colors "$XDG_CONFIG_HOME/kdeglobals"
    export KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1
    env -u WAYLAND_DISPLAY kwin_wayland --virtual --width 1280 --height 800 --no-lockscreen --socket "$WAYLAND_DISPLAY" &> "$HOME/desktop.log" &
    wait_for KWin call org.kde.KWin /KWin org.kde.KWin.supportInformation
    platform=wayland
    show_window() { call org.kde.KWin /WindowsRunner org.kde.krunner1.Match Nightfathom | grep -F "'Nightfathom'"; }
    photo() { spectacle --background --nonotify --fullscreen --output "$PWD/$1" &> /dev/null; }
    dark() { cp /usr/share/color-schemes/BreezeDark.colors "$XDG_CONFIG_HOME/kdeglobals"; }
    ;;
x11)
    openbox &> "$HOME/desktop.log" &
    wait_for openbox sh -c 'xprop -root _NET_SUPPORTING_WM_CHECK | grep "window id"'
    platform=xcb
    show_window() { xprop -id "$(xdotool search --onlyvisible --name '^Nightfathom$' | head -n 1)" WM_CLASS | grep '"Nightfathom"'; }
    photo() { import -window root "$1"; }
    dark() { "$PYTHON" -m nightfathom setup --theme dark; }
    ;;
esac

echo "--- the tests of the window"
NIGHTFATHOM_UI=$platform "$PYTHON" -m pytest -p no:cacheprovider tests/test_ui.py

echo "--- started from the menu"
"$PYTHON" -m nightfathom --no-open demo --nights 1 --folder "$HOME/nights" > /dev/null
"$PYTHON" -m nightfathom setup --folder "$HOME/nights" --language en
"$PYTHON" -m nightfathom menu
desktop-file-validate "$XDG_DATA_HOME/applications/$ID.desktop"
for scheme in light dark; do
    [ $scheme = light ] || dark
    gio launch "$XDG_DATA_HOME/applications/$ID.desktop"
    wait_for "the window" show_window
    show_window
    sleep 3                                    # until everything is drawn
    photo "screenshots/$desktop-$scheme.png"
    "$PYTHON" tests/desktop/brightness.py "screenshots/$desktop-$scheme.png" $scheme
    pkill -f "nightfathom.ui"
    sleep 1
    if show_window; then echo "The window is still there."; exit 1; fi
done
"$PYTHON" -m nightfathom menu --off
echo "ALL GOOD"
