# Snapmaker J1

This document describes the Klipper support for the Snapmaker J1 IDEX
printer: the hardware as recovered from the stock software, how every
printer specific function of the stock software maps to Klipper, and
how to build, install and calibrate the printer.

The port follows one rule: use stock Klipper wherever it provides the
needed behavior, and add code only where it does not.  The additions
are a GD32F305 chip option, support for the J1 factory bootloader, four
small host modules and a set of g-code macros.

## Sources

The analysis is based on these artifacts:

| Artifact | Identity | Use |
| --- | --- | --- |
| Main controller flash dump (first 512KiB of 1MiB, via SWD) | application at 0x08002800, byte identical to the stock V2.2.14 update image | firmware version and memory layout |
| Main controller bootloader dump (0x08000000-0x080027FF) | "V1.0.3-boot" | boot and update protocol (disassembled) |
| [SnapmakerController-IDEX](https://github.com/Snapmaker/SnapmakerController-IDEX) | V2.2.14 plus one fix, matches the installed firmware | behavioral reference for the main controller |
| [Snapmaker-J1-Screen-App](https://github.com/Snapmaker/Snapmaker-J1-Screen-App) | source of the display application (`apps/j1`, versionName 1.10.0, published September 2026) | behavioral reference for the touch screen workflows and the protocol to the main controller |
| Display eMMC dump (Quectel SC20-W, Android) | userdata: `com.snapmaker.j1` (Feb 2026), `mc.bin` V2.2.14 | display workflows, update packages, calibration prints |

The display application in `/system/app/j1` is an outdated 2022 base
version; the active application is the one installed in
`/data/app/com.snapmaker.j1-2/base.apk`.

## Hardware

### Main controller

* MCU: GigaDevice GD32F305VG (Cortex-M4, 1MiB flash, 96KiB RAM).  The
  stock firmware reports "GD32F105RCT6", which is only a leftover
  machine name.
* Clock: 25MHz crystal, 120MHz system clock (HSE/5 -> PLL2 x10 ->
  PREDIV1 /5 -> PLL x12), APB1 60MHz.
* Host link: USART2 remapped to PD5 (TX) / PD6 (RX), connected to the
  display module (`/dev/ttyMSM1` with the mainline kernel of
  KlipperSnapmakerJ1-os, `/dev/ttyHSL1` with the stock Android kernel).
  The stock firmware enables its display
  protocol on this port (`event_serial[EVENT_SOURCE_HMI]`, the second
  serial port), and the factory bootloader fetches stock updates through
  it.  USART1 (PB6/PB7) carries the Marlin console and the bootloader's
  text messages.  The stock firmware uses 115200 baud, Klipper 230400.

### Flash layout

| Address | Size | Content |
| --- | --- | --- |
| 0x08000000 | 10KiB | factory bootloader (last page also holds the serial number) |
| 0x08002800 | up to 0x080F9800 | application |
| 0x080F9800 | 2KiB | factory data (build plate thickness) |
| 0x080FA000 | 4KiB | crash dump |
| 0x080FB000 | 8KiB | power loss data |
| 0x080FD000 | 4KiB | update header (see below) |
| 0x080FE000 | 8KiB | Marlin settings |

Pages are 2KiB below 512KiB and 4KiB above (second flash bank).

### Factory bootloader

The bootloader validates a 101 byte header at 0x080FD000 (the start of
a stock `mc.bin`):

| Offset | Field |
| --- | --- |
| 0 | `"snapmaker update.bin"` |
| 22 | image type (must be 3) |
| 81 | status (0xAA01 waiting, 0xAA02 update requested, 0xAA03 updating, 0xAA04 update done, 0xAA05 application normal) |
| 83 | application length |
| 87 | application checksum |
| 91 | application start (2KiB aligned, at least 0x08002800) |
| 95 | port to fetch the image from (0 USART1, 1 USART2) |
| 96 | SACP id to fetch the image from (2 display) |
| 97 | header checksum over bytes 0-96 |

Checksums are the inverted 32 bit sum of the big-endian 16 bit words.
The bootloader (V1.0.3-boot) listens on USART1 and USART2 at 115200
baud and works with the status:

* 0xAA05 and a matching application checksum: it waits 6 seconds for a
  new header, then starts the application.
* 0xAA02: it erases the application pages given by the header, sets
  0xAA03 and requests the image from the port and id in the header.
* After the last byte (0xAA04) it checks the application checksum,
  reports the result and starts the new application; the application
  restores 0xAA05.  A failed check, an invalid header or an interrupted
  update (5 unanswered requests) leave it waiting for a new header.

Updates use the SACP protocol (frame `AA 55 len16 ver dst crc8 src attr
seq16 set id data sum16`, CRC-8 polynomial 0x07 over the first 6 bytes,
inverted 16 bit word sum over the rest): the bootloader or the stock
firmware accepts a new header (command set 0xAD, id 0x01, data: length
and the 256 header bytes) after checking its checksum, image type, start
address and length, stores it with 0xAA02 and starts the update; it
requests 2KiB chunks by byte offset (0xAD/0x02, answered with result,
offset, length and data) and reports the result (0xAD/0x03).  The
bootloader only erases and writes the pages of the application and the
header, never its own.

### Pins

| Function | Pin | Notes |
| --- | --- | --- |
| X (left carriage) step/dir/enable | PB10 / PE15 / !PB11 | endstop ^PD13 (min) |
| X2 (right carriage) step/dir/enable | PC5 / !PC4 / !PB0 | endstop ^PB2 (max) |
| Y step/dir/enable | PE5 / PE4 / !PE6 | endstop ^PB9 (min) |
| Z step/dir/enable | PE11 / !PE10 / !PE12 | endstop ^PE7 (max, bed down) |
| E0 step/dir/enable | PB13 / PB12 / !PB14 | |
| E1 step/dir/enable | PC2 / !PC1 / !PC3 | |
| TMC2209 UART | TX PD8, RX PD9 | address 3, selected by mux PB15/PD10/PD11 |
| Hotend heaters | PE14, PE13 | |
| Hotend sensors | PA3, PA1 | PT100 with amplifier (stock table 25) |
| Bed heater | PA10 | solid state relay (high = on), feedback !PA12 (low = powered) |
| Bed sensor | PC0 | EPCOS 100K, 4.7K pullup |
| Board sensor | PA2 | EPCOS 100K, controls the electronics fan |
| Part fans | PC9 (T0), PC7 (T1) | |
| Hotend fans | PA8 (T0), PC8 (T1) | on above 60C |
| Electronics fan | PC6 | on above 45C board temperature |
| Case light | PB8 | PWM, default 150/255 |
| Nozzle contact switches | ^!PA7 (T0), ^!PE8 (T1) | low when touching |
| Contact switch power | PD14 | |
| Filament motion sensors | PA4 (T0), PA0 (T1) | analog |
| Nozzle identification | PA5 (T0), PA6 (T1) | analog, resistor in the hotend, see below |
| Board revision | PB1 | analog divider |
| Mains failure input | PC12 (rev 1), PD15 (rev 2) | high = failure, pullup |
| Power switches | PC10 motors, PC11 toolhead heaters, PA9 bed, PD4 display | all on at boot |
| StallGuard outputs | rev 1: PE3 shared; rev 2: X PD12, X2 PE3, Y PB5, Z PE9 | |

TMC mux selection (PB15, PD10, PD11): X 010, X2 001, Y 100, Z 110,
E0 111, E1 011 (1 = high).

Nozzle identification: a resistor in the hotend against a pullup to
3.3V.  The pullup of about 4.7K is derived from the windows of the
stock firmware (`NOZZLE_TYPES` in `snapmaker_j1.py`), not measured on
the board; the 0.4 and 0.6mm resistors are confirmed on hotends.

| Nozzle | Window | Resistor |
|---|---|---|
| 0.4mm brass | 0-100mV | 0 Ohm (confirmed) |
| 0.2mm brass | 116-316mV | about 330 Ohm |
| 0.6mm brass | 390-590mV | 820 Ohm, marked B21 (confirmed) |
| 0.8mm brass | 698-898mV | about 1.5K |
| 0.4mm hardened steel | 1015-1215mV | about 2.4K |

Without a hotend the input reads out of range ("nozzle missing").

### Mechanics

* X1 range -13..324 (homes at -13), X2 range 0..337 (homes at 337 or
  at its calibrated offset), minimum carriage distance 24mm.
* Y 0..202, Z 215mm travel (the bed homes down to Z max).
* Steps: X/Y 80/mm, Z 1600/mm, E 138.58/mm (16 microsteps).
* Currents (RMS): X/X2 1.0A, Y 1.4A, Z 1.0A, E 0.8A, sense 0.150 Ohm,
  stealthChop on all axes.
* Bed leveling: three knobs (rear center fixed, front left, front
  right) at (162,187), (47,7), (277,7).
* XY calibration feature in the bed center (162,101), probed from 1.2mm
  below the bed surface with the build plate removed.

## Stock behavior and its Klipper implementation

| Stock function | Klipper implementation | New code |
| --- | --- | --- |
| Motion, IDEX full control, duplication, mirror | `cartesian` + `[dual_carriage]`, `SET_DUAL_CARRIAGE`, `SYNC_EXTRUDER_MOTION`; `M605` macro | macros |
| Backup mode (continue on the other toolhead after a runout) | runout macro switches the tool and remaps T/M104/M106 | macros |
| Print mode from the file header (`;Extruder Mode:`) | `SNAPMAKER_FILE_MODE` from `SDCARD_PRINT_FILE` | `snapmaker_j1` |
| Print mode chosen in the print dialog, print moved in X, checks of the file (one toolhead, width) | `SDCARD_PRINT_FILE MODE= X_OFFSET=`, `M605` of the file ignored meanwhile | KlipperScreen add-on (`print_mode.py`), macros |
| Homing order Z, X, Y and tool restore | `[homing_override]` | macros |
| Tool change with Z hop and parking | `T0`/`T1` macros | macros |
| TMC2209 behind a UART mux | `[tmc2209]` with `select_pins` | none |
| Noise modes (normal/silent/loud) | `SET_VELOCITY_LIMIT` (200/8000, 75/3000, 300/8000), `SET_TMC_FIELD en_spreadcycle` | macros |
| Input shaping (M593) | `[input_shaper]` per carriage | macros |
| Linear advance (M900) | pressure advance | macros |
| PT100 hotend sensors | `[adc_temperature]` from the stock table | none |
| Thermal protection | `[verify_heater]`, min/max temp (5-320C nozzles, 5-110C bed) | none |
| Highest heater target (MAXTEMP - OVERSHOOT: 300C nozzles, 100C bed) | `M104`/`M109`/`M140`/`M190`/`SET_HEATER_TEMPERATURE` limit the target | macros |
| Heater supply switches cut on errors | `[output_pin]` with `shutdown_value: 0` | none |
| Bed relay self check | continuous feedback monitoring of PA12 | `snapmaker_j1` |
| Board revision detection | ADC check against the configured revision | `snapmaker_j1` |
| Nozzle type detection | ADC classification, `SNAPMAKER_QUERY_HARDWARE` | `snapmaker_j1` |
| Nozzle diameter check and retraction warning (above 2 mm) before a print ("Inconsistent Nozzle Diameter", "Inappropriate Retraction Distance") | `SNAPMAKER_CHECK_NOZZLES` from `SDCARD_PRINT_FILE`, `action:prompt` dialog | `snapmaker_j1` |
| Missing hotend ("nozzle loss") | heater blocked until the hotend is back (shutdown while printing) | `snapmaker_j1` |
| Fans (part, hotend, electronics) | `fan_generic`, `heater_fan`, `temperature_fan` | none |
| Case light (M355), dimmed after a time without touch | `[output_pin]`, "Light" panel | macros, KlipperScreen add-on |
| Nozzle contact probing (Z) | probe interface using the active nozzle's switch | `snapmaker_j1_probe` |
| Calibration touches (fast touch, slow touches, switch opening point, trimmed mean) | stock sequence on the probe switch | `snapmaker_j1_probe` |
| StallGuard crash detection while probing | DIAG line armed with the nozzle switch on one trsync, thresholds from SG_RESULT | `snapmaker_j1_probe` |
| Z offset calibration | `PROBE` + `SNAPMAKER_Z_ENDSTOP_ADJUST` | `snapmaker_j1_probe` |
| Heated bed leveling (knobs) | `[screws_tilt_adjust]` | none |
| XY offset calibration of T1 | horizontal probing of the bed center feature | `snapmaker_j1_probe` |
| T1 nozzle height adjustment | `SNAPMAKER_NOZZLE_HEIGHT` | `snapmaker_j1_probe` |
| Build plate thickness | Z origin shift, setting in the calibration menu | `snapmaker_j1_probe` |
| PID functional range of the nozzles (full power more than 10C below the target, no integration there) | `ControlPID` with the same range for the nozzles | `snapmaker_j1` |
| `M109` waits until the target is reached (`S`, only when heating; `R` also when cooling) | `M109` with `TEMPERATURE_WAIT` instead of Klipper's wait for a settled temperature | macros |
| PID autotune of the nozzles (stock: 235C, 8 cycles, classic Ziegler-Nichols), here also of the bed | `PID_CALIBRATE` replaced: result applied and stored at once, abortable; `SNAPMAKER_PID_RESET`; "PID Auto Tune" in the calibration menu | `snapmaker_j1`, KlipperScreen add-on |
| Extruder calibration (`rotation_distance`) | not in the stock firmware: "Extruder Calibration" in the calibration menu, `SNAPMAKER_EXTRUDER_CALIBRATE`, `SNAPMAKER_EXTRUDER_RESET` | `snapmaker_j1`, KlipperScreen add-on |
| Analog filament runout/jam detection | motion sensor based on the analog reading | `snapmaker_j1_filament_sensor` |
| Pause / resume with parking, priming and wiping | `PAUSE`/`RESUME` macros, `SAVE_DUAL_CARRIAGE_STATE` | macros |
| Paused print: part fans off, nozzles off and bed at a standby temperature after a delay, heat again (RESUME, load filament) | `SNAPMAKER_SET_PAUSE_STANDBY BED= DELAY=`, `SNAPMAKER_PAUSE_HEAT`, "Pause Standby" panel | macros, KlipperScreen add-on |
| Power loss detection and recovery | state checkpoints, shutdown, `M23`/`M26`/`M24` resume | `snapmaker_j1_power_loss` |
| Factory bootloader boot state | restore "application normal" at startup | MCU |
| Firmware update via the display | `scripts/snapmaker_j1_package.py`, `scripts/snapmaker_j1_flash.py` (stock update protocol to the factory bootloader) | script |
| Calibration menu and workflows | KlipperScreen add-on | add-on |

Not ported: the SACP display protocol (the stock display application
cannot control Klipper), CNC/laser functions of the shared display code,
the optional StallGuard check of Z homing (`M2000 S14`, off by default
in the stock firmware) and the simultaneous T0/T1 parking move of
`M2000 S200` (tool changes park the inactive carriage first).

### Limits

The limits come from the stock firmware (SnapmakerController-IDEX, its
defaults are byte identical in the firmware of a J1's main controller)
and, where the values stored on a J1 are lower (M503), from those:

| Limit | Stock | Klipper |
| --- | --- | --- |
| Steps per mm X/Y/Z/E | 80 / 80 / 1600 / 138.58 | `rotation_distance` 40 / 40 / 2 / 23.091 |
| Travel T0, T1, Y | X -13..324, X2 0..337 (home 337), Y 0..202 | same |
| Z | homes up, soft minimum about 9.5mm below the plate surface (home offset) | `position_min: -8` (the calibrations probe the bare bed) |
| Velocity X/Y/Z | 350 / 300 / 10 mm/s (stored) | `max_velocity: 300`, `max_z_velocity: 10` |
| Acceleration X/Y/Z | 10000 / 8000 / 100 mm/s^2 (stored) | `max_accel: 8000`, `max_z_accel: 100` |
| Extruder only | 40 mm/s (stored), 6000 mm/s^2, 200mm, 170C minimum | same |
| Motor current | X 1000, Y 1400, Z 1000, E 800 mA RMS, 0.15 ohm | same; hold current not reduced (Klipper's recommendation) |
| Heaters | target up to 300C / 100C, shutdown 320C / 110C, fault below 5C | same (macros limit the target) |
| Homing | 50 / 50 / 10 mm/s, second touch a tenth, 2mm back off | same |


## Klipper changes

### MCU

* `MACH_GD32F305`: stm32f105 "connectivity line" register set with the
  120MHz clock tree above, Cortex-M4 code generation.
* `STM32_FLASH_START_2800`: 10KiB bootloader offset.
* `STM32_SNAPMAKER_BOOTLOADER` (`src/stm32/snapmaker_boot.c`): at
  startup it rewrites the update header status to 0xAA05 when it is not
  set (as the stock firmware does); a bootloader request resets into the
  factory bootloader, which waits 6 seconds for a new image.

### Host modules

#### [snapmaker_j1]

```
[snapmaker_j1]
hardware_version: 2
#   Board revision the configuration is written for: 1, or 2 for
#   revision 2 and the later ones (wired alike, as the stock firmware
#   treats them). The power loss and StallGuard wiring of revision 1
#   differs. printer-snapmaker-j1-2022.cfg is written for revision 2 and
#   includes snapmaker_j1_board.cfg next to printer.cfg: on a revision 1
#   board Klipper writes that file with the revision 1 pins
#   (hardware_version, sense_pin of [snapmaker_j1_power_loss],
#   stallguard_pin_* of [snapmaker_j1_probe]) and restarts once; on a
#   later revision it removes the file. If the revision still does not
#   match, Klipper shuts down. This parameter must be provided.
hw_version_pin: PB1
nozzle_id_pin_t0: PA5
nozzle_id_pin_t1: PA6
#   Analog inputs for the board revision and nozzle identification.
#bed_feedback_pin:
#   Input reporting whether the bed heater is powered. If set, Klipper
#   shuts down when the feedback disagrees with a fully on or fully off
#   heater for bed_feedback_time seconds.
#bed_feedback_time: 2.0
```

Commands: `SNAPMAKER_QUERY_HARDWARE` reports the detected board revision
and nozzle types; `SNAPMAKER_FILE_MODE FILENAME=<file>` selects the IDEX
mode from the file header; `SNAPMAKER_CHECK_NOZZLES FILENAME=<file>`
compares the nozzle diameters of a file with the installed nozzles and
reads its retraction distance.  The macro `SNAPMAKER_PRINT_MODE
[FILENAME=<file>]` offers the print modes of a file for the web interface
(`action:prompt`), with the checks of `scripts/snapmaker_j1_print_file.py`
that the print dialog of the touch screen uses too; the KlipperScreen
add-on sets up its Mainsail panel and dialog look (`web_panel.py`,
`mainsail.css`).
Status: `hardware_version`, `detected_hardware_version`, `nozzle_t0`,
`nozzle_t1` (`material`, `diameter`, `adc_mv`), `nozzle_check`
(`filename`, `mismatch`, `file`, `machine`, `retraction`, `mode`,
`x_offset`), `bed_feedback`.

Like the stock display, `SDCARD_PRINT_FILE` asks before printing a file
made for other nozzle diameters.  The diameters come from the header
(`;Extruder 0 Nozzle Size:` of the J1 profiles, `;nozzle_0_diameter(mm):`,
Cura's `;EXTRUDER_TRAIN.0.NOZZLE.DIAMETER:`) or from the slicer settings
at the end of the file (`; nozzle_diameter = 0.4,0.4` of PrusaSlicer and
OrcaSlicer); a tool without a diameter in the file is not checked, an
undetected nozzle counts as a mismatch.  The dialog uses Klipper's
`action:prompt` protocol, so KlipperScreen, Mainsail and Fluidd show it:
"Cancel" (`_SNAPMAKER_NOZZLE_CANCEL`) or "Continue Anyway"
(`_SNAPMAKER_NOZZLE_CONTINUE`).  After it, a file that retracts more than
2 mm (`;Extruder 0 Retraction Distance:` of the J1 profiles, or
`retraction_length` and `filament_retraction_length` of OrcaSlicer, the
filament's winning) gets a second dialog "Inappropriate Retraction
Distance" (`_SNAPMAKER_RETRACTION_PROMPT`); "Continue Anyway"
(`_SNAPMAKER_CHECKED_CONTINUE`) prints the file.
`SDCARD_PRINT_FILE FILENAME=<file> NOZZLE_CHECK=0` prints without the
checks (the calibration prints, as in the stock firmware).

`SDCARD_PRINT_FILE FILENAME=<file> MODE=<FULL_CONTROL|DUPLICATION|MIRROR|BACKUP>
X_OFFSET=<mm>` prints the file in that IDEX mode, moved by X_OFFSET in X
(the print dialog of the touch screen computes it as the stock display
does); the `M605` of the file is ignored during that print.  To leave the
purge line of the start G-code in place, the print dialog prints a copy
of the file (`snapmaker_j1/print_mode/`) with `SET_GCODE_OFFSET X=` before
the first layer (`;LAYER_CHANGE`, `;LAYER:0`) and `X_OFFSET=0`.

The hotends are pushed in without a cable; a missing hotend opens its
temperature sensor, which then reads far above `max_temp`.  As the stock
firmware ("nozzle loss"), this only blocks the heater of that hotend:
`snapmaker_j1` moves the upper limit of the hotend sensors from the MCU
range check to the host (the MCU keeps checking `min_temp`).  A reading
above `max_temp` for 1s with the identification resistor missing turns
the heater off and rejects new targets ("Nozzle L not detected. Insert
the hotend."), and a "Nozzle Missing" dialog (action:prompt) opens until
the hotend is back; then the heater works again without a restart.  The
KlipperScreen add-on shows a temperature above `max_temp` as N/A.  With the hotend present, or while printing, a reading above
`max_temp` shuts Klipper down as before; the shutdown message then starts
with "Nozzle L/R not detected. Insert the hotend." if the hotend is
missing.  The KlipperScreen add-on shows a
shutdown or error as "Printer stopped" with the reason only (without
Klipper's restart instructions) and a single Restart button
(`FIRMWARE_RESTART`) next to Menu.

#### [snapmaker_j1_probe]

```
[snapmaker_j1_probe]
pin_t0:
pin_t1:
#   Contact switch pins of the left and right nozzle.
#power_pin:
#   Pin powering the switches while probing or calibrating.
#power_on_delay: 0.100
z_offset:
#speed, lift_speed, samples, sample_retract_dist, samples_result,
#samples_tolerance, samples_tolerance_retries:
#   See the "probe" section.
calibration_points:
#   X, Y of the calibration points, one per line. The first point is
#   the XY calibration feature in the bed center.
#travel_z: 15
#travel_speed: 150
xy_probe_z:
#   Height for horizontal probing (calibrations use -1.2mm minus the
#   build plate thickness).
#z_probe_distance: 30
#z_probe_speed: 5
#z_probe_slow_speed: 0.5
#z_live_speed: 1.25
#xy_probe_distance: 8
#   Longest fast XY touch.  The hole wall is about 4.6mm from the center;
#   no contact within this distance aborts the calibration (stock: 15).
#xy_probe_speed: 13.333
#xy_probe_slow_speed: 1.333
#probe_backoff: 1
#probe_max_delta: 0.25
#probe_samples: 5
#   Calibration touches (stock calibtration.cpp): one fast touch over
#   up to the probe distance, then probe_samples slow touches starting
#   probe_backoff above the surface, each reaching 2 * probe_max_delta
#   further (twice that for the first slow touch).  The live height
#   measurement uses z_live_speed for its slow touches.
#max_t1_offset: 5
#max_center_offset: 5
#plate_thickness: 5
#   Thickness of the build plate in mm: Z 0 is this much above the bed
#   surface the calibrations measure. SNAPMAKER_SET_PLATE_THICKNESS (and
#   the calibration menu) store another one in save_variables.
#stallguard_pin_stepper_x:
#stallguard_pin_dual_carriage:
#stallguard_pin_stepper_y:
#stallguard_pin_stepper_z:
#   DIAG (StallGuard) outputs of the drivers. Revision 2 boards: PD12,
#   PE3, PB5, PE9; revision 1 boards: !PE3 for all four. Without these
#   pins the fast touches run unguarded.
#stallguard_measure: True
#   Derive the Z threshold from SG_RESULT during the first travel moves
#   after a restart (stock: SG_RESULT/3 - 25 above 3mm/s).  The stock
#   firmware derives X and Y as well (/12 and /10 above 50mm/s), but at
#   the probe speed of 13.3mm/s SG_RESULT is only 68-86 on the J1, so
#   those thresholds (30-35, stall at SG_RESULT <= 2 x threshold) stopped
#   touches without obstacle; X and Y use 20.
#stallguard_threshold_stepper_x: 20
#stallguard_threshold_dual_carriage: 20
#stallguard_threshold_stepper_y: 20
#stallguard_threshold_stepper_z: 80
#   Fixed SGTHRS values (no measurement for this driver). Unset, the
#   stock defaults apply until a measurement replaces them.
```

The module registers as the printer `probe` and uses the switch of the
active carriage (the other carriage is parked first).  Besides the
calibration session commands (see Calibration) it provides
`SNAPMAKER_PROBE_XY_CENTER [TOOL=] [Z=]` (in a calibration session),
`SNAPMAKER_Z_ENDSTOP_ADJUST OFFSET=` (moves the Z origin up by OFFSET,
updating `position_endstop` and `position_max` of `[stepper_z]`) and
`SNAPMAKER_QUERY_STALLGUARD` (thresholds, their source and the DIAG
line states).  It replaces Klipper's `Z_OFFSET_APPLY_ENDSTOP` and
`Z_OFFSET_APPLY_PROBE`: instead of a value for `SAVE_CONFIG` (which
conflicts with `position_endstop` in `printer.cfg`), they store the Z
offset in the Z origin like `SNAPMAKER_Z_ENDSTOP_ADJUST` and set the Z
offset to 0; during a print, when the print ends.  The descent for XY probing is a probing move: a nozzle
contact before reaching the calibration height aborts with a request to
remove the build plate.  Status: `calibration` (`active`, `datum`,
`height_difference`, `height_valid`, `z_origin_offset`, `t1_offset`,
`bed_center_offset`) and `stallguard` (`threshold`, `sg_result` per
driver) in addition to the probe status.

Calibration touches follow the stock firmware: the nozzle approaches
until its switch closes, then moves back until the switch opens; the
opening position is the result.  A measurement takes one fast touch
(discarded) and five slow ones and averages them without the highest
and lowest.  Only the regular probe commands (`PROBE`, `BED_MESH`, ...)
use Klipper's trigger position.

During the fast touch the DIAG line of the moving driver (Z, Y or the
active X carriage) is armed together with the nozzle switch on the same
trsync, with `SGTHRS` set and StealthChop enabled for that driver only.
`TCOOLTHRS` enables StallGuard above 10mm/s (Z: 4.8mm/s) only, the
speeds below which the stock firmware ignores a stall: a motor starting
from standstill gives a low SG_RESULT.  `TCOOLTHRS` counts the driver's
internal clock, which on a J1 runs about 6% off its nominal 12MHz, so
the value is computed for 80% of these speeds; with the exact value the
Z touch (5mm/s) was never guarded.  A stall stops the move at once and
aborts the calibration with "StallGuard stopped the ... axis"; the axis
must be homed again (as in the stock firmware).  A DIAG line that is
already active before the move (driver error) is logged and the touch
runs without StallGuard.

`SNAPMAKER_STALLGUARD_TEST AXIS=X|Y|Z [TOOL=] [DIRECTION=1|-1]
[DISTANCE=] [SPEED=] [THRESHOLD=]` runs one fast touch from the current
position, to test the collision detection by blocking the axis by hand,
and reports whether StallGuard stopped it.  For Z hold a lead screw:
holding the bed does not load the motor enough (the lead screws give
the bed a force of about 300N).  `THRESHOLD=255` forces a stop of an
unblocked axis, which tests its DIAG line without blocking it.

#### [snapmaker_j1_filament_sensor]

```
[snapmaker_j1_filament_sensor my_sensor]
adc_pin:
extruder:
#check_distance: 3
#threshold:
#   Minimum change of the normalized reading per check_distance of
#   extrusion. The default follows hardware_version of [snapmaker_j1]
#   as in the stock firmware: 15/4096 on revision 2 boards, 8/4096 on
#   revision 1.
#check_count: 3
#   Consecutive checks without motion that report a runout or jam.
#dead_space_min:
#dead_space_max:
#   Readings outside this range are "dead space" where the sensor
#   changes little (revision 2: 60/4096 and 4060/4096, revision 1: 0
#   and 1433/4096).
#dead_space_checks: 2
#   Additional checks before a runout in the dead space (stock: 4mm in
#   steps of its 2mm setting).
#pause_on_runout, runout_gcode, insert_gcode, event_delay, pause_delay:
#   See the "filament_switch_sensor" section.
```

The sensors check while the toolhead moves; a runout only acts while a
print runs (`_SNAPMAKER_FILAMENT_RUNOUT`): the print pauses when the
sensor of a printing toolhead reports it, in backup mode the print
continues on the other toolhead once.  `SET_FILAMENT_SENSOR` and the
stock `M412 S<0|1> T<0|1>` switch a sensor; the state is kept in the
save_variables file (`snap_j1_<name>_enabled`) like the stock EEPROM
setting.  `RESUME` and `SNAPMAKER_POWER_LOSS_RESUME` prime the
toolheads (at the purge positions beside the wipers, see below, then
wiping on them) and refuse to continue when an enabled sensor of a printing
toolhead saw no filament motion (stock: power loss resume).  The
KlipperScreen add-on shows both sensors with their switch in the
extrude panel.

When a print pauses for a runout or an `M600` filament change, the
macros store the toolhead in `_SNAPMAKER_STATE` (`runout_tool`,
`runout_reason`) and the add-on opens the stock refill dialog instead
of the extrude panel: unload, insert the filament, heat and feed 100mm
at 320mm/min (stock 240), then "Continue Printing" (`RESUME`) or load again.
In duplication and mirror mode the dialog selects the toolhead and only
that extruder moves.  `LOAD_FILAMENT` and `UNLOAD_FILAMENT [TOOL=<0|1>]
[TEMP=<°C>] [LENGTH=<mm>] [SPEED=<mm/min>]` use the active toolhead and
the print temperature by default (220°C below 170°C); they are also
used by the load/unload buttons of the KlipperScreen extrude panel.
Loading feeds at 320mm/min (stock 240, a third more; 600mm/min made
the extruder skip).
`SNAPMAKER_LOAD_FILAMENT` / `SNAPMAKER_UNLOAD_FILAMENT` also take
`TOOL=2`: both nozzles heated to their targets, then extruder1 follows
extruder (`SYNC_EXTRUDER_MOTION ... MOTION_QUEUE=extruder`) for one move
of both, since Klipper's single motion queue runs two separate moves
one after the other; and `SERVICE=1`: both nozzles at the nozzle service
position (`SNAPMAKER_NOZZLE_SERVICE`) instead of beside the wiper.
Before loading, unloading and the extrude/retract buttons of that panel
the nozzle moves 11mm (right nozzle 7mm) off its endstop, just beside its parking wiper, so
the filament falls down between the wiper and the bed as on the stock
firmware (a parked nozzle presses the filament into the silicone;
`variable_offset` of `_SNAPMAKER_FILAMENT_MOVE`), homing first if needed,
with the bed at
least at Z50 (in a paused print 12mm above the print; `RESUME` restores
the carriages and the height).

#### [snapmaker_j1_power_loss]

```
[snapmaker_j1_power_loss]
sense_pin:
#debounce_delay: 0
filename:
#   File holding the recovery state.
#save_interval: 30
#   Also store the state every save_interval seconds while printing (it
#   is always stored on a layer change and on a mains failure).
#save_objects:
#   Printer objects whose status is stored with the state.
resume_gcode:
#   Template run by SNAPMAKER_POWER_LOSS_RESUME before the print
#   continues; the stored state is available as "state".
```

While printing the module records, every 250ms, the file position and
g-code state together with the time the corresponding moves finish.
On a mains failure it selects the last state whose moves were executed,
shuts Klipper down (all heaters and heater supplies off, motion stops)
and writes the state atomically.  `SNAPMAKER_POWER_LOSS_RESUME` runs
`resume_gcode` (heat, home with Z first - the bed moves away from the
print -, restore the IDEX mode with its duplication offset, prime, couple
the carriages again in duplication or mirror mode - priming parks them
one by one -, move back) and continues the
file at the stored position.  Where the nozzle stood the oozed filament
forms a blob: the hot nozzle waits 1mm above the stop position for 10s
and descends the last millimetre at 0.1mm/s, melting through the blob
instead of tearing the print off the bed (`soften_height`,
`soften_dwell`, `soften_speed` of `_SNAPMAKER_POWER_LOSS_RESTORE`).
`SNAPMAKER_POWER_LOSS_STATUS` and
`SNAPMAKER_POWER_LOSS_CLEAR` report and discard the state.  The state
is discarded when a print completes, is cancelled or a new print starts;
a paused or failed print keeps it.  The module looks for a running print
every second while idle (a print start macro may move the toolhead
before the file is opened, so the idle_timeout "printing" event alone
misses it), and syncs the directory after writing or removing the state
(the J1 root file system commits only every 60s).  When Klipper becomes
ready with a stored state, the display asks to resume the print, as the
stock display does ("Resume", "Later", "Discard").

The stock firmware lowers the bed by 5mm after a mains failure.
Klipper cannot run new moves after an emergency stop, so the nozzle
remains above the print until the recovery homes Z.

## Compatibility

Releases are tagged `vX.Y.Z` (the update manager shows this version).
Each release is made and tested with the versions listed in its
[versions.conf](../versions.conf); for this release:

| Component | Version | Commit | Date |
| --- | --- | --- | --- |
| [Klipper](https://github.com/Klipper3d/klipper) | v0.14.0-1-g7558e8c2 | `7558e8c2` | 2026-11-24 |
| [Moonraker](https://github.com/Arksine/moonraker) | v0.11.0-4-gb559b9a | `b559b9a8` | 2026-10-21 |
| [KlipperScreen](https://github.com/KlipperScreen/KlipperScreen) | v0.4.7-229-g4b31d98 | `4b31d984` | 2026-11-27 |
| [KlipperSnapmakerJ1-os](https://github.com/Nimrasol/KlipperSnapmakerJ1-os) | Debian 12 (bookworm) armhf, Python 3.11, lk2nd and Linux 6.12 (msm8916-mainline) | | |

What depends on each version, and how it was tested:

* **Klipper:** the firmware patch (`src/stm32`, applies to this commit)
  and the host modules, which use Klipper internals (`probe`,
  `dual_carriage`, the runout helper of `filament_switch_sensor`,
  `virtual_sdcard`, `configfile`, `save_variables`).  Tested with batch
  runs of the printer configuration, all calibration workflows, SD card
  printing and the power loss recovery; the firmware builds.
* **KlipperScreen:** the add-on interface (`addons/`, `_load_panel`), the
  base panel, `ScreenPanel.prettify` and the fan, pins and job status
  panels the add-on adjusts, and the theme files.  Tested with all
  calibration workflows and 71 pages of KlipperScreen against a simulated
  J1 (layout checks included).
* **Moonraker:** the update manager entry (pinned commits) and the
  systemd service provider of the image.  Tested in the user space test of the image
  (Moonraker connected to Klipper, all repositories valid and unmodified
  in the update manager).

The update manager keeps Klipper, Moonraker and KlipperScreen as clones of
their own repositories, but offers updates only up to the versions of
`versions.conf`: `moonraker/KlipperSnapmakerJ1.conf` sets
`pinned_commit` for their entries (written by
`scripts/snapmaker_j1_versions.py`; `--check` verifies it before a
release).  A release of KlipperSnapmakerJ1 with newer tested versions
moves the pins; Moonraker restarts after that update and then offers
Klipper, Moonraker and KlipperScreen up to the new versions.  A version
newer than the pin (installed by hand) is kept and not offered back.
KlipperSnapmakerJ1 itself is offered only as releases (`channel:
stable`); the add-on (`update_notice.py`) reads the update status a
minute after Klipper is ready and then hourly, and asks once per new
release (stored in its settings) whether to update, not while printing,
over another dialog or the dark screen saver.  The switch **Release
candidates** at the end of the Update panel (`update_channel.py`) writes
`snapmaker_j1/moonraker.conf` as a file that includes the repository's
entry with `channel: beta`, or links it again, and restarts Moonraker.
After a Klipper update, rebuild and install the main controller firmware
when Klipper reports a protocol mismatch (`firmware/build.sh`, which also
names the tested version).

## Building and installing

On the Klipper host (the display module), with Klipper, Moonraker and
KlipperScreen installed:

1. Install this repository:
   ```
   cd ~
   git clone https://github.com/Nimrasol/KlipperSnapmakerJ1.git
   ./KlipperSnapmakerJ1/install.sh
   ```
   This links the host modules into `~/klipper/klippy/extras`, the
   configuration into `~/printer_data/config/snapmaker_j1` (included
   from `printer.cfg`), the KlipperScreen add-on, theme and menu, and
   adds the Moonraker update manager entry.  The links come from
   `scripts/snapmaker_j1_links.sh`.  On the J1 display system the
   `snapmaker_j1` module installs a systemd drop-in
   (`scripts/30-j1-links.conf`) for `klipper` and `KlipperScreen` that
   runs it before the service starts: the Klipper links at every start
   (an update may bring a new module), the KlipperScreen add-on and
   theme when the checkout lacks its marker in `.git/info` (a hard
   recovery in the update manager clones a fresh one).  The script ends
   with `sync`, so that a switch-off right after an update does not leave
   empty files.  The module also installs the udev rule
   `scripts/90-j1-usb.rules`, which mounts a FAT32 USB stick read only at
   `~/printer_data/gcodes/usb`, and the NetworkManager file
   `scripts/90-snapmaker-j1-wifi-powersave.conf`, which switches Wi-Fi
   power saving off (it delayed packets and Mainsail lost its
   connection; it applies from the next connect).  Defaults of the values
   calibrated per printer (`position_endstop` and `position_max` of
   `[stepper_z]` and `[dual_carriage]`, `control` and the PID values of
   both nozzles and the bed) are written to `printer.cfg` itself, so
   they can be edited there.  The J1 calibrations and `PID_CALIBRATE`
   store their results in `snapmaker_j1_variables.cfg` (see
   Calibration), which apply at once and override the defaults; no
   `SAVE_CONFIG` or Klipper restart is needed, and the KlipperScreen
   menu has no "Save Config" entry.  The
   PID defaults were measured on a J1 with the stock heaters: the bed
   with `PID_CALIBRATE` at 60C (59.828 / 1.050 / 852.544), the nozzles
   (28 / 0.65 / 180) tuned from heat-up curves at 220C, because the
   `PID_CALIBRATE` result (about 12.4 / 0.53 / 72) overshot by 5C; they
   overshoot about 1.5C and recover from the part fan switching to 100%
   within about 85 s.  The nozzles use the functional range of the
   stock firmware: more than 10C below the target they heat at full
   power without integrating, so heating up from a standby temperature
   (tool changes with ooze prevention) no longer winds the integral up;
   175 -> 240C overshot 3C with calibrated values and 1.5C with the
   defaults before, 0.4C and 0.3C with it.  `PID_CALIBRATE HEATER=extruder TARGET=220`
   (likewise `extruder1`, and `heater_bed` at 60) measures and stores
   values of the own printer (`snap_j1_pid_<heater>`; the add-on
   replaces Klipper's command at startup).  Check
   `hardware_version` and the mains failure pin in the printer
   configuration.
2. Build and package the main controller firmware:
   ```
   ./KlipperSnapmakerJ1/firmware/build.sh
   ```
   The script applies `firmware/klipper-gd32f305-snapmaker.patch` (the
   GD32F305 chip option and the factory bootloader support) to a copy
   of the installed Klipper, builds it with
   `firmware/snapmaker-j1.config` (the options listed at the top of
   `printer-snapmaker-j1-2022.cfg`) and packages the result into
   `firmware/out`.
3. Install the firmware with Klipper stopped:
   ```
   sudo systemctl stop klipper
   ~/klippy-env/bin/python ~/KlipperSnapmakerJ1/scripts/snapmaker_j1_flash.py \
       ~/KlipperSnapmakerJ1/firmware/out/mc.bin
   sudo systemctl start klipper
   ```
   The script checks the image (header, checksums, start address after
   the bootloader, vector table), resets the main controller into its
   factory bootloader (Klipper's serial bootloader request; the stock
   firmware accepts the image itself) and sends the image the way the
   stock display does: the factory bootloader checks the header, erases
   and writes only the application pages and starts the new firmware
   after checking its checksum.  If the update is interrupted (power
   loss, closed connection) the main controller stays in its bootloader;
   run the script again.

   For the first installation, while the main controller still runs
   the stock firmware, connect its USB port (USART1 through a CH340) to
   any Linux computer, for example a Raspberry Pi, and run the same
   script there:
   ```
   python3 snapmaker_j1_flash.py -d /dev/ttyUSB0 -v mc.bin
   ```
   It restarts the stock firmware with `M1999` and installs the image
   through the factory bootloader, as Snapmaker's own USB update tool
   does (tested on a J1 with stock firmware 2.2.14, about 30 seconds).
   The USB port stays the recovery path: the bootloader listens there
   for 6 seconds after every power up, so when the firmware does not
   answer, start the script with `-w 60` and switch the printer off and
   on.  Alternatively `update.bin` on a USB stick with the stock
   display's firmware update from USB does the same.

Updates of this repository are offered by the Moonraker update manager
(KlipperScreen "Update", Mainsail, Fluidd).  When an update of Klipper
changes the protocol to the main controller, rebuild and install the
firmware.

The display module also powers the Klipper host when Klipper runs on
it; PD4 is therefore an initial pin of the firmware and never switched
off.  To return to the stock firmware, install a stock `mc.bin` or
`update.bin` with the same script (for example the cached package of
the stock display, `/data/data/com.snapmaker.j1/app_update/mc.bin`),
then the stock display image.

SWD (ST-Link etc.) is only needed when the bootloader itself is
damaged.  The bootloader cannot be recreated from Klipper or the stock
packages, so when using SWD:

* first read and keep 0x08000000-0x080027FF (bootloader and serial
  number) and 0x080F9800-0x080FFFFF (factory data, header, settings),
* never use "mass erase", "erase chip" or "full chip erase", and do not
  change the option bytes or the read protection,
* program `klipper.bin` at 0x08002800 and `boot-header.bin` at
  0x080FD000 with "erase sectors" (only the pages that are written).

## Calibration

The stock calibrations measure on the bare heated bed (build plate
removed) with both nozzles at 220C and the bed at 60C; the print
surface is the measured bed surface plus the build plate thickness.
Results are collected in a calibration session and only stored when the
calibration completes (`SNAPMAKER_CAL_FINISH SAVE=1`); quitting
discards them.  They are stored in `snapmaker_j1_variables.cfg`
(`save_variables`) and take effect at once, without a restart and
without homing again: the Z origin (`snap_j1_z_endstop`, the
`position_endstop` and `position_max` of `[stepper_z]`), the X endstop
of the right carriage (`snap_j1_t1_endstop`, the carriages home X once
to take it), the Y offset of the right nozzle and the bed center.  The
values in `printer.cfg` are the defaults until a calibration stored its
own.  The
bed leveling stores the Z origin (`position_endstop` of `[stepper_z]`):
the bed homes to the Z endstop, and turning the leveling wheels changes
the nozzle height at that position.  The assisted Z offset calibration
sets the right nozzle with its thumbwheel only and stores nothing; the
manual one also takes the Z origin from the left nozzle and the
calibration card.

### Calibration menu (KlipperScreen)

The touch screen menu reproduces the stock "Calibration" page with its
five entries, plus "PID Auto Tune", "Extruder Calibration" and a
"Build Plate" entry for the plate thickness; the first three can be
switched between the assisted (sensor) and the manual workflow ("Assist
Mode"), Heated Bed Leveling in manual mode also between the bare bed
and the build plate ("With Build Plate"):

| Entry | Assisted workflow | Manual workflow |
| --- | --- | --- |
| Heated Bed Leveling | remove plate, heat, clean nozzles, rear reference, live height bar while turning the front left and front right wheels, restore | checklist, calibration card at the rear point, then the front wheels at the same height; With Build Plate: plate on, left nozzle 220C and bed 60C or its higher target (`SNAPMAKER_CAL_PLATE_HEAT`), clean the left nozzle, the same three points on the hot plate (Z origin shifted by the plate thickness), nothing stored |
| Z Offset Calibration | remove plate, loosen the right extruder screws, heat, clean, live height bar while turning the right extruder thumbwheel, tighten and restore | checklist, calibration card with the left nozzle (sets the Z origin), then the right nozzle thumbwheel at the same height |
| XY Offset Calibration | remove plate, heat, clean, automatic probing of the bed center feature, restore | test print of an X and a Y vernier scale, page explaining how to read them, entering the two values (0.1mm steps, -1.0 to +1.0) |
| Offset Calibration Check | plate check, load filament (material, nozzle and bed temperature), check print, Z and XY evaluation pages | - |
| Vibration Compensation | plate check, load filament, test print with 80/65/50/35Hz areas, choice per axis | - |
| PID Auto Tune | choice of left nozzle, right nozzle, heated bed, both nozzles or all heaters (one after another, the next starts 5s after a result); the stored values (default or tuned) and "Restore Default"; info page, autotune with temperature and progress (Quit aborts it), result | - |
| Extruder Calibration | choice of left or right nozzle; the `rotation_distance` values (default or calibrated) and "Restore Default"; start page with material and nozzle temperature, heat off the wiper, mark, feed 100mm, enter the rest (0.1/0.5/1mm steps), result with "Check Again" | - |
| Build Plate | setting: plate thickness in 0.1mm steps (default 5.0mm, the PEI glass plate), stored at once | - |

The manual XY calibration prints
`gcodes/snapmaker_xy_offset_test.gcode` of this repository (linked to
`~/printer_data/gcodes/snapmaker_j1/` by install.sh); the stock
application's XY test lines are made for the larger A400 bed (they
reach Y251).  It is the dual
extruder vernier model "Offset_X_Y_dual_extruder" (remix with + and -
rows, 0.1mm per line), sliced for the J1 in OrcaSlicer with the left
extruder for part 1 (frame) and the right extruder for part 2 (combs).
On each scale the + row has comb teeth 0.1mm closer than the frame and
the - row 0.1mm wider, so the line where both meet tells how far the
right nozzle prints off: line k of the + row +0.1k mm (to the right or
back), of the - row -0.1k mm.  The value corrects the X endstop of the
right carriage (larger for a nozzle printing too far right) and its Y
offset.  The calibration is repeated until both scales show 0 / 0.

The pages of the manual XY calibration: prepare (glass plate), load
filament, test print, read the scales, enter the values, success.  The
prepare and print pages show the slicer thumbnail of the test print
(extracted by Moonraker into `.thumbs`; without one the stock
animation is shown).  The reading page shows two pictures of the model
beside the text, with the meeting lines framed in red
(`klipperscreen/snapmaker_j1/images/xy_scale_example_1.png`: X 0.0 /
Y 0.0, `xy_scale_example_2.png`: X -0.3 / Y -0.2).

The start G-code of the test print has no nozzle flush: it heats the
bed and both nozzles, homes if needed (SNAPMAKER_HOME_IF_NEEDED) and
lets the right extruder print three skirt loops outside the skirt of
the left one (1.5, 2.0 and 2.5mm from it), so the right nozzle is
primed on the first layer; the right nozzle then waits at 140°C until
its first tool change.

The live bar follows the stock HorizontalPrecisionIndicator: the orange
bar (0.08 wide) moves by the bar width per millimetre and is visible
within about +/-0.54mm; beyond that one orange chevron, from 1.5mm two,
point to the side where it is.  Above the bar the stock pictures tell
the direction to turn the wheel: clockwise below -0.04mm,
anticlockwise above +0.04mm, a green tick in between, which also
enables Next.  As on the stock display the right nozzle reading is
inverted (the bed leveling shows the measured difference itself); the
main controller firmware reports the trigger height in the same sense
as `height_difference` (Z+ away from the nozzle).
Two stock defects are not reproduced: the manual Z workflow uses a
command the main controller firmware does not implement, and the manual
bed workflow lifts the nozzle to 15mm at every point; both workflows
keep the calibrated height here.

The pages follow the look of the stock display (`style.py`): its
palette, the card gradients, the orange primary and outlined secondary
buttons, the section list with the white indicator and the dp sizes of
the j1 layouts, scaled from the 432dp stock page height to the
KlipperScreen content area.  The style applies to the calibration
panel independent of the KlipperScreen theme; animations are scaled to
the stock picture size.

### KlipperScreen theme

`klipperscreen/snapmaker_j1/theme` is a KlipperScreen theme
(`snapmaker-j1`) with the same palette for all other panels: page and
card colors, rounded card tiles, the orange gradient for the chosen
option, orange outlines for selected items, the stock switches,
sliders and progress bars, dialogs with colored choices, toasts with a
colored edge, J1 graph colors and the Roboto font (install the
`fonts-roboto` package on the display module).  The icons are the
KlipperScreen material-dark set recolored to the J1 grey levels by
`theme/make_icons.py`.  KlipperScreen draws the print progress ring
in fixed colors; with this theme the add-on draws it as the stock
track with the orange gradient.  The install script links the theme
to `KlipperScreen/styles/snapmaker-j1` and selects it in
KlipperScreen.conf; another theme can still be chosen in the
KlipperScreen settings.

The menu of the J1 comes from `snapmaker_j1/snapmaker_j1.conf`, which
the install script includes from KlipperScreen.conf: the calibration
entry, and the generic Bed Level, Bed Mesh, Z Calibrate and Input
Shaper panels hidden (the J1 calibration menu covers them; the J1 has
no accelerometer).  The same include sets screen blanking to 15 minutes
both while idle and while printing, matching the stock J1 screen saver
delay (KlipperScreen stores the value in KlipperScreen.conf on its first
start; "More → Light" changes it).  Under Wayland KlipperScreen
only shows a black page, so the add-on also switches the backlight off
(`bl_power` of `/sys/class/backlight`, writable for the group `video`
on KlipperSnapmakerJ1-os) and on again when a touch closes the screen
saver; the touch screen stays active.  Panels that call `show_all()` while
the screen saver shows (the print status at every tool change) would
bring the hidden pages back on top of it; the add-on hides them again,
and switches the backlight on when KlipperScreen starts.  The stock firmware instead
dimmed the screen to 10% and showed print status.

"More → Light" (also in the print menu) replaces the generic Pins panel:
the case light in four steps (off, low 2%, medium 50%, max), dimmed to a
chosen step after a time without touch on the display and back to its
step at the next touch (during a print with values of its own,
`light_dim_delay_printing` and `light_dim_level_printing`, -1 for the
same as without a print; the add-on checks every 5 s whether a print
started or ended, which counts as a touch; with the same time as the
screen blanking the light dims when KlipperScreen shows its screen
saver instead of by a timer of its own, so both go dark together), and
the display settings of KlipperScreen
(screen power off times, wake delay, DPMS), which the add-on removes
from the KlipperScreen settings.  While Klipper is busy (heating,
homing) the slider keeps the new step with a busy indicator and the
step is sent until Klipper takes it.  The chosen step is stored as
`snap_j1_case_light` (save_variables) and set again when Klipper
starts; a light dimmed before a Klipper restart is dimmed again a few
seconds after Klipper is ready.  The dim settings are stored in
`~/.config/snapmaker_j1/klipperscreen.json`.

The add-on hides the shutdown button of the action
bar (the J1 is switched off with its power switch; the emergency stop
still shows while printing) and names the nozzles "Left Nozzle" and
"Right Nozzle".  It orders the main menu and More (`MENU_ORDER`;
KlipperScreen itself shows the entries in the order of its config
sections) and joins the WLAN panel and the network name in a Network
submenu.  "More → Network → Network Name" sets the host name the
printer announces as `<name>.local` (NetworkManager and avahi on the
D-Bus, allowed for the group `netdev`), so several printers in one
network get their own addresses.  The home page (`service.py`)
replaces KlipperScreen's main menu: the add-on returns it when
KlipperScreen loads the panel `main_menu` (also under its former name
`snapmaker_service`).  Three parts of fixed width (heaters, filament,
controls) and below them Print, Move and Calibration; a gear button in
the action bar (home page only) opens the More menu, which gets
Temperature and Extrude (`snapmaker_j1.conf`), and the title bar of
the home page hides its heaters and empties its title (WLAN and clock
stay on the right).  The page sets heater
targets with `SET_HEATER_TEMPERATURE`, which does not block Klipper as
`M109` does; the targets it shows are kept in the add-on settings
(`service_targets`); the nozzle diameter comes from `nozzle_diameter`
of the extruder sections.  Motors Off sends `M18` after the
confirmation of KlipperScreen's move page; Light opens the light page.
Load and Unload are enabled 5°C below the target and call the load
macros with `SERVICE=1`; `SNAPMAKER_NOZZLE_SERVICE` moves both nozzles
75mm in from their endstops (`SNAPMAKER_CAL_CLEAN_POSITION DISTANCE=`)
with the bed at least 100mm below, `SNAPMAKER_DISTRIBUTE_GREASE` moves
both carriages (26mm from the parked one, above the 24mm safe distance),
Y and Z (to 10mm above the plate, Z offset kept) once over their
travel.  A WLAN symbol left of the clock in
the title bar (`wifi.py`) shows the signal strength of the connection
(NetworkManager through KlipperScreen's `sdbus_nm`, read every 5 s;
the levels of the WLAN panel, drawn from the parts of the theme symbol
with the bars without signal in grey); a tap shows the network, the
signal, the IP address and the web interface address, with a button
to the WLAN panel.  Wi-Fi power saving is off
(`/etc/NetworkManager/conf.d/90-snapmaker-j1-wifi-powersave.conf`,
`wifi.powersave = 2`): with it the chip held packets back, pings
varied from 3 to 111ms and Mainsail lost its connection during
prints (3 to 21ms without).  The OS image has the file; on older
systems the add-on writes it once with sudo
(`scripts/snapmaker_j1_wifi.sh`) and switches power saving off at
once.  A USB camera streams to Mainsail (`webcam.py`,
`scripts/snapmaker_j1_webcam.sh`): ustreamer on 127.0.0.1:8080 (MJPEG
1280x720 at 15 fps, passed through without encoding; cameras without
MJPEG are not streamed, as encoding their frames took 75% of one core;
the format is read with VIDIOC_ENUM_FMT before ustreamer starts, which
would retry a refused format forever), started by a udev rule for a USB `/dev/video0` through the
unit `snapmaker-j1-webcam` and stopped when the camera is unplugged;
nginx serves it at `/webcam/` (an include line in the Mainsail site and
`/etc/nginx/snapmaker_j1/webcam.conf`).  The add-on runs the script
with sudo at every start (it only writes what changed); when a camera
is plugged in without ustreamer, it asks once per start to install it
(apt, as the systemd unit `snapmaker-j1-webcam-install`).  It adds the
camera to Moonraker's webcams (`server.webcams.post_item`, shown by
Mainsail) when none uses the stream yet, so changes made in Mainsail
are kept, and disables it while the stream does not run (camera
unplugged or refused) (Mainsail then
hides it; checked every 10 s).  Mainsail shows it as `mjpegstreamer`:
ustreamer slows down to one frame per second without stream clients,
which the snapshots of the adaptive mode are not.  KlipperScreen's camera page (needs mpv) is not offered.
Images of KlipperSnapmakerJ1-os built from now on include ustreamer and the
include line.  The way back to the stock firmware
is a small button at the end of "More → System"
(`scripts/snapmaker_j1_stock.py`).  "More → Clock" sets the time zone (region,
then city; systemd-timedated, which KlipperSnapmakerJ1-os allows for the
group `netdev`), shows whether the time is synchronized and switches the
clock in the title bar on or off (stored in
`~/.config/snapmaker_j1/klipperscreen.json`, as KlipperScreen drops
unknown options from its own configuration).  The
time itself comes from the network: the display module has no battery
backed clock, so a time set by hand would be lost at the next power off.  The printer config names the other devices for the
screen (`left_part_fan`, `right_part_fan`, `left_hotend_fan`,
`right_hotend_fan`, `case_light`, shown as "Left Part Fan" and so on);
the main board power switches and the electronics fan start with an
underscore (`_heater_power`, `_bed_power`, `_motor_power`,
`_screen_power`, `_board_fan`), which hides them in KlipperScreen,
Mainsail and Fluidd.

Installation (on the display module):
```
./install.sh --images ~/Animations
```
This links `klipperscreen/snapmaker_j1` as a KlipperScreen
add-on, enables add-ons, adds the "Calibration" main menu entry and
links the test prints of this repository (`gcodes/`: calibration check,
vibration test, manual XY calibration) into
`~/printer_data/gcodes/snapmaker_j1/`.  The pictures and animations of
the stock display application come with the add-on
(`klipperscreen/snapmaker_j1/images`, next to the example pictures of
the manual XY calibration).  `scripts/snapmaker_j1_extract_assets.py`
took the pictures and the calibration check and vibration test prints
from the display application (`/data/app/com.snapmaker.j1-*/base.apk`
on the userdata partition) and renews them from another version.
Pictures given with `--images` are copied to
`~/printer_data/config/snapmaker_j1/images` and take precedence over
the add-on's.  The stock firmware
clamps moves to its travel limits, and the calibration check parks the
carriages just beyond them (X-14, X340) and wipes at Y-0.5; Klipper
rejects such moves, so the script clamps travel moves (without
extrusion) of the test prints to the J1 limits.  The `G28` lines of
their start G-code become `SNAPMAKER_HOME_IF_NEEDED`, which homes only
when not all axes are homed, as the stock firmware does at the start of
a print (the end G-code still homes to park the carriages; the
calibration menu has homed the printer already).  Their temperature
commands become `_SNAPMAKER_CAL_TEMP CMD= T= S=`: the files are sliced
for PLA, and `SNAPMAKER_CAL_MATERIAL MATERIAL=PLA|PETG|ABS` (the
calibration page passes `CAL_MATERIAL=` to `SDCARD_PRINT_FILE`; every
other print resets it to PLA) raises the nozzle temperatures by
0, 30 or 40 °C and sets the bed to the material's temperature (PLA
keeps the file's values).  `NOZZLE=` and `BED=` (`CAL_NOZZLE=`,
`CAL_BED=` of `SDCARD_PRINT_FILE`) set the temperatures by hand: the
nozzle temperatures rise by `NOZZLE` - 210 (PLA as sliced).  The manual
XY test print was converted the same way.

### Commands

The same workflows are available as macros without the touch screen:
`SNAPMAKER_CALIBRATE_Z [POINT=]`, `SNAPMAKER_BED_LEVEL`,
`SNAPMAKER_CALIBRATE_NOZZLE_HEIGHT` and `SNAPMAKER_CALIBRATE_XY`.  The
individual steps are `SNAPMAKER_CAL_BEGIN`, `SNAPMAKER_CAL_HEAT
[WAIT=1]`, `SNAPMAKER_CAL_CLEAN_POSITION`, `SNAPMAKER_CAL_MOVE POINT=
[TOOL=] [Z=] [KEEP_Z=1]`, `SNAPMAKER_CAL_JOG DISTANCE=`,
`SNAPMAKER_CAL_DATUM POINT= [ORIGIN=0]`, `SNAPMAKER_CAL_HEIGHT POINT=
TOOL=`, `SNAPMAKER_CAL_SET_ORIGIN`, `SNAPMAKER_CAL_XY`,
`SNAPMAKER_CAL_NOZZLE_OFFSET X_ADJUST= Y_ADJUST=` (how far the right
nozzle prints off, positive to the right/back) and
`SNAPMAKER_CAL_END SAVE=0|1`.  Points 0-5 are the stock calibration
points (bed center, rear center, front left, front right, rear left,
rear right).  The bed center offset measured by the XY calibration
(where the left nozzle finds the calibration feature) shifts the whole X
and Y frame: the endstops and travel ranges of both carriages and of Y
move by it, so nominal coordinates (calibration points, slicer files,
macros) land on the same place of every bed.  A new XY calibration
measures in the shifted frame and adds what remains; the stored
`snap_j1_t1_endstop` is without the shift.  The shift takes up to
`max_center_offset` from one end of an axis (with a negative Y offset,
Y 0 lies before the endstop).  A G-code move inside the configured range
that only the shift put out of reach goes to the nearest reachable
position instead of failing (a G-code move transform, like the bed
mesh); moves outside the configured range still fail.

`SNAPMAKER_CAL_DATUM` also sets the Z origin (bed reference plus plate
thickness) unless `ORIGIN=0` is given; like the stock firmware, the bed
leveling stores it and the nozzle height calibration does not.
During a calibration session the Z range reaches 10mm below
position_min, so the touches find the bed even when a stored Z origin
is several millimetres wrong (eg after a manual Z calibration with a
mismeasured card); the normal range returns when the session ends.
A Z touch still ends 3mm below the expected bare bed (the measured
reference, else the Z origin minus the plate thickness) and reports no
nozzle contact there, so a nozzle whose sensor misses the bed (eg a
coated nozzle) is not pushed further against it.
Repeated `SNAPMAKER_CAL_HEIGHT` calls at the same point work like the
stock live measurement: the first touch is fast and StallGuard guarded,
the next ones are slow and only as long as the last change requires; a
bed that was lowered beyond that or raised into the nozzle is found
again with a fast touch.

`SNAPMAKER_SET_PLATE_THICKNESS THICKNESS=` (0-10mm, default 5.0, the
PEI glass plate) shifts the Z origin when a build plate of another
thickness is used; the calibrations measure the bare bed and put Z 0
this much above it.  The thickness (`snap_j1_plate_thickness`, default
`plate_thickness` of `[snapmaker_j1_probe]`) and the shifted Z origin
are stored together, so they cannot get out of step.
`SNAPMAKER_SET_VIBRATION_FREQ AXIS= FREQ=` stores an input shaper
frequency.

`PID_CALIBRATE HEATER= TARGET=` is replaced by the J1 module: it measures
as Klipper's (the same classic Ziegler-Nichols rule as the stock
firmware's autotune, which tunes the nozzles at 235C and not the bed),
moves the nozzles 50mm off their parking wipers first
(`SNAPMAKER_PID_PREPARE`, homing X if needed; a parked nozzle loses
heat into its silicone wiper, which falsifies the result), applies the
result at once and stores it as `snap_j1_pid_<heater>`,
which overrides the PID values of `printer.cfg` when Klipper starts.
The Klipper endpoint `snapmaker_j1/pid_abort` (Moonraker:
`POST /printer/snapmaker_j1/pid_abort`) stops a running autotune and
keeps the previous values.  `SNAPMAKER_PID_RESET HEATER=` uses the
values of `printer.cfg` again.  The status of `snapmaker_j1` reports
`pid` (the heater being tuned, its progress, the gains in use, the
defaults and the heaters with stored values).

The extruder calibration of the calibration menu moves the nozzles off
their wipers and heats the nozzle (`SNAPMAKER_CAL_EXTRUDER_HEAT TOOL=
NOZZLE=`, the temperature of the start page),
feeds 100mm at 2mm/s (`SNAPMAKER_CAL_EXTRUDE TOOL=`, only the extruder
motor, no tool change or homing) and passes the filament left of the
120mm mark to `SNAPMAKER_EXTRUDER_CALIBRATE EXTRUDER= REMAINING=`: new
`rotation_distance` = current × (120 − rest) / 100, refused when more
than 10% off, applied at once and stored as
`snap_j1_rotation_distance_<extruder>`, which overrides `printer.cfg`
when Klipper starts.  `SNAPMAKER_EXTRUDER_RESET EXTRUDER=` uses the
value of `printer.cfg` again.  The status of `snapmaker_j1` reports
`rotation_distance` (values in use, defaults, extruders with stored
values).

## G-code compatibility

The macros accept the Snapmaker and Marlin commands found in J1 slicer
profiles and the display's calibration prints: `T0`/`T1`, `M104`/`M109`
with `T`, `M190 R`, `M106`/`M107` with `P`, `M201`, `M203`, `M204`
(limited by the noise mode), `M205 V`, `M355`, `M412`, `M593`, `M600`, `M605
S0-S4`, `M900`, `M906` (with `I1` for X2), `M1999`, `M2000 S111/S113/
S200/S6/S7` and `G1029` (reports the replacement commands).

## Open items

Verified on a J1 (board revision 2): clock (120 MHz) and UART to the
display module, firmware update through the factory bootloader, homing of
all axes, bed and both hotend heaters, PT100 readings, hotend and part
fans, chamber light, the TMC2209 UART multiplexer (each of the six drivers
addressed separately), noise modes, the nozzle diameter dialog, Klipper
host on the display module with touch screen and WLAN
([KlipperSnapmakerJ1-os](https://github.com/Nimrasol/KlipperSnapmakerJ1-os)).
Still to be validated on the printer: the filament sensor thresholds,
the calibrations end to end and the mains failure hold-up time of the
display module.
