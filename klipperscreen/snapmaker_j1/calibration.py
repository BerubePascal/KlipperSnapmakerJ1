# Snapmaker J1 calibration menu for KlipperScreen
#
# Copyright (C) 2026  Nimrasol
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

from ks_includes.screen_panel import ScreenPanel

from . import chooser
from . import flows as F
from . import style as S

IMAGE_DIRS = ["~/printer_data/config/snapmaker_j1/images",
              os.path.join(os.path.dirname(__file__), "images")]
IMAGE_EXTS = ("gif", "png", "webp")
GCODES = "~/printer_data/gcodes"
# Height indicator of the stock display (HorizontalPrecisionIndicator):
# the bar moves by the indicator width per millimetre, so it is visible
# within about +/-0.54mm; further out a chevron points to the bar
INDICATOR_LIMIT = 2.5
INDICATOR_VALID = 0.08
INDICATOR_VISUAL = 1.
JOG_STEPS = [-1., -.1, -.05, .05, .1, 1.]
# Extruder calibration: filament left above the toolhead (mm), its
# buttons and range (the printer refuses results more than 10 % off)
FEED_START = 20.
FEED_STEPS = [-1., -.5, -.1, .1, .5, 1.]
FEED_MAX = 40.
# Heaters a heating step waits for unless it names its own
HEAT_HEATERS = ("extruder", "extruder1", "heater_bed")
# Lines of the scales of the manual XY test print (mm) and their range
OFFSET_STEP = .1
OFFSET_MAX = 1.
# Size of the pictures of the scales of the manual XY test print (dp)
EXAMPLE_SIZE = 180
# Build plate thickness setting (mm), as SNAPMAKER_SET_PLATE_THICKNESS
PLATE_DEFAULT = 5.
PLATE_MAX = 10.
PLATE_STEP = .1
# Seconds between status queries while a PID autotune runs
PID_POLL = 2


def _find_image(name):
    for d in IMAGE_DIRS:
        for ext in IMAGE_EXTS:
            path = os.path.join(os.path.expanduser(d), "%s.%s" % (name, ext))
            if os.path.exists(path):
                return path
    return None


def _thumbnail(filename):
    # Largest slicer thumbnail of a test print, extracted by Moonraker
    base = os.path.splitext(filename)[0]
    thumbs = os.path.expanduser(os.path.join(GCODES, F.GCODE_DIR, ".thumbs"))
    try:
        names = [n for n in os.listdir(thumbs)
                 if n.startswith(base + "-") and n.endswith(".png")]
    except OSError:
        return None
    def size(name):
        try:
            return int(name[len(base) + 1:-4].split("x")[0])
        except ValueError:
            return 0
    if not names:
        return None
    return os.path.join(thumbs, max(names, key=size))


def _icon(name, size):
    path = _find_image(name)
    if path is None:
        logging.info("Calibration picture %s not found", name)
        return None
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_size(path, size, size)
    except GLib.Error:
        logging.exception("Unable to load %s", path)
        return None


class HeightIndicator(Gtk.Box):
    """Height difference bar with the direction to turn the wheel."""

    # Stock pictures; the text marks are used when they are missing
    STATUS = {"valid": ("icon_tips_success_64x64", "✓"),
              "clockwise": ("icon_calibration_clockwise", "↻"),
              "anticlockwise": ("icon_calibration_anti_clockwise",
                                "↺")}

    def __init__(self, dp):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,
                         spacing=int(12 * dp), hexpand=True)
        self.dp = dp
        self.value = None
        self.icons = {key: _icon(name, int(32 * dp))
                      for key, (name, mark) in self.STATUS.items()}
        size = int(24 * dp)
        self.chevrons = [_icon("pic_slide_indicator_left", size),
                         _icon("pic_slide_indicator_right", size)]
        self.status = Gtk.Image()
        self.status.set_size_request(-1, int(32 * dp))
        self.mark = Gtk.Label()
        self.mark.get_style_context().add_class("snap-value")
        status = Gtk.Box(halign=Gtk.Align.CENTER)
        status.pack_start(self.status, False, False, 0)
        status.pack_start(self.mark, False, False, 0)
        self.pack_start(status, False, False, 0)
        self.bar = Gtk.DrawingArea(hexpand=True)
        self.bar.set_size_request(-1, int(24 * dp))
        self.bar.connect("draw", self._draw)
        self.pack_start(self.bar, False, False, 0)

    def set_value(self, value):
        self.value = max(-INDICATOR_LIMIT, min(INDICATOR_LIMIT, value))
        if abs(self.value) < .5 * INDICATOR_VALID:
            key = "valid"
        elif self.value < -.5 * INDICATOR_VALID:
            key = "clockwise"
        else:
            key = "anticlockwise"
        if self.icons[key] is not None:
            self.status.set_from_pixbuf(self.icons[key])
            self.mark.set_label("")
        else:
            self.status.clear()
            self.mark.set_label(self.STATUS[key][1])
        self.bar.queue_draw()

    def _draw(self, widget, cr):
        import cairo
        dp = self.dp
        w = widget.get_allocated_width()
        mid, y = w / 2., widget.get_allocated_height() / 2.
        stroke = 5 * dp
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(stroke)
        # Track fading out to both ends
        r, g, b = S.rgb(S.CARD_TOP)
        track = cairo.LinearGradient(0, 0, w, 0)
        track.add_color_stop_rgba(0., r, g, b, .2)
        track.add_color_stop_rgba(.5, r, g, b, 1.)
        track.add_color_stop_rgba(1., r, g, b, .2)
        cr.set_source(track)
        cr.move_to(10 * dp, y)
        cr.line_to(w - 10 * dp, y)
        cr.stroke()
        cr.set_source_rgb(*S.rgb(S.EXPLAIN))
        cr.set_line_width(1.5 * dp)
        cr.move_to(mid, y - 11 * dp)
        cr.line_to(mid, y + 11 * dp)
        cr.stroke()
        if self.value is None:
            return
        v = self.value
        cr.set_source_rgb(*S.rgb(S.PRIMARY))
        cr.set_line_width(stroke)
        left = mid + w * (v - .5 * INDICATOR_VALID)
        cr.move_to(left, y)
        cr.line_to(left + w * INDICATOR_VALID, y)
        cr.stroke()
        if abs(v) <= .5 * (INDICATOR_VISUAL + INDICATOR_VALID):
            return
        # Bar out of view: one chevron, two when far out
        side = 1 if v > 0 else 0
        x = w - 14 * dp if side else 14 * dp
        far = abs(v) >= INDICATOR_LIMIT - 1.
        for offset in ((-5 * dp, 5 * dp) if far else (0,)):
            self._chevron(cr, side, x + offset, y)

    def _chevron(self, cr, side, x, y):
        pixbuf = self.chevrons[side]
        if pixbuf is not None:
            Gdk.cairo_set_source_pixbuf(
                cr, pixbuf, x - pixbuf.get_width() / 2.,
                y - pixbuf.get_height() / 2.)
            cr.paint()
            return
        d = 6 * self.dp * (1 if side else -1)
        cr.set_source_rgb(*S.rgb(S.PRIMARY))
        cr.set_line_width(2.5 * self.dp)
        cr.move_to(x - d / 2., y - abs(d))
        cr.line_to(x + d / 2., y)
        cr.line_to(x - d / 2., y + abs(d))
        cr.stroke()


