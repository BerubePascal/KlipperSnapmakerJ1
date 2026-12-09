# Tests of the extruder calibration in klippy/extras/snapmaker_j1.py
# (rotation_distance from the filament left of the 120 mm mark)
import importlib.util
import os
import sys
import types
import unittest
from unittest import mock

EXTRAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                      "klippy", "extras")
_pkg = types.ModuleType("j1rot")
_pkg.__path__ = [EXTRAS]
sys.modules["j1rot"] = _pkg
for name in ("heaters", "pid_calibrate"):
    sys.modules["j1rot." + name] = types.ModuleType(name)
sys.modules["j1rot.heaters"].ControlPID = object
_spec = importlib.util.spec_from_file_location(
    "j1rot.snapmaker_j1", os.path.join(EXTRAS, "snapmaker_j1.py"))
j1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(j1)


class Stepper:
    def __init__(self, value):
        self.value = value
    def set_rotation_distance(self, value):
        self.value = value
    def get_rotation_distance(self):
        return self.value, 200


class Printer:
    def __init__(self, variables, settings):
        self.objects = {
            'save_variables': types.SimpleNamespace(allVariables=variables),
            'configfile': types.SimpleNamespace(
                get_status=lambda t: {'settings': settings})}
        for name, section in settings.items():
            self.objects[name] = types.SimpleNamespace(
                extruder_stepper=types.SimpleNamespace(
                    stepper=Stepper(section['rotation_distance'])))
        self.objects['print_stats'] = types.SimpleNamespace(
            get_status=lambda t: {'state': 'standby'})
        self.objects['toolhead'] = types.SimpleNamespace(
            flush_step_generation=lambda: None)
    def lookup_object(self, name, default=None):
        return self.objects.get(name, default)


def load(variables, settings):
    j = j1.SnapmakerJ1.__new__(j1.SnapmakerJ1)
    j.printer = Printer(variables, settings)
    j.reactor = types.SimpleNamespace(monotonic=lambda: 0.)
    j.rotation_defaults = {}
    j.rotation_stored = set()
    j._load_rotation_distances()
    j.scripts = []
    j.gcode = types.SimpleNamespace(run_script_from_command=j.scripts.append)
    return j


class GCmd:
    def __init__(self, **params):
        self.params = params
        self.messages = []
    def get(self, name, default=None):
        return self.params.get(name, default)
    def get_float(self, name, default=None):
        return float(self.params.get(name, default))
    def respond_info(self, msg):
        self.messages.append(msg)
    def error(self, msg):
        return Exception(msg)


class Calculation(unittest.TestCase):
    def test_exact_feed_keeps_the_value(self):
        self.assertAlmostEqual(j1.calc_rotation_distance(23.091, 20.), 23.091)

    def test_less_fed_gives_a_smaller_value(self):
        # 97 mm fed of 100: the extruder must turn more per mm
        self.assertAlmostEqual(j1.calc_rotation_distance(23.091, 23.),
                               23.091 * .97)

    def test_more_than_ten_percent_off_is_refused(self):
        for remaining in (9.9, 30.1, 120.):
            with self.assertRaises(ValueError):
                j1.calc_rotation_distance(23.091, remaining)


class Loading(unittest.TestCase):
    SETTINGS = {'extruder': {'rotation_distance': 23.091},
                'extruder1': {'rotation_distance': 22.5}}

    def test_stored_value_overrides_printer_cfg(self):
        j = load({'snap_j1_rotation_distance_extruder1': 22.283},
                 self.SETTINGS)
        status = j._rotation_status()
        self.assertEqual(status['values'],
                         {'extruder': 23.091, 'extruder1': 22.283})
        # The printer.cfg value (also an override there) stays the default
        self.assertEqual(status['defaults']['extruder1'], 22.5)
        self.assertEqual(status['stored'], ['extruder1'])

    def test_nothing_stored_keeps_printer_cfg(self):
        j = load({}, self.SETTINGS)
        self.assertEqual(j._rotation_status()['values']['extruder'], 23.091)
        self.assertEqual(j._rotation_status()['stored'], [])


class Commands(unittest.TestCase):
    SETTINGS = Loading.SETTINGS

    @mock.patch.object(j1.os, "sync", lambda: None)
    def test_calibrate_applies_and_stores(self):
        j = load({}, self.SETTINGS)
        j.cmd_SNAPMAKER_EXTRUDER_CALIBRATE(GCmd(EXTRUDER='extruder',
                                                REMAINING='23'))
        self.assertAlmostEqual(j._rotation_status()['values']['extruder'],
                               22.3983)
        self.assertEqual(j.scripts, [
            "SAVE_VARIABLE VARIABLE=snap_j1_rotation_distance_extruder"
            " VALUE=22.3983"])

    @mock.patch.object(j1.os, "sync", lambda: None)
    def test_reset_returns_to_printer_cfg(self):
        j = load({'snap_j1_rotation_distance_extruder': 22.3983},
                 self.SETTINGS)
        j.cmd_SNAPMAKER_EXTRUDER_RESET(GCmd(EXTRUDER='extruder'))
        status = j._rotation_status()
        self.assertEqual(status['values']['extruder'], 23.091)
        self.assertEqual(status['stored'], [])
        self.assertEqual(j.scripts, [
            "SAVE_VARIABLE VARIABLE=snap_j1_rotation_distance_extruder"
            " VALUE=None"])


if __name__ == "__main__":
    unittest.main()
