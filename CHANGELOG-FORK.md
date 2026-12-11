# Fork changelog

Changes made in this fork (BerubePascal/KlipperSnapmakerJ1) on top of the
original repo (Nimrasol/KlipperSnapmakerJ1). The original's own history is in
`CHANGELOG.md`, which this fork leaves untouched. Newest entries first.

## 2026-12-10 — branch `bed-mesh-height-page`

- **The bed height adjustment has its own page.** On the printer it was
  shown on the measuring page at the reference step, and it pushed the
  keypad off the screen.
  - A **Bed Height** button in the bottom bar, between Abort and
    Previous, opens it. It's active only at the start reference.
  - The page has the step choice, large **Bed Up** / **Bed Down**
    buttons, and the current height.
  - **Done** (or Back) returns to the reference reading. Abort still
    works from the page.
  - The reference text shows the current bed height.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `CHANGELOG-FORK.md`.

## 2026-12-10 — branch `bed-mesh-ref-jog` (second commit)

- **Larger keypad** on the bed mesh measuring page and on the Settings
  number page.
  - Keys of 88 × 68 dp with a 28 dp label. Before, they were 56 × 44 dp
    with the normal text size.
  - The 5-row Settings keypad uses 58 dp high keys, so it still fits
    above the button bar.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `CHANGELOG-FORK.md`.

## 2026-12-10 — branch `bed-mesh-ref-jog`

- **Bed height adjustable at the start reference point** of the dial
  bed mesh.
  - At the first step, where the dial is zeroed, **Bed Up** and **Bed
    Down** move the bed by the chosen step (0.01, 0.05, 0.1, 0.5 or
    1 mm), for example to give the dial more preload.
  - The current height is shown next to the buttons.
  - Every point and the reference checks of that measurement then use
    this height. The Measuring Z setting doesn't change, so the next
    measurement starts from the setting again.
  - The bed never goes above Z 0 (the nozzle plane), and stays at least
    0.5 mm below the Z between points.
  - The height used is written in the saved mesh file as a comment.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `tests/test_bed_mesh.py`,
  `CHANGELOG-FORK.md`.

## 2026-12-10 — branch `bed-mesh-big-reading`

- **Large reading on the measuring page.** The reading being typed now
  fills the free space left of the keypad in large digits, with its
  conversion (inch and mm) below it. Before, it was one small line.
- **Readings in thou are typed without the decimal point.** The first
  digit is the tenth of a thou, and each new digit pushes the others
  left: 2, 0, 5 gives 20.5 thou. The point key is replaced by **±**,
  which flips the sign at any time. Readings in mm and the Settings
  numbers are typed as before.
- **Keypad keys light up orange** while pressed and for a moment after a
  tap, so every tap is seen.
- **Points can be fixed from the result table** instead of measuring the
  whole bed again.
  - After the last reading, the bed stays hot and the printer homed while
    the table is shown.
  - Tap a value to **Edit Value** (retype it, nothing moves) or **Measure
    Again** (the dial goes back to that point). Changed values are shown
    in orange.
  - **Check Reference** reads the reference point again and updates the
    drift line.
  - Save, Discard or Back ends the session: the bed lowers, the carriages
    park and the heater goes off. Discard and Back now ask first, because
    the measurement is lost.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `tests/test_bed_mesh.py`,
  `CHANGELOG-FORK.md`.

## 2026-12-10 — branch `update-upstream-v1.9.0`

- **Updated to the original's release v1.9.0** (2026-12-09). It brings
  v1.7.1 to v1.9.0. Main points:
  - Extruder Calibration in the calibration menu.
  - **Heated Bed Leveling with the build plate on** (Assist Mode off,
    switch "With Build Plate"), so the glass no longer has to come off
    to level.
  - PID tuning of several heaters at once, and temperatures by hand for
    the test prints.
  - **Wi-Fi power saving switched off on older installs too**, after the
    next restart of the printer. It made the web interface lose its
    connection.
  - **Prints centered on the bed:** the bed center offset of the XY
    calibration now shifts the whole X/Y frame (usually 1–2 mm).
  - Files of a USB stick show in Print. Updates and calibrations are
    written to the eMMC at once. The J1 files survive a hard recovery.
