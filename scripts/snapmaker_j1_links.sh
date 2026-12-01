#!/bin/bash
# Recreate the J1 files inside an upstream checkout after Moonraker replaces it.
set -eu
# Runs right after every update (service restart): write the new files to
# the eMMC now, a switch-off within the ext4 commit time would empty them
trap sync EXIT
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Keep a linked path out of the git status of Klipper or KlipperScreen,
# so that their update manager entries do not report local changes
exclude() {
    local repo="$1" path="$2"
    local file="$repo/.git/info/exclude"
    if [ -d "$repo/.git" ] && ! grep -qxF "$path" "$file" 2>/dev/null; then
        mkdir -p "$repo/.git/info"
        echo "$path" >> "$file"
    fi
}

case "$1" in
klipper)
    KLIPPER_DIR="${KLIPPER_DIR:-$HOME/klipper}"
    # Always: an update may bring a new module (only links, fast)
    marker="$KLIPPER_DIR/.git/info/snapmaker-j1-installed"
    for module in "$REPO_DIR"/klippy/extras/*.py; do
        name="$(basename "$module")"
        ln -sfn "$module" "$KLIPPER_DIR/klippy/extras/$name"
        exclude "$KLIPPER_DIR" "klippy/extras/$name"
    done
    ;;
KlipperScreen)
    KS_DIR="${KS_DIR:-$HOME/KlipperScreen}"
    marker="$KS_DIR/.git/info/snapmaker-j1-installed"
    if [ "${2:-}" = --if-missing ] && [ -f "$marker" ]; then exit 0; fi
    test -d "$KS_DIR/styles/material-dark/images"
    # KlipperScreen add-on (calibration menu)
    mkdir -p "$KS_DIR/addons"
    ln -sfn "$REPO_DIR/klipperscreen/snapmaker_j1" "$KS_DIR/addons/snapmaker_j1"
    exclude "$KS_DIR" "addons/snapmaker_j1"

    # Theme after the stock display; the icons are the KlipperScreen
    # material-dark set recolored to the J1 palette
    THEME_SRC="$REPO_DIR/klipperscreen/snapmaker_j1/theme"
    THEME_DIR="$KS_DIR/styles/snapmaker-j1"
    mkdir -p "$THEME_DIR"
    ln -sfn "$THEME_SRC/style.css" "$THEME_DIR/style.css"
    ln -sfn "$THEME_SRC/style.conf" "$THEME_DIR/style.conf"
    python3 "$THEME_SRC/make_icons.py" "$KS_DIR/styles/material-dark/images" \
        "$THEME_DIR/images"
    exclude "$KS_DIR" "styles/snapmaker-j1"
    ;;
*) exit 2 ;;
esac
if [ -d "$(dirname "$marker")" ]; then touch "$marker"; fi