class AnimatedImage(Gtk.Image):
    """Animation scaled to the size of the stock layout."""

    def __init__(self, animation, width, height):
        super().__init__()
        ratio = min(width / animation.get_width(),
                    height / animation.get_height())
        self.size = (max(1, int(animation.get_width() * ratio)),
                     max(1, int(animation.get_height() * ratio)))
        self.iter = animation.get_iter(None)
        self.timer = None
        self._show_frame()
        self.connect("map", lambda w: self._schedule())
        self.connect("unmap", lambda w: self._stop())

    def _show_frame(self):
        self.set_from_pixbuf(self.iter.get_pixbuf().scale_simple(
            self.size[0], self.size[1], GdkPixbuf.InterpType.BILINEAR))

    def _schedule(self):
        delay = self.iter.get_delay_time()
        if delay >= 0 and self.timer is None:
            self.timer = GLib.timeout_add(max(delay, 20), self._tick)

    def _stop(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None

    def _tick(self):
        self.timer = None
        self.iter.advance(None)
        self._show_frame()
        self._schedule()
        return False


class Panel(ScreenPanel):
    def __init__(self, screen, title):
        title = title or _("Calibration")
        super().__init__(screen, title)
        S.install(screen)
        self.menu_items, self.flows = F.build()
        self.assist = {item["key"]: True for item in self.menu_items}
        self.with_plate = False
        self.selected = 0
        self.flow = None
        self.index = 0
        self.step_widgets = {}
        self.pending = False
        self.live_running = False
        self.choice = None
        # Material of the test prints (kept while the screen runs)
        self.material = F.MATERIALS[0]
        self.temps = list(F.MATERIAL_TEMPS[self.material])
        self.offset = [0., 0.]
        self.step_ready = False
        self.plate_thickness = self.plate_value = PLATE_DEFAULT
        self.pid_heater = F.PID_HEATERS[0][0]
        self.extruder = 'extruder'
        self.feed = FEED_START
        self.pid_timer = None
        self.pid_aborting = False
        self.menu_box = self._build_menu()
        self.content.add(self.menu_box)
        self._select(None, 0)

    # Helpers
    def _dp(self, value):
        return int(round(S.dp(self._screen, value)))

    def _image(self, name, width, height, path=None):
        path = path or _find_image(name)
        try:
            if path is not None and path.endswith(".gif"):
                anim = GdkPixbuf.PixbufAnimation.new_from_file(path)
                if not anim.is_static_image():
                    return AnimatedImage(anim, width, height)
                pixbuf = anim.get_static_image()
            elif path is not None:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
            if path is not None:
                ratio = min(width / pixbuf.get_width(),
                            height / pixbuf.get_height())
                pixbuf = pixbuf.scale_simple(
                    int(pixbuf.get_width() * ratio),
                    int(pixbuf.get_height() * ratio),
                    GdkPixbuf.InterpType.BILINEAR)
                return Gtk.Image.new_from_pixbuf(pixbuf)
            logging.info("Calibration picture %s not found", name)
        except GLib.Error:
            logging.exception("Unable to load %s", path)
        label = Gtk.Label(label="")
        label.set_size_request(width, height)
        return label

    @staticmethod
    def _label(text, style=None, **kwargs):
        # A bounded width makes long texts wrap instead of widening the page
        label = Gtk.Label(label=text, wrap=True, xalign=0, yalign=0,
                          wrap_mode=Pango.WrapMode.WORD_CHAR,
                          width_chars=20, max_width_chars=40, **kwargs)
        if style:
            label.get_style_context().add_class(style)
        return label

    def _body_label(self, text, **kwargs):
        # Body text of the stock pages: 16sp with 6dp extra line spacing
        label = self._label(text, **kwargs)
        if hasattr(Pango, "attr_line_height_new"):  # Pango 1.50 and newer
            attrs = Pango.AttrList()
            attrs.insert(Pango.attr_line_height_new(1.35))
            label.set_attributes(attrs)
        return label

    @staticmethod
    def _styled(widget, *classes):
        ctx = widget.get_style_context()
        for name in classes:
            ctx.add_class(name)
        return widget

    def _button(self, label, kind, small=False):
        button = Gtk.Button(label=label, can_focus=False,
                            valign=Gtk.Align.CENTER)
        self._styled(button, "snap-" + kind)
        if small:
            self._styled(button, "snap-small")
        return button

    def _root(self, child):
        root = Gtk.EventBox(hexpand=True, vexpand=True)
        self._styled(root, "snapj1")
        root.add(child)
        return root

    def _bottom_bar(self):
        # 60dp bar at the bottom of the stock pages
        bar = Gtk.Box(spacing=self._dp(12), hexpand=True)
        self._styled(bar, "snap-card")
        bar.set_size_request(-1, self._dp(60))
        return bar

    def _bar_button(self, button, side):
        # Buttons keep 12dp to the ends of the bottom bar
        getattr(button, "set_margin_" + side)(self._dp(12))
        return button

    def _clear(self):
        for child in self.content.get_children():
            self.content.remove(child)

    def _gcode(self, script, callback=None):
        logging.info("Calibration: %s", script.replace("\n", "; "))
        self.pending = True

        def done(result, method, params, *args):
            self.pending = False
            self._set_ready(self.step_ready)
            if "error" in result:
                message = result["error"].get("message", str(result["error"]))
                self._error(message)
                return
            if callback is not None:
                callback()

        self._screen._ws.api.gcode_script(script, done)

    def _stat(self, obj, field, default=None):
        value = self._printer.get_stat(obj, field)
        return default if value in ({}, None) else value

    # Menu: section list on the left, detail card on the right
    def _build_menu(self):
        box = Gtk.Box(hexpand=True, vexpand=True)
        # hexpand=False keeps the expanding labels from widening the list
        sections = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                           hexpand=False)
        sections.set_size_request(self._dp(140), -1)
        sections.set_margin_top(self._dp(4))
        self.section_buttons = []
        for i, item in enumerate(self.menu_items):
            row = Gtk.Box(spacing=self._dp(6), hexpand=True,
                          halign=Gtk.Align.FILL)
            label = Gtk.Label(label=item["title"], wrap=True, xalign=0,
                              hexpand=True, max_width_chars=12,
                              wrap_mode=Pango.WrapMode.WORD_CHAR)
            row.pack_start(label, True, True, 0)
            indicator = self._styled(Gtk.Box(valign=Gtk.Align.CENTER),
                                     "snap-indicator")
            row.pack_start(indicator, False, False, 0)
            button = Gtk.Button(can_focus=False, halign=Gtk.Align.START)
            button.add(row)
            button.set_size_request(self._dp(128), self._dp(56))
            self._styled(button, "snap-section")
            if item.get("separator"):
                self._styled(button, "snap-separated")
            button.connect("clicked", self._select, i)
            sections.pack_start(button, False, False, 0)
            self.section_buttons.append(button)
        # More entries than the screen height: the list is dragged (no
        # scrollbar: the theme's wide bar would take the space)
        scroll = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            vscrollbar_policy=Gtk.PolicyType.EXTERNAL)
        scroll.add(sections)
        box.pack_start(scroll, False, False, 0)
        self.detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                              hexpand=True, vexpand=True)
        self._styled(self.detail, "snap-card")
        self.detail.set_margin_top(self._dp(8))
        self.detail.set_margin_end(self._dp(16))
        self.detail.set_margin_bottom(self._dp(16))
        box.pack_start(self.detail, True, True, 0)
        return self._root(box)

    def _select(self, widget, index):
        self.selected = index
        for i, button in enumerate(self.section_buttons):
            ctx = button.get_style_context()
            if i == index:
                ctx.add_class("selected")
            else:
                ctx.remove_class("selected")
        self._show_detail()

    def _flow_index(self, item):
        if not item["assist"] or self.assist[item["key"]]:
            return 0
        # Third flow: the manual one on the build plate
        return 2 if len(item["flows"]) > 2 and self.with_plate else 1

    def _show_detail(self):
        for child in self.detail.get_children():
            self.detail.remove(child)
        item = self.menu_items[self.selected]
        i = self._flow_index(item)
        row = Gtk.Box(spacing=self._dp(16), vexpand=True)
        image = self._image(item["images"][i], self._dp(180), self._dp(204))
        image.set_valign(Gtk.Align.START)
        image.set_margin_top(self._dp(16))
        image.set_margin_start(self._dp(16))
        row.pack_start(image, False, False, 0)
        text = self._body_label(item["texts"][i], hexpand=True)
        text.set_margin_top(self._dp(20))
        text.set_margin_end(self._dp(16))
        row.pack_start(text, True, True, 0)
        self.detail.pack_start(row, True, True, 0)
        bottom = self._bottom_bar()
        if item.get("setting") == "pid":
            self._pid_controls(text, bottom)
            self.detail.pack_start(bottom, False, False, 0)
            self.detail.show_all()
            return
        if item.get("setting") == "extruder":
            self._extruder_controls(text, bottom)
            self.detail.pack_start(bottom, False, False, 0)
            self.detail.show_all()
            return
        if item.get("setting") == "plate_thickness":
            self._plate_controls(text, bottom)
            self.detail.pack_start(bottom, False, False, 0)
            self.detail.show_all()
            return
        # ! LOCAL CHANGE (fork): Start opens the bed mesh screen
        if item.get("setting") == "bed_mesh":
            start = self._bar_button(self._button(_("Start"), "primary"),
                                     "end")
            start.connect("clicked", lambda w: self._screen.show_panel(
                "snapmaker_bed_mesh", _("Bed Mesh")))
            bottom.pack_end(start, False, False, 0)
            self.detail.pack_start(bottom, False, False, 0)
            self.detail.show_all()
            return
        if item["assist"]:
            bottom.pack_start(self._toggle(
                _("Assist Mode"), self.assist[item["key"]],
                self._assist_changed, item), False, False, 0)
            if len(item["flows"]) > 2 and not self.assist[item["key"]]:
                bottom.pack_start(self._toggle(
                    _("With Build Plate"), self.with_plate,
                    self._plate_switched), False, False, 0)
        start = self._bar_button(self._button(_("Start"), "primary"), "end")
        start.connect("clicked", self._start)
        bottom.pack_end(start, False, False, 0)
        self.detail.pack_start(bottom, False, False, 0)
        self.detail.show_all()

    # A switch with its label; a tap anywhere on both toggles it, the bare
    # switch is too small a target on the touch screen
    def _toggle(self, label, active, callback, *args):
        switch = Gtk.Switch(active=active, valign=Gtk.Align.CENTER,
                            can_focus=False)
        switch.connect("notify::active", callback, *args)
        box = Gtk.Box(spacing=0)
        box.pack_start(switch, False, False, 0)
        box.pack_start(self._styled(Gtk.Label(label=label), "snap-assist"),
                       False, False, 0)
        box.set_margin_start(self._dp(12))
        box.set_margin_end(self._dp(12))
        events = Gtk.EventBox(above_child=True)
        events.add(box)
        events.connect("button-release-event",
                       lambda w, e: switch.set_active(not switch.get_active()))
        return events

    # Build plate thickness: a setting, no workflow
    def _plate_controls(self, text, bottom):
        minus = self._button("-%.1f" % PLATE_STEP, "secondary", small=True)
        plus = self._button("+%.1f" % PLATE_STEP, "secondary", small=True)
        value = self._styled(Gtk.Label(width_chars=7), "snap-value")
        minus.connect("clicked", self._change_plate, -PLATE_STEP, value)
        plus.connect("clicked", self._change_plate, PLATE_STEP, value)
        bottom.pack_start(self._bar_button(minus, "start"), False, False, 0)
        bottom.pack_start(value, False, False, 0)
        bottom.pack_start(plus, False, False, 0)
        save = self._bar_button(self._button(_("Save"), "primary"), "end")
        save.connect("clicked", self._save_plate)
        bottom.pack_end(save, False, False, 0)
        self.plate_widgets = (value, save)
        self._update_plate()

    def _change_plate(self, widget, delta, label):
        self.plate_value = round(
            min(max(self.plate_value + delta, 0.), PLATE_MAX), 2)
        self._update_plate()

    def _update_plate(self):
        value, save = self.plate_widgets
        value.set_label("%.1f mm" % (self.plate_value,))
        save.set_sensitive(abs(self.plate_value - self.plate_thickness)
                           > .001)

    def _save_plate(self, widget):
        # Stored and applied at once (no restart)
        self._gcode("SNAPMAKER_SET_PLATE_THICKNESS THICKNESS=%.2f"
                    % (self.plate_value,))

    # Extruder calibration: nozzle choice, values, back to printer.cfg
    def _extruder_controls(self, text, bottom):
        nozzles = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
        for name in ('extruder', 'extruder1'):
            nozzles.append(name, F.pid_heater_name(name))
        nozzles.set_active_id(self.extruder)
        nozzles.connect("changed", self._extruder_changed)
        chooser.attach(self._screen, nozzles, _("Extruder Calibration"))
        bottom.pack_start(self._bar_button(nozzles, "start"), False, False, 0)
        reset = self._button(_("Restore Default"), "secondary")
        reset.connect("clicked", self._extruder_reset)
        reset.set_sensitive(False)
        bottom.pack_start(reset, False, False, 0)
        start = self._bar_button(self._button(_("Start"), "primary"), "end")
        start.connect("clicked", self._start)
        bottom.pack_end(start, False, False, 0)
        self.extruder_widgets = (text, reset, text.get_label())
        self._rotation_query(self._extruder_show_values)

    def _extruder_changed(self, combo):
        self.extruder = combo.get_active_id()
        self._rotation_query(self._extruder_show_values)

    def _rotation_query(self, callback):
        def got(result, method, params, *args):
            try:
                rd = result["result"]["status"]["snapmaker_j1"][
                    "rotation_distance"]
            except (KeyError, TypeError):
                return
            callback(rd)

        self._screen._ws.api.query_objects(
            {"snapmaker_j1": ["rotation_distance"]}, got)

    def _rotation_lines(self, rd):
        lines = []
        for name in ('extruder', 'extruder1'):
            if name in rd["values"]:
                lines.append("%s  %.4f  (%s)" % (
                    F.pid_heater_name(name), rd["values"][name],
                    _("calibrated") if name in rd["stored"]
                    else _("default")))
        return lines

    def _extruder_show_values(self, rd):
        if self.flow is not None or self.menu_items[self.selected].get(
                "setting") != "extruder":
            return
        text, reset, intro = self.extruder_widgets
        text.set_label(intro + "\n\n" + _("rotation_distance:") + "\n"
                       + "\n".join(self._rotation_lines(rd)))
        reset.set_sensitive(self.extruder in rd["stored"])

    def _extruder_reset(self, widget):
        widget.set_sensitive(False)
        self._gcode("SNAPMAKER_EXTRUDER_RESET EXTRUDER=%s" % (self.extruder,),
                    lambda: self._rotation_query(self._extruder_show_values))

    # PID autotune: heater choice, stored values, back to the defaults
    def _pid_controls(self, text, bottom):
        heaters = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
        for heater in [h for h, t in F.PID_HEATERS] + list(F.PID_GROUPS):
            heaters.append(heater, F.pid_heater_name(heater))
        heaters.set_active_id(self.pid_heater)
        heaters.connect("changed", self._pid_heater_changed)
        chooser.attach(self._screen, heaters, _("PID Auto Tune"))
        bottom.pack_start(self._bar_button(heaters, "start"), False, False, 0)
        reset = self._button(_("Restore Default"), "secondary")
        reset.connect("clicked", self._pid_reset)
        reset.set_sensitive(False)
        bottom.pack_start(reset, False, False, 0)
        start = self._bar_button(self._button(_("Start"), "primary"), "end")
        start.connect("clicked", self._start)
        bottom.pack_end(start, False, False, 0)
        self.pid_widgets = (text, reset, text.get_label())
        self._pid_query(self._pid_show_values)

    def _pid_heater_changed(self, combo):
        self.pid_heater = combo.get_active_id()
        self._pid_query(self._pid_show_values)

    def _pid_targets(self):
        # The heaters of the choice: one, or a group tuned one by one
        return F.PID_GROUPS.get(self.pid_heater, (self.pid_heater,))

    def _pid_query(self, callback, heater=None):
        heater = heater or self._pid_targets()[0]

        def got(result, method, params, *args):
            try:
                status = result["result"]["status"]
                pid = status["snapmaker_j1"]["pid"]
            except (KeyError, TypeError):
                return
            callback(pid, status)

        self._screen._ws.api.query_objects(
            {"snapmaker_j1": ["pid"],
             heater: ["temperature", "target"]}, got)

    @staticmethod
    def _pid_values(gains):
        return "Kp %.3f   Ki %.3f   Kd %.3f" % tuple(gains)

    def _pid_show_values(self, pid, status):
        if self.flow is not None or self.menu_items[self.selected].get(
                "setting") != "pid":
            return
        text, reset, intro = self.pid_widgets
        lines = [_("PID values (Kp / Ki / Kd):")]
        for heater, temp in F.PID_HEATERS:
            gains = pid["gains"].get(heater)
            if gains is None:
                continue
            origin = (_("tuned") if heater in pid["stored"]
                      else _("default"))
            lines.append("%s  %.2f / %.3f / %.1f  (%s)"
                         % ((F.pid_heater_name(heater),) + tuple(gains)
                            + (origin,)))
        text.set_label(intro + "\n\n" + "\n".join(lines))
        reset.set_sensitive(any(h in pid["stored"]
                                for h in self._pid_targets()))

    def _pid_reset(self, widget):
        widget.set_sensitive(False)
        self._gcode("\n".join("SNAPMAKER_PID_RESET HEATER=%s" % (h,)
                               for h in self._pid_targets()),
                    lambda: self._pid_query(self._pid_show_values))

    def _pid_poll(self):
        step = self.flow[self.index] if self.flow else None
        # Until the autotune has finished and its result is shown
        if step is None or step["kind"] != F.PID or self.step_ready:
            self.pid_timer = None
            return False

        def show(pid, status):
            if "pid_temp" not in self.step_widgets or self.step_ready:
                return
            heater = status.get(step["heater"], {})
            self.step_widgets["pid_temp"].set_label(
                "%.1f / %.0f°C" % (heater.get("temperature", 0.),
                                   heater.get("target", 0.)))
            progress = self.step_widgets["pid_progress"]
            progress.set_fraction(pid["progress"])
            progress.set_text("%d%%" % (pid["progress"] * 100))

        self._pid_query(show, step["heater"])
        return True

    def _pid_done(self):
        step = self.flow[self.index]
        # Stops the progress updates
        self.step_ready = True

        def show(pid, status):
            gains = pid["gains"].get(step["heater"])
            if gains is not None:
                self.step_widgets["text"].set_label(
                    _("The new PID values are applied and stored:") + "\n\n"
                    + self._pid_values(gains))
            self.step_widgets["pid_temp"].hide()
            self.step_widgets["pid_progress"].set_fraction(1.)
            self.step_widgets["pid_progress"].set_text("100%")
            self._set_ready(True)
            # A group goes on with its next heater by itself
            following = self.flow[self.index + 1]
            if following["kind"] == F.PID:
                GLib.timeout_add_seconds(
                    5, lambda: self.flow is not None
                    and self.flow[self.index] is step and self._next(None)
                    and False)

        self._pid_query(show, step["heater"])

    def _assist_changed(self, switch, param, item):
        self.assist[item["key"]] = switch.get_active()
        self._gcode("SAVE_VARIABLE VARIABLE=snap_j1_assist_%s VALUE=%s"
                    % (item["key"], switch.get_active()))
        self._show_detail()

    def _plate_switched(self, switch, param):
        self.with_plate = switch.get_active()
        self._gcode("SAVE_VARIABLE VARIABLE=snap_j1_bed_with_plate VALUE=%s"
                    % (self.with_plate,))
        self._show_detail()

    def deactivate(self):
        # Home leaves the page without back(): no endless touching (and so
        # no idle timeout) while the page is not shown
        self.live_running = False

    def activate(self):
        if (self.flow is not None and self.flow[self.index]["kind"] == F.LIVE
                and not self.live_running):
            self.live_running = True
            # A measurement still running continues the loop when it ends
            if not self.pending:
                self._live_measure()

        # Restore the assist mode choices stored in Klipper and the build
        # plate thickness in use
        def got(result, method, params, *args):
            try:
                status = result["result"]["status"]
                svv = status["save_variables"]["variables"]
            except (KeyError, TypeError):
                return
            thickness = status.get("probe", {}).get("plate_thickness")
            if thickness is not None:
                self.plate_thickness = self.plate_value = thickness
            self.with_plate = bool(svv.get("snap_j1_bed_with_plate", False))
            for key in self.assist:
                self.assist[key] = bool(svv.get("snap_j1_assist_%s" % key,
                                                True))
            if self.flow is None:
                self._show_detail()

        self._screen._ws.api.query_objects(
            {"save_variables": ["variables"], "probe": ["plate_thickness"]},
            got)

    # Workflow
    def _start(self, widget):
        item = self.menu_items[self.selected]
        if item.get("setting") == "pid":
            self.flow = self.flows["pid_" + self.pid_heater]
        elif item.get("setting") == "extruder":
            self.flow = self.flows["extruder_" + self.extruder]
        else:
            self.flow = self.flows[item["flows"][self._flow_index(item)]]
        self.index = 0
        self._show_step()

    def _show_step(self):
        step = self.flow[self.index]
        self._clear()
        self.step_ready = False
        self.step_widgets = {}
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True,
                       vexpand=True)
        self._styled(card, "snap-card", "snap-page-card")
        card.set_margin_top(self._dp(8))
        for side in ("start", "end", "bottom"):
            getattr(card, "set_margin_" + side)(self._dp(16))
        if step["kind"] == F.SUCCESS:
            card.pack_start(self._success_body(step), True, True, 0)
        else:
            card.pack_start(self._step_body(step), True, True, 0)
        buttons = self._bottom_bar()
        if step["kind"] != F.SUCCESS:
            quit_button = self._bar_button(
                self._button(_("Quit"), "secondary"), "start")
            quit_button.connect("clicked", self._ask_quit)
            buttons.pack_start(quit_button, False, False, 0)
        for extra in self.step_widgets.get("extra_buttons", []):
            buttons.pack_start(extra, False, False, 0)
        label = _("Complete") if (step["kind"] == F.SUCCESS
                                  or step.get("last")) else _("Next")
        next_button = self._bar_button(self._button(label, "primary"),
                                       "end")
        next_button.connect("clicked", self._next)
        next_button.set_sensitive(False)
        self.step_widgets["next"] = next_button
        buttons.pack_end(next_button, False, False, 0)
        card.pack_start(buttons, False, False, 0)
        self.content.add(self._root(card))
        self.content.show_all()
        self._update_live_status()
        if step.get("enter"):
            enter = step["enter"]
            if step.get("with_material"):
                enter += " NOZZLE=%d" % (self.temps[0],)
            self._gcode(enter, self._entered)
        else:
            self._entered()

    def _success_body(self, step):
        # Stock fragment_calibration_success: thumbs up and title centered
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                       spacing=self._dp(16), vexpand=True)
        image = self._image(step["image"], self._dp(80), self._dp(80))
        image.set_halign(Gtk.Align.CENTER)
        image.set_margin_top(self._dp(55))
        body.pack_start(image, False, False, 0)
        title = self._styled(Gtk.Label(label=step["title"], wrap=True,
                                       justify=Gtk.Justification.CENTER),
                             "snap-title")
        body.pack_start(title, False, False, 0)
        return body

    def _step_body(self, step):
        body = Gtk.Box(spacing=self._dp(16), vexpand=True)
        body.set_margin_top(self._dp(16))
        body.set_margin_start(self._dp(16))
        body.set_margin_end(self._dp(16))
        # Picture of a test model: the thumbnail of the sliced file
        thumbnail = None
        if step.get("thumbnail"):
            thumbnail = _thumbnail(step["thumbnail"])
        if step.get("image") or thumbnail:
            image = self._image(step["image"], self._dp(188), self._dp(204),
                                thumbnail)
            image.set_valign(Gtk.Align.START)
            body.pack_start(image, False, False, 0)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                        spacing=self._dp(12), hexpand=True)
        header = Gtk.Box(spacing=self._dp(12))
        header.pack_start(self._label(step["title"], "snap-title",
                                      hexpand=True), True, True, 0)
        total = len(self.flow) - (self.flow[-1]["kind"] == F.SUCCESS)
        header.pack_end(self._styled(Gtk.Label(
            label="%d/%d" % (self.index + 1, total), yalign=0),
            "snap-progress"), False, False, 0)
        right.pack_start(header, False, False, 0)
        text = self._body_label(step["text"], hexpand=True)
        self.step_widgets["text"] = text
        right.pack_start(text, False, False, 0)
        if step.get("glass_warning"):
            warning = self._label("", "snap-warning")
            self.step_widgets["warning"] = warning
            right.pack_start(warning, False, False, 0)
        if step.get("examples"):
            # Reading examples of the manual XY test print scales, beside
            # the text: below it they push the buttons off the screen
            examples = Gtk.Box(spacing=self._dp(16), homogeneous=True,
                               valign=Gtk.Align.START)
            for name, caption in step["examples"]:
                example = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                  spacing=self._dp(4))
                example.pack_start(self._image(
                    name, self._dp(EXAMPLE_SIZE), self._dp(EXAMPLE_SIZE)),
                    False, False, 0)
                # One line: a wrapping label asks for the height of its
                # narrowest width and pushes the page below the screen
                label = Gtk.Label(label=caption,
                                  ellipsize=Pango.EllipsizeMode.END)
                example.pack_start(self._styled(label, "snap-progress"),
                                   False, False, 0)
                examples.pack_start(example, True, True, 0)
            body.pack_start(examples, False, False, 0)
        getattr(self, "_build_" + step["kind"])(step, right)
        body.pack_start(right, True, True, 0)
        return body

    def _entered(self):
        if self.flow is None:
            # A PID autotune ended after it was quit
            self.pid_aborting = False
            self._pid_query(self._pid_show_values)
            return
        step = self.flow[self.index]
        kind = step["kind"]
        if kind == F.LIVE:
            self.live_running = True
            self._live_measure()
        elif kind == F.PRINT:
            self._screen.snapmaker_calibration_print = True
            # The stock calibration prints skip the nozzle diameter check
            self._gcode("SDCARD_PRINT_FILE FILENAME=\"%s/%s\" NOZZLE_CHECK=0"
                        " CAL_MATERIAL=%s CAL_NOZZLE=%d CAL_BED=%d"
                        % ((F.GCODE_DIR, step["file"], self.material)
                           + tuple(self.temps)))
        elif kind == F.RUN:
            if step.get("done_text"):
                self.step_widgets["text"].set_label(step["done_text"])
            self._set_ready(True)
        elif kind == F.PID:
            self._pid_done()
        elif step.get("check_from") is not None:
            # Result of the extruder calibration
            def show(rd):
                if self.flow is not None and self.flow[self.index] is step:
                    self.step_widgets["text"].set_label(
                        step["text"] + "\n\n" + _("rotation_distance:")
                        + "\n" + "\n".join(self._rotation_lines(rd)))
            self._rotation_query(show)
            self._set_ready(True)
        elif kind not in (F.HEAT, F.CHECK, F.CHOICE):
            self._set_ready(True)

    def _set_ready(self, ready):
        self.step_ready = ready
        if "next" in self.step_widgets:
            self.step_widgets["next"].set_sensitive(ready and not self.pending)

    def _next(self, widget):
        step = self.flow[self.index]
        if step["kind"] == F.SUCCESS:
            self._finish()
            return
        if step["kind"] == F.LIVE:
            self.live_running = False
            if self.pending:
                # Continue once the running measurement has finished
                self.step_widgets["next"].set_sensitive(False)
                GLib.timeout_add(200, self._wait_live_done)
                return
        script = step.get("leave")
        if step["kind"] == F.CHOICE:
            script = ("SNAPMAKER_SET_VIBRATION_FREQ AXIS=%s FREQ=%d"
                      % (step["axis"], F.VIBRATION_FREQS[self.choice]))
        elif step["kind"] == F.OFFSET:
            script = ("SNAPMAKER_CAL_START\n"
                      "SNAPMAKER_CAL_NOZZLE_OFFSET"
                      " X_ADJUST=%.3f Y_ADJUST=%.3f\n"
                      "SNAPMAKER_CAL_FINISH SAVE=1" % tuple(self.offset))
        elif step["kind"] == F.FEED:
            script = ("SNAPMAKER_EXTRUDER_CALIBRATE EXTRUDER=%s"
                      " REMAINING=%.1f" % (step["heater"], self.feed))
        elif step["kind"] == F.PRINT:
            self._screen.snapmaker_calibration_print = False
        if step.get("last"):
            script = "SNAPMAKER_CAL_END SAVE=0"
        self.step_widgets["next"].set_sensitive(False)
        if script:
            # Only for this step: Quit (and a new flow) may come meanwhile
            flow, index = self.flow, self.index
            self._gcode(script, lambda: (self.flow is flow
                                         and self.index == index
                                         and self._advance()))
        else:
            self._advance()

    def _wait_live_done(self):
        # Quit meanwhile (or a new flow started): not for this step
        if self.flow is None or self.flow[self.index]["kind"] != F.LIVE:
            return False
        # Leaving and coming back must not restart the loop meanwhile
        self.live_running = False
        if self.pending:
            return True
        self._next(None)
        return False

    def _advance(self):
        step = self.flow[self.index]
        if step.get("last"):
            self._back_to_menu()
            return
        self.index += 1
        self._show_step()

    def _finish(self):
        # The calibration results apply at once (save_variables)
        self._back_to_menu()

    def _back_to_menu(self):
        self.flow = None
        self.live_running = False
        self._screen.snapmaker_calibration_print = False
        self._clear()
        self.content.add(self.menu_box)
        self._show_detail()
        self.content.show_all()

    @staticmethod
    def _dialog_label(*paragraphs):
        # As the add-on's other dialogs: a centered block of text in the
        # middle of the dialog, paragraphs separated by an empty line
        label = Gtk.Label(hexpand=True, vexpand=True, halign=Gtk.Align.CENTER,
                          valign=Gtk.Align.CENTER, wrap=True,
                          wrap_mode=Pango.WrapMode.WORD_CHAR,
                          justify=Gtk.Justification.CENTER,
                          max_width_chars=48)
        label.set_text("\n\n".join(paragraphs))
        return label

    def _ask_quit(self, widget):
        buttons = [
            {"name": _("Quit"), "response": Gtk.ResponseType.OK,
             "style": "dialog-error"},
            {"name": _("Cancel"), "response": Gtk.ResponseType.CANCEL,
             "style": "dialog-info"},
        ]
        label = self._dialog_label(_("The current data will not be saved."
                                     " Are you sure to quit?"))
        self._gtk.Dialog(_("Calibration"), buttons, label, self._quit_response)

    def _quit_response(self, dialog, response_id):
        self._gtk.remove_dialog(dialog)
        if response_id != Gtk.ResponseType.OK:
            return
        self._quit()

    def _quit(self):
        self.live_running = False
        step = self.flow[self.index]
        if step["kind"] == F.PID:
            # The autotune holds the g-code queue; it stops through the
            # API and its error is expected
            self.pid_aborting = True
            self._back_to_menu()
            # Moonraker's name for Klipper's snapmaker_j1/pid_abort
            self._screen._ws.send_method("printer.snapmaker_j1.pid_abort")
            return
        if any(s["kind"] == F.PID for s in self.flow):
            # Nothing to undo before the autotune started
            self._back_to_menu()
            return
        script = "SNAPMAKER_CAL_END SAVE=0"
        if step["kind"] == F.PRINT:
            script = "CANCEL_PRINT\n" + script
        self._back_to_menu()
        self._screen._ws.api.gcode_script(script)

    def _error(self, message):
        logging.error("Calibration step failed: %s", message)
        if self.pid_aborting:
            self.pid_aborting = False
            return
        buttons = [{"name": _("OK"), "response": Gtk.ResponseType.OK,
                    "style": "dialog-info"}]
        pid = (self.flow is not None
               and self.flow[self.index]["kind"] == F.PID)
        intro = (_("The PID auto tune failed.") if pid else
                 _("The machine failed to obtain the data. You can clean"
                   " the nozzle and retry."))
        label = self._dialog_label(intro, message)
        if self.flow is not None:
            self._quit()
            # Quitting a failed autotune expects no further error
            self.pid_aborting = False
        self._gtk.Dialog(_("Calibration"), buttons, label,
                         lambda d, r: self._gtk.remove_dialog(d))

    def back(self):
        if self.flow is not None:
            self._ask_quit(None)
            return True
        return False

    # Step builders
    def _build_pid(self, step, box):
        self.pid_aborting = False
        value = self._styled(Gtk.Label(label="-", xalign=0), "snap-value")
        self.step_widgets["pid_temp"] = value
        box.pack_start(value, False, False, 0)
        progress = Gtk.ProgressBar(show_text=True)
        self.step_widgets["pid_progress"] = progress
        box.pack_start(progress, False, False, 0)
        if self.pid_timer is None:
            self.pid_timer = GLib.timeout_add_seconds(PID_POLL,
                                                      self._pid_poll)

    def _build_info(self, step, box):
        if step.get("choose_material"):
            self._material_row(box)
        if step.get("check_from") is not None:
            again = self._button(_("Check Again"), "secondary")
            again.connect("clicked", self._check_again, step["check_from"])
            self.step_widgets["extra_buttons"] = [again]

    def _check_again(self, widget, index):
        self.index = index
        self._show_step()

    def _build_feed(self, step, box):
        self.feed = FEED_START
        row = Gtk.Box(spacing=self._dp(12))
        value = self._styled(Gtk.Label(width_chars=8), "snap-value")
        for i, delta in enumerate(FEED_STEPS):
            button = self._button("%+g" % delta, "secondary", small=True)
            button.connect("clicked", self._change_feed, delta, value)
            row.pack_start(button, False, False, 0)
            if i == len(FEED_STEPS) // 2 - 1:
                row.pack_start(value, False, False, 0)
        value.set_label("%.1f mm" % (self.feed,))
        box.pack_start(row, False, False, 0)

    def _change_feed(self, widget, delta, label):
        self.feed = round(min(max(self.feed + delta, 0.), FEED_MAX), 1)
        label.set_label("%.1f mm" % (self.feed,))

    def _build_run(self, step, box):
        pass

    def _build_check(self, step, box):
        check = Gtk.CheckButton(label=_("I have completed the steps above"),
                                can_focus=False)
        check.connect("toggled", lambda w: self._set_ready(w.get_active()))
        box.pack_start(check, False, False, 0)

    def _build_heat(self, step, box):
        grid = Gtk.Grid(column_spacing=self._dp(16),
                        row_spacing=self._dp(6))
        labels = {"extruder": _("Left nozzle"),
                  "extruder1": _("Right nozzle"),
                  "heater_bed": _("Heated bed")}
        for row, name in enumerate(step.get("heaters", HEAT_HEATERS)):
            label = labels[name]
            grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            value = self._styled(Gtk.Label(label="-", xalign=0), "snap-value")
            self.step_widgets["temp_" + name] = value
            grid.attach(value, 1, row, 1, 1)
        box.pack_start(grid, False, False, 0)

    def _build_live(self, step, box):
        indicator = HeightIndicator(S.dp(self._screen, 1.))
        self.step_widgets["indicator"] = indicator
        box.pack_start(indicator, False, False, 0)
        value = self._styled(Gtk.Label(label=""), "snap-progress")
        self.step_widgets["live_value"] = value
        box.pack_start(value, False, False, 0)

    def _build_jog(self, step, box):
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=self._dp(8))
        for i, distance in enumerate(JOG_STEPS):
            button = self._button("%+g" % distance, "secondary", small=True)
            button.connect("clicked", self._jog, distance)
            grid.attach(button, i, 0, 1, 1)
        box.pack_start(grid, False, False, 0)
        position = self._styled(Gtk.Label(label="", xalign=0), "snap-value")
        self.step_widgets["z"] = position
        box.pack_start(position, False, False, 0)

    def _jog(self, widget, distance):
        if not self.pending:
            self._gcode("SNAPMAKER_CAL_JOG DISTANCE=%.3f" % (distance,))

    def _build_print(self, step, box):
        progress = Gtk.ProgressBar(show_text=True)
        self.step_widgets["progress"] = progress
        box.pack_start(progress, False, False, 0)
        pause = self._button(_("Pause"), "secondary")
        pause.connect("clicked", self._toggle_pause)
        self.step_widgets["pause"] = pause
        self.step_widgets["extra_buttons"] = [pause]
        # The test print keeps this page instead of the job status; Back
        # from Fine Tuning returns here.  Below the progress: a fourth
        # button would push Next off the bottom bar
        fine = self._button(_("Fine Tuning"), "secondary")
        fine.set_halign(Gtk.Align.START)
        fine.set_margin_top(self._dp(24))
        fine.connect("clicked", lambda w: self._screen.show_panel(
            "fine_tune", _("Fine Tuning")))
        box.pack_start(fine, False, False, 0)

    def _toggle_pause(self, widget):
        state = self._stat("print_stats", "state")
        self._gcode("RESUME" if state == "paused" else "PAUSE")

    def _build_load(self, step, box):
        load = self._button(_("Go to Load"), "secondary")
        load.connect("clicked",
                     lambda w: self._screen.show_panel("extrude"))
        self.step_widgets["extra_buttons"] = [load]
        # The test prints are sliced for PLA; another material raises the
        # temperatures (SNAPMAKER_CAL_MATERIAL)
        self._material_row(box, bed=True)

    def _material_row(self, box, bed=False):
        # One row, so the page keeps its button bar on the screen
        row = Gtk.Box(spacing=self._dp(16))
        row.pack_start(Gtk.Label(label=_("Material")), False, False, 0)
        group = None
        for name in F.MATERIALS:
            radio = Gtk.RadioButton.new_with_label_from_widget(group, name)
            group = group or radio
            radio.set_can_focus(False)
            radio.set_active(name == self.material)
            radio.connect("toggled", self._choose_material, name)
            row.pack_start(radio, False, False, 0)
        box.pack_start(row, False, False, 0)
        # The temperatures of the material, changeable by hand
        self.temp_labels = []
        grid = Gtk.Grid(column_spacing=self._dp(12), row_spacing=self._dp(8))
        fields = [(_("Nozzle"), F.NOZZLE_RANGE)]
        if bed:
            fields.append((_("Bed"), F.BED_RANGE))
        for i, (title, limits) in enumerate(fields):
            label = Gtk.Label(label=title, xalign=0)
            grid.attach(label, 0, i, 1, 1)
            value = self._styled(Gtk.Label(width_chars=7), "snap-value")
            for col, delta in enumerate((-5, -1, None, 1, 5)):
                if delta is None:
                    grid.attach(value, col + 1, i, 1, 1)
                    continue
                button = self._button("%+d" % delta, "secondary", small=True)
                button.connect("clicked", self._change_temp, i, delta,
                               limits)
                grid.attach(button, col + 1, i, 1, 1)
            self.temp_labels.append(value)
        box.pack_start(grid, False, False, 0)
        self._show_temps()

    def _choose_material(self, widget, name):
        if widget.get_active():
            self.material = name
            self.temps = list(F.MATERIAL_TEMPS[name])
            self._show_temps()

    def _change_temp(self, widget, i, delta, limits):
        self.temps[i] = min(max(self.temps[i] + delta, limits[0]), limits[1])
        self._show_temps()

    def _show_temps(self):
        for label, temp in zip(self.temp_labels, self.temps):
            label.set_label("%d°C" % (temp,))

    def _build_choice(self, step, box):
        # GTK always activates one radio button of a group; an unshown
        # group leader makes the user pick an area explicitly
        self.choice = None
        group = Gtk.RadioButton()
        self.step_widgets["radio_group"] = group
        names = [_("Area 1 (top)"), _("Area 2"), _("Area 3"),
                 _("Area 4 (bottom)")]
        for i in range(len(F.VIBRATION_FREQS)):
            radio = Gtk.RadioButton.new_with_label_from_widget(
                group, names[i])
            radio.set_can_focus(False)
            radio.connect("toggled", self._choose, i)
            box.pack_start(radio, False, False, 0)
        self._set_ready(False)

    def _choose(self, widget, index):
        if widget.get_active():
            self.choice = index
            self._set_ready(True)

    def _build_offset(self, step, box):
        # The values read on the X and Y scales of the test print
        self.offset = [0., 0.]
        grid = Gtk.Grid(column_spacing=self._dp(12), row_spacing=self._dp(8))
        for row, axis in enumerate("XY"):
            grid.attach(self._styled(Gtk.Label(label=axis), "snap-value"),
                        0, row, 1, 1)
            minus = self._button("-%.1f" % OFFSET_STEP, "secondary",
                                 small=True)
            plus = self._button("+%.1f" % OFFSET_STEP, "secondary",
                                small=True)
            value = self._styled(Gtk.Label(label=self._offset_text(0.),
                                           width_chars=8), "snap-value")
            minus.connect("clicked", self._change_offset, row, -OFFSET_STEP,
                          value)
            plus.connect("clicked", self._change_offset, row, OFFSET_STEP,
                         value)
            grid.attach(minus, 1, row, 1, 1)
            grid.attach(value, 2, row, 1, 1)
            grid.attach(plus, 3, row, 1, 1)
        box.pack_start(grid, False, False, 0)

    @staticmethod
    def _offset_text(value):
        return "%+.1f mm" % (value,) if value else "0.0 mm"

    def _change_offset(self, widget, axis, delta, label):
        self.offset[axis] = round(min(max(self.offset[axis] + delta,
                                          -OFFSET_MAX), OFFSET_MAX), 3)
        label.set_label(self._offset_text(self.offset[axis]))

    # Live measurement
    def _live_measure(self):
        if not self.live_running or self.flow is None:
            return
        step = self.flow[self.index]
        self._gcode("SNAPMAKER_CAL_HEIGHT POINT=%d TOOL=%d SAMPLES=1"
                    % (step["point"], step["tool"]), self._live_result)

    def _live_result(self):
        def got(result, method, params, *args):
            try:
                cal = result["result"]["status"]["probe"]["calibration"]
            except (KeyError, TypeError):
                cal = {}
            step = self.flow[self.index] if self.flow else None
            if step is None or step["kind"] != F.LIVE:
                return
            diff = cal.get("height_difference")
            if diff is not None:
                shown = -diff if step.get("invert") else diff
                self.step_widgets["indicator"].set_value(shown)
                self.step_widgets["live_value"].set_label("%+.3f mm" % shown)
            self._set_ready(bool(cal.get("height_valid")))
            if self.live_running:
                self._live_measure()

        self._screen._ws.api.query_objects({"probe": ["calibration"]}, got)

    # Status updates
    def process_update(self, action, data):
        if action != "notify_status_update" or self.flow is None:
            return
        self._update_live_status()

    def _update_live_status(self):
        step = self.flow[self.index] if self.flow else None
        if step is None:
            return
        bed = self._stat("heater_bed", "temperature", 0.)
        if "warning" in self.step_widgets:
            self.step_widgets["warning"].set_label(
                _("The bed is at %d°C. Wait until it has cooled down below"
                  " 40°C before handling the PEI glass plate.") % bed
                if bed >= 40 else "")
        if step["kind"] == F.HEAT:
            ready = True
            for name in step.get("heaters", HEAT_HEATERS):
                temp = self._stat(name, "temperature", 0.)
                target = self._stat(name, "target", 0.)
                self.step_widgets["temp_" + name].set_label(
                    "%.0f / %.0f°C" % (temp, target))
                margin = 10 if name == "heater_bed" else 3
                ready = ready and target > 0 and temp >= target - margin
            if ready:
                self.step_widgets["text"].set_label(step["ready_text"])
            self._set_ready(ready)
        elif step["kind"] == F.JOG:
            position = self._stat("toolhead", "position")
            if position:
                self.step_widgets["z"].set_label("Z: %.2f" % position[2])
        elif step["kind"] == F.PRINT:
            progress = self._stat("virtual_sdcard", "progress", 0.)
            self.step_widgets["progress"].set_fraction(progress)
            self.step_widgets["progress"].set_text("%d%%" % (progress * 100))
            state = self._stat("print_stats", "state")
            self.step_widgets["pause"].set_label(
                _("Resume") if state == "paused" else _("Pause"))
            # Nothing to pause before the print starts or after it ended
            self.step_widgets["pause"].set_sensitive(
                state in ("printing", "paused"))
            self._set_ready(state == "complete")