- **Dropped the fork's own scrolling of the calibration list**: the
  original now scrolls it too (the list is dragged). One fewer local
  change in `calibration.py`.
- Checked against the bed mesh screen and the `printer.cfg` macros
  (`printer-cfg-overrides.cfg`):
  - `_SNAPMAKER_PRINT_DONE`, `CANCEL_PRINT`, `SNAPMAKER_NOZZLE_PARK`,
    `_SNAPMAKER_FILAMENT_MOVE` and `SNAPMAKER_CAL_BEGIN` are unchanged.
  - `carriage_endstops` still exists and follows the frame shift.
  - The new build plate leveling starts with `SNAPMAKER_CAL_BEGIN`, so
    the override still clears the bed mesh first.
  - The frame shift moves the saved mesh by the same 1–2 mm, which is
    negligible for a mesh.
- On Windows, 11 of upstream's tests fail the same way on the untouched
  v1.9.0 (Linux-only `os.sync` and paths). They're meant for Linux.
- Files: merge of the original (many files),
  `klipperscreen/snapmaker_j1/calibration.py` (conflict: the original's
  scrolling kept), `CHANGELOG-FORK.md`.

## 2026-11-23 — branch `bed-mesh-keep-awake`

- **The screen and the case light stay on while measuring the bed mesh.**
  The screen went dark during a measurement (and the case light with it,
  as it follows the screen), even while readings were being typed:
  KlipperScreen only counts taps on its own button type as activity, and
  the bed mesh screen uses plain GTK buttons. Now every tap on the bed mesh
  screen counts. During a measurement, homing, heating and moving count too
  (every 30 s). Normal blanking resumes when it ends or is aborted.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `CHANGELOG-FORK.md`.

## 2026-11-23 — branch `fix-menu-scroll`

- **The calibration menu list scrolls.** The added "Bed Mesh (Dial
  Indicator)" entry made the list taller than the screen: the last entry
  ran past the bottom edge, and the list couldn't scroll. It now sits in
  KlipperScreen's touch scroll area (drag with a finger).
- **The bed mesh Settings page and result table use the same touch scroll
  areas** (plain GTK scroll areas don't follow a finger drag). The result
  table also scrolls sideways for wide grids.
- Files: `klipperscreen/snapmaker_j1/calibration.py` (marked
  `! LOCAL CHANGE`), `klipperscreen/snapmaker_j1/bed_mesh.py`,
  `CHANGELOG-FORK.md`.

## 2026-11-23 — branch `bed-mesh-entry`

- **Faster typing on the bed mesh keypad.**
  - When a number opens in Settings, its current value is highlighted
    (selected): the first key replaces it, and backspace clears it.
  - During the measurement, each point starts at 0, highlighted the same
    way, so Next is active at once for a reading of 0. Going back to a point
    shows the reading typed there before, also highlighted.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `CHANGELOG-FORK.md`.

## 2026-11-23 — branch `dial-bed-mesh` (second commit)

- **The bed mesh screen is split into a main page and a Settings page.**
  - The main page is for the process only: a summary of the settings, the
    saved mesh, and the buttons Settings, Restore Previous and Start.
  - Every value is on the Settings page and is kept between sessions:
    toolhead, grid (preset or custom X/Y points), edge margin, dial offset
    X/Y, dial unit and direction, bed temperature, Z between points,
    measuring Z, XY and Z speeds. Numbers are typed on a keypad and checked
    against their range.
- **Dial offset from the nozzle:** the toolhead moves so that the dial tip,
  not the nozzle, is over each point and over the reference. Start refuses
  a grid the carriage can't reach with that offset (parking limits of both
  carriages).
