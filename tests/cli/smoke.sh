#!/bin/bash
# Uses the installed command in a terminal of Debian or Ubuntu, with a simulated camera: bash tests/cli/smoke.sh
set -euo pipefail
home=$(mktemp -d)
export NIGHTFATHOM_INI="$home/nightfathom.ini" NIGHTFATHOM_CAMERA=simulated LC_ALL=C.UTF-8
trap 'rm -rf "$home"' EXIT

# expect "text" command...: the command succeeds and prints the text
expect() {
    local text=$1 output
    shift
    echo "\$ $*"
    output=$("$@" 2>&1) || { local code=$?; echo "$output"; echo "FAILED with exit code $code"; exit 1; }
    echo "$output" | sed 's/^/    /'
    grep -qF -- "$text" <<< "$output" || { echo "MISSING: $text"; exit 1; }
}
exists() { for file in "$@"; do [ -s "$file" ] || { echo "MISSING FILE: $file"; exit 1; }; done; }

expect "Nightfathom " nightfathom --version
expect "start automatically every evening" nightfathom --help
expect "$home/nightfathom.ini" nightfathom setup --folder "$home/My nights" --area 0 2 40 34 --language en
expect "no night is running" nightfathom status
expect "sudo apt install" env -u NIGHTFATHOM_CAMERA bash -c 'nightfathom record || true'

expect "Recording finished" nightfathom night
night=$(echo "$home/My nights"/20*)
exists "$night/report.png" "$night/result.json" "$night/timeline.csv" "$night/presentation.pdf" "$night/presentation.pptx"
exists "$home/My nights/overview.html" "$home/My nights/nights.csv" "$home/My nights/nightfathom.log"
expect "% calm" nightfathom status
expect "in bed" nightfathom --no-open analyze
expect "overview.html" nightfathom --no-open overview
expect "doctor.html" nightfathom --no-open doctor
expect "presentation-5.png" nightfathom --no-open export --format png csv --to "$home/out"
exists "$home/out/nights.csv"
expect "45e" nightfathom udev
expect "pip install PySide6-Essentials" bash -c 'nightfathom menu 2>&1 || true'      # the window is an extra

echo "--- a night in the background, ended from here"
NIGHTFATHOM_CAMERA=live nightfathom record > "$home/record.txt" 2>&1 &
for _ in $(seq 60); do nightfathom status | grep -q "recording" && break; sleep 0.5; done
expect "recording" nightfathom status
expect "already running" nightfathom record
expect "ends now" nightfathom stop
wait $! || true                                # a few seconds are too short to analyze, and that counts as a failure
sed 's/^/    /' "$home/record.txt"
grep -q "Stopped by hand" "$home/record.txt"
expect "no night is running" nightfathom status

echo "--- automatic start"
if systemctl --user show-environment > /dev/null 2>&1; then
    expect "22:30" nightfathom schedule 22:30
    expect "nightfathom.timer" systemctl --user list-timers --all nightfathom.timer
    expect "22:30:00" systemctl --user show nightfathom.timer --property=NextElapseUSecRealtime
    expect "every day at 22:30" nightfathom status
    expect "turned off" nightfathom schedule --off
    expect "0 timers listed" systemctl --user list-timers --all nightfathom.timer
else
    expect "30 22 * * *" bash -c 'nightfathom schedule 22:30 2>&1 || true'
fi
expect "Automatic start:  off" nightfathom status
echo "ALL GOOD"
