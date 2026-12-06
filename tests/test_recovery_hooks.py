# Tests of _install_recovery_hooks in klippy/extras/snapmaker_j1.py (the
# systemd drop-ins that recreate the J1 files after a hard recovery)
import importlib.util
import io
import os
import sys
import types
import unittest
from unittest import mock

EXTRAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                      "klippy", "extras")
_pkg = types.ModuleType("j1hooks")
_pkg.__path__ = [EXTRAS]
sys.modules["j1hooks"] = _pkg
for name in ("heaters", "pid_calibrate"):
    sys.modules["j1hooks." + name] = types.ModuleType(name)
sys.modules["j1hooks.heaters"].ControlPID = object
_spec = importlib.util.spec_from_file_location(
    "j1hooks.snapmaker_j1", os.path.join(EXTRAS, "snapmaker_j1.py"))
j1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(j1)

SCRIPT = b"/home/pi/KlipperSnapmakerJ1/scripts/snapmaker_j1_links.sh"
TEMPLATE = "/home/pi/KlipperSnapmakerJ1/scripts/30-j1-links.conf"
DEST = "/etc/systemd/system/%s.service.d/30-j1-links.conf"
USB = "/home/pi/KlipperSnapmakerJ1/scripts/90-j1-usb.rules"
USB_DEST = "/etc/udev/rules.d/90-j1-usb.rules"
WIFI = "/home/pi/KlipperSnapmakerJ1/scripts/90-snapmaker-j1-wifi-powersave.conf"
WIFI_DEST = "/etc/NetworkManager/conf.d/90-snapmaker-j1-wifi-powersave.conf"


def install(dests, loaded, usb=None, wifi=b"wifi"):
    """Run the installer with the drop-ins in dests (unit -> content), the
    units whose drop-in systemd has loaded and the installed USB rule and
    Wi-Fi file (None: not installed; False: the repo has none); returns the
    sudo calls"""
    files = {"/etc/klipper-os-release": b"", TEMPLATE: b"rule"}
    files.update({DEST % unit: data for unit, data in dests.items()})
    if usb is not False:
        files[USB] = b"usb"
    if usb:
        files[USB_DEST] = usb
    if wifi is not False:
        files[WIFI] = b"wifi"
    if wifi:
        files[WIFI_DEST] = wifi
    def show(cmd, timeout):
        return b"ExecStartPre=" + (SCRIPT if cmd[-1][:-8] in loaded else b"")
    run = mock.Mock()
    with mock.patch.object(j1.os.path, "isfile", lambda p: p in files), \
            mock.patch.object(j1, "open", lambda p, m: io.BytesIO(files[p]),
                              create=True), \
            mock.patch.object(j1.subprocess, "check_output", show), \
            mock.patch.object(j1.subprocess, "run", run):
        j1._install_recovery_hooks()
    return [c.args[0][2:] for c in run.call_args_list]


class RecoveryHooks(unittest.TestCase):
    def test_loaded_rules_need_nothing(self):
        self.assertEqual(install({"klipper": b"rule", "KlipperScreen": b"rule"},
                                 {"klipper", "KlipperScreen"}, b"usb"), [])

    def test_missing_or_old_usb_rule_is_installed(self):
        done = {"klipper": b"rule", "KlipperScreen": b"rule"}
        for usb in (None, b"old"):
            self.assertEqual(install(done, set(done), usb),
                             [["install", "-D", "-m", "644", USB, USB_DEST]])

    def test_missing_or_old_wifi_file_is_installed(self):
        done = {"klipper": b"rule", "KlipperScreen": b"rule"}
        for wifi in (None, b"old"):
            self.assertEqual(install(done, set(done), b"usb", wifi),
                             [["install", "-D", "-m", "644", WIFI, WIFI_DEST]])

    def test_rule_on_disk_but_not_loaded_is_reloaded(self):
        # A daemon-reload that failed after the files were written
        self.assertEqual(install({"klipper": b"rule", "KlipperScreen": b"rule"},
                                 {"klipper"}, b"usb"),
                         [["systemctl", "daemon-reload"]])

    def test_missing_or_old_rule_is_installed_once_reloaded(self):
        calls = install({"KlipperScreen": b"old"}, set(), False)
        self.assertEqual([c[0] for c in calls],
                         ["install", "install", "systemctl"])


if __name__ == "__main__":
    unittest.main()
