#!/bin/bash
set -eu
cd "$(dirname "$0")"
bundle="$PWD"
if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 || "$(sw_vers -productVersion | cut -d. -f1)" -lt 15 ]]; then
    echo "ASTROBOT requires an Apple silicon Mac running macOS 15 or later. Open Terminal in native Apple silicon mode."
    exit 1
fi

support="$HOME/Library/Application Support/ASTROBOT"
release_id="$(/usr/bin/shasum -a 256 "$bundle/runtime/requirements.txt" | cut -c1-16)"
runtime="$support/runtime-3.12.12-$release_id"
python="$runtime/python/bin/python3.12"
mkdir -p "$runtime" "$support/trials"
if [[ ! -f "$runtime/ready" ]]; then
    if ! mkdir "$runtime/installing" 2>/dev/null; then
        echo "Another setup is in progress. If it was interrupted, close ASTROBOT and remove this empty folder: $runtime/installing"
        exit 1
    fi
    trap 'rmdir "$runtime/installing"' EXIT
    echo "Preparing the included Mac runtime. First launch takes a few minutes."
    /usr/bin/tar -xzf "$bundle/runtime/python-arm64.tar.gz" -C "$runtime"
    "$python" -I -m pip --isolated --disable-pip-version-check install --no-index --no-deps --no-cache-dir --only-binary=:all: \
        --find-links "$bundle/runtime/wheels" --requirement "$bundle/runtime/requirements.txt"
    "$python" -I -m pip --isolated --disable-pip-version-check check
    "$python" -I -c 'import cv2, pygame, reachy_mini; from gi.repository import Gst; Gst.init(None)'
    touch "$runtime/ready"
    rmdir "$runtime/installing"
    trap - EXIT
fi

if [[ "${1:-}" == --check ]]; then
    "$python" "$bundle/game/astrobot_play.py" --help >/dev/null
    echo "ASTROBOT loads on this Mac. No robot connection was opened."
    exit 0
fi
echo "Start the physical robot in Reachy Mini Control with media enabled."
echo "Press Return for Reachy Mini Lite (USB), or enter your Wireless robot's IP address or hostname."
IFS= read -r robot_host
connection=(--local)
if [[ -n "$robot_host" ]]; then connection=(--host "$robot_host"); fi
echo "The controller will open after Reachy connects. Press Control-C here to stop the game."
exec "$python" "$bundle/game/astrobot_play.py" --robot "${connection[@]}" --seed 5 --condition guided \
    --log-dir "$support/trials" --open-controller