- **Readings in thousandths of an inch** (typed as 20 for 0.020"), or in mm.
  They're converted to mm for the mesh and shown in the dial unit.
- **Abort at any time**, also while homing, heating or moving: the bed
  lowers, the carriages park, the heater goes off, and the mesh that was
  active before is loaded again. Nothing is saved. **Restore Previous**
  swaps the saved mesh with the one saved before it (the `.bak` file) and
  restarts Klipper. Pressing it again swaps them back.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py`, `tests/test_bed_mesh.py`,
  `CHANGELOG-FORK.md`.

## 2026-11-23 — branch `dial-bed-mesh`

- **New touch-screen screen: Calibration → Bed Mesh (Dial Indicator).** The
  J1 has no bed mesh probing, so the bed is measured by hand with a dial
  indicator mounted in place of a hotend.
  - Choose the toolhead, a grid (3×3, 5×5, 7×5, 9×7 or custom), the edge
    margin, the bed temperature (60 °C by default) and the sign of the dial.
  - The printer heats the bed and waits, homes, then goes to the reference
    point X162 Y187 at Z=0, where the J1 bed leveling sets Z=0. Zero the
    dial there.
  - At each grid point the bed drops to Z=10, the toolhead moves, and the bed
    comes back to Z=0. Type the reading, then Next.
  - At the end it checks the reference again for drift and shows the
    deviation table.
  - Save writes the Klipper profile `[bed_mesh dial]` to
    `~/printer_data/config/snapmaker_j1_bed_mesh.cfg` (made 0 at the
    reference point; raw readings kept as comments) and restarts Klipper.
- It doesn't run during a print, or in duplication or mirror mode.
- The printer side (in `printer.cfg`, not in this repo): `[bed_mesh]`, the
  include of the profile file, the `LOAD_DIAL_MESH` macro for the start
  G-code, a block on `BED_MESH_CALIBRATE` (the nozzle contact is a Klipper
  probe), and `BED_MESH_CLEAR` at print end, at cancel and before
  calibrations.
- Files: `klipperscreen/snapmaker_j1/bed_mesh.py` (new),
  `klipperscreen/snapmaker_j1/__init__.py`, `flows.py`, `calibration.py`
  (small hooks marked `! LOCAL CHANGE`), `tests/test_bed_mesh.py` (new),
  `CHANGELOG-FORK.md`.

## 2026-11-23 — branch `update-upstream-27b8e9d`

- **Updated to the original's latest code** (commit `27b8e9d`, 2026-11-23),
  not a release. The author made a "Release v1.7.0" commit, reverted it the
  same day, and kept working on top. There's no v1.7.0 tag yet. This
  brings the v1.7.0 content (case light settings during a print, Wi-Fi
  power saving off, calibration contact checks, PETG/ABS test prints) plus
  unreleased work: a new touch-screen home page that replaces the main menu
  and the service page, a left toolhead active at print start, and filament
  loading 5 °C below the target.
- **Removed the fork's own light change** in `light.py`: the original now
  has **More → Light → "Dim after during a print"** (set it to never), which
  does the same thing.
- Still different from the original: the Moonraker update entry (fork
  origin, `dev` channel) and this file.
- Checked against the printer.cfg macros (`printer-cfg-overrides.cfg`):
  `_SNAPMAKER_PRINT_DONE`, `CANCEL_PRINT`, `SNAPMAKER_NOZZLE_PARK`,
  `_SNAPMAKER_FILAMENT_MOVE`, `M2000`, `M106` and `T0`/`T1` are unchanged.
- Files: merge of the original (many files), `klipperscreen/snapmaker_j1/light.py`
  (back to the original), `CHANGELOG-FORK.md`.

## 2026-11-21 — branch `no-dim-while-printing`

- **Based on the v1.6.0 release** (the version the printer runs), not on the
  original's newer, unreleased commits. Those come with the next release,
  when the fork is synced.
- **Case light no longer dims during a print.** The touch screen's "Dim after"
  timer used to dim the light even while printing. It now skips dimming while
  a print is running or paused and checks again after the same delay, so
  dimming works normally once the print is over. The light can still be
  turned off by hand during a print (e.g. night prints).
- **Updates come from this fork.** The Moonraker update entry now points to
  the fork and uses the `dev` channel, because syncing the fork on GitHub
  doesn't copy the original's release tags. The version pins are unchanged.
- Files: `klipperscreen/snapmaker_j1/light.py`,
  `moonraker/KlipperSnapmakerJ1.conf`, `CHANGELOG-FORK.md` (new).
