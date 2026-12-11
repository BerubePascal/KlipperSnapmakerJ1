#!/bin/bash
# Simulate replacement of each upstream repository by Moonraker.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export KLIPPER_DIR="$work/klipper" KS_DIR="$work/KlipperScreen"
for pass in original recovered; do
    mkdir -p "$KLIPPER_DIR/klippy/extras" "$KS_DIR/styles/material-dark/images"
    echo '<svg fill="#ffffff"/>' > "$KS_DIR/styles/material-dark/images/home.svg"
    for service in klipper KlipperScreen; do
        git init -q "$work/$service"
        bash "$repo/scripts/snapmaker_j1_links.sh" "$service" --if-missing
    done
    test -f "$KLIPPER_DIR/klippy/extras/snapmaker_j1_probe.py"
    test -f "$KS_DIR/addons/snapmaker_j1/__init__.py"
    test -f "$KS_DIR/styles/snapmaker-j1/style.css"
    grep -q '#f7f8fa' "$KS_DIR/styles/snapmaker-j1/images/home.svg"
    git -C "$KS_DIR" check-ignore -q addons/snapmaker_j1
    git -C "$KLIPPER_DIR" check-ignore -q klippy/extras/snapmaker_j1_probe.py
    # An update that brings a module: linked at the next start
    rm "$KLIPPER_DIR/klippy/extras/snapmaker_j1_probe.py"
    bash "$repo/scripts/snapmaker_j1_links.sh" klipper --if-missing
    test -f "$KLIPPER_DIR/klippy/extras/snapmaker_j1_probe.py"
    mv "$KLIPPER_DIR" "$KLIPPER_DIR-$pass"
    mv "$KS_DIR" "$KS_DIR-$pass"
done
