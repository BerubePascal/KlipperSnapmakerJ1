# Tests of the XY frame shift of klippy/extras/snapmaker_j1_probe.py (the
# bed center offset of the XY calibration moves the X and Y frame)
import types
import unittest

from test_z_origin import j1probe


class Rail:
    def __init__(self, name, endstop, low, high):
        self.name = name
        self.position_endstop = endstop
        self.position_min, self.position_max = low, high
    def get_name(self):
        return self.name
    def get_range(self):
        return self.position_min, self.position_max
    def get_homing_info(self):
        return types.SimpleNamespace(position_endstop=self.position_endstop)


class Printer:
    def __init__(self, variables):
        x = Rail("stepper_x", -13., -13., 324.)
        t1 = Rail("dual_carriage", 337., 0., 337.)
        y = Rail("stepper_y", 0., 0., 202.)
        self.kin = types.SimpleNamespace(
            rails=[x, y], axes_min=(-13., 0., -5.), axes_max=(324., 202., 205.))
        self.dc = types.SimpleNamespace(dc_rails={
            "stepper_x": types.SimpleNamespace(rail=x),
            "dual_carriage": types.SimpleNamespace(rail=t1)})
        self.svv = types.SimpleNamespace(allVariables=dict(variables))
        self.scripts = []
    def lookup_object(self, name, default=None):
        return {"toolhead": self, "dual_carriage": self.dc,
                "save_variables": self.svv, "gcode": self}.get(name, default)
    def get_kinematics(self):
        return self.kin
    def get_reactor(self):
        return types.SimpleNamespace(monotonic=lambda: 0.)
    def get_status(self, eventtime):
        return {"homed_axes": "xyz"}
    def run_script_from_command(self, script):
        self.scripts.append(script)


def make_probe(variables):
    p = object.__new__(j1probe.SnapmakerJ1Probe)
    p.printer = Printer(variables)
    p.max_center_offset = 5.
    p.frame_shift = [0., 0.]
    p.points = [(162., 101.)]
    p.plate_thickness_setting = 5.
    return p


class FrameShift(unittest.TestCase):
    def test_load_shifts_both_carriages_and_y(self):
        p = make_probe({"snap_j1_bed_center_offset": [1.5, 0.8],
                        "snap_j1_t1_endstop": 336.})
        p._load_calibration()
        x, y = p.printer.kin.rails
        t1 = p.printer.dc.dc_rails["dual_carriage"].rail
        self.assertAlmostEqual(x.position_endstop, -14.5)
        self.assertAlmostEqual(x.position_max, 322.5)
        self.assertAlmostEqual(y.position_min, -0.8)
        self.assertAlmostEqual(t1.position_endstop, 334.5)
        self.assertAlmostEqual(p.printer.kin.axes_max[1], 201.2)
        self.assertAlmostEqual(p.printer.kin.axes_max[2], 205.)
        # Stored and read back without the shift
        self.assertAlmostEqual(p._t1_endstop(), 336.)

    def test_implausible_offset_is_ignored(self):
        p = make_probe({"snap_j1_bed_center_offset": [6., 0.]})
        p._load_calibration()
        self.assertEqual(p.frame_shift, [0., 0.])

    def test_new_calibration_adds_the_rest(self):
        # T0 finds the center 0.2 mm right of nominal in the shifted frame,
        # T1 0.3 mm right of T0
        p = make_probe({"snap_j1_bed_center_offset": [1.5, 0.8],
                        "snap_j1_t1_endstop": 336.})
        p._load_calibration()
        p.cal_active = True
        p.pending_z = p.pending_t1 = None
        centers = iter([(162.2, 101.), (162.5, 101.)])
        p._check_session = lambda: None
        p._probe_xy_center = lambda gcmd, tool: next(centers)
        p._select_carriage = lambda index: None
        p.max_t1_offset = 5.
        gcmd = types.SimpleNamespace(
            get_int=lambda name, default=0: default,
            get_command=lambda: "SNAPMAKER_CAL_XY",
            get_commandline=lambda: "", get_command_parameters=lambda: {},
            respond_info=lambda msg: None)
        p.printer.create_gcode_command = lambda *args: gcmd
        p.plate_thickness = 0.
        p.cmd_SNAPMAKER_CAL_XY(gcmd)
        self.assertAlmostEqual(p.pending_center[0], 1.7)
        self.assertAlmostEqual(p.pending_t1[0], 335.7)
        p._reset_calibration = lambda: None
        p._set_power = lambda on: None
        p._save_variable = lambda name, value: p.printer.scripts.append(
            "%s=%s" % (name, value))
        gcmd.get_int = lambda name, default=0: 1
        p.cmd_SNAPMAKER_CAL_FINISH(gcmd)
        t1 = p.printer.dc.dc_rails["dual_carriage"].rail
        self.assertAlmostEqual(p.frame_shift[0], 1.7)
        self.assertAlmostEqual(t1.position_endstop, 335.7 - 1.7)
        self.assertIn("snap_j1_t1_endstop=335.7000", p.printer.scripts)
        self.assertEqual(p.printer.scripts[-1], "G28 X Y")


class Clamp(unittest.TestCase):
    def moved(self, shift, target):
        sent = []
        nxt = types.SimpleNamespace(move=lambda pos, speed: sent.append(pos))
        # Y frame shifted by shift: the reachable range is 0..202 - shift
        kin = types.SimpleNamespace(limits=[(-13., 324.), (-shift, 202. - shift),
                                            (0., 200.)])
        probe = types.SimpleNamespace(frame_shift=[0., shift])
        j1probe.FrameClamp(probe, kin, nxt).move([10., target, 5., 0.], 50.)
        return sent[0][1]

    def test_y0_with_a_negative_shift_goes_to_the_limit(self):
        self.assertAlmostEqual(self.moved(-1.11, 0.), 1.11)

    def test_y_max_with_a_positive_shift_goes_to_the_limit(self):
        self.assertAlmostEqual(self.moved(0.8, 202.), 201.2)

    def test_reachable_and_far_out_moves_stay(self):
        self.assertEqual(self.moved(-1.11, 50.), 50.)
        # Outside the configured range: still an error later
        self.assertEqual(self.moved(-1.11, -0.5), -0.5)
        self.assertEqual(self.moved(0.8, -0.5), -0.5)


if __name__ == "__main__":
    unittest.main()
