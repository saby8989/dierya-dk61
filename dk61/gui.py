"""The lighting window.  Run:  python -m dk61.gui

Everything is drawn on one canvas. Coordinates below are for 100% display
scaling and are multiplied by the real scale when drawn.
"""
import ctypes
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, font as tkfont

from . import layout, lighting, presets, theme as t
from .actions import apply_lighting, check_connection

OFF = (0, 0, 0)
SWATCHES = [(255, 0, 0), (255, 128, 0), (255, 255, 0), (0, 255, 0),
            (0, 255, 255), (0, 0, 255), (150, 0, 255), (255, 0, 255),
            (255, 255, 255), OFF]
FILE_TYPES = [("DK61 design", "*.json")]

WIDTH, HEIGHT = 1120, 700
SIDE = 210                      # sidebar width
STAGE_TOP, PANEL_TOP = 70, 460
UNIT = 54                       # one key
CASE_PAD = 16
KEYS_X = SIDE + (WIDTH - SIDE - 15 * UNIT) // 2
KEYS_Y = STAGE_TOP + 24

LABELS = {location: label for location, label, *_ in layout.keys()}
GROUPS = {
    "WASD": [i for i, s in LABELS.items() if s in ("W", "A", "S", "D")],
    "Letters": [i for i, s in LABELS.items() if len(s) == 1 and s.isalpha()],
    "Numbers": [i for i, s in LABELS.items() if len(s) == 1 and s.isdigit()],
    "Modifiers": [i for i, s in LABELS.items()
                  if s in ("Tab", "Caps", "Shift", "Ctrl", "Win", "Alt", "Menu",
                           "Fn", "Enter", "Backspace", "Esc")],
}

READY = "Select keys, then pick a colour. Drag to select several; Ctrl+click adds or removes."
SENT = "Sent. Now press Fn+] on the keyboard once to show it."


class App:
    def __init__(self, root, apply=apply_lighting, check=check_connection):
        self.root = root
        self.apply_function = apply
        self.check_function = check
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.hsv = t.rgb_to_hsv((0, 0, 255))
        self.brush = (0, 0, 255)
        self.colors = {i: self.brush for i in range(layout.KEY_COUNT)}
        # Colour changes apply to these keys. All at first, so the first colour
        # picked changes the whole keyboard.
        self.selected = set(self.colors)
        self.regions = []       # (box, press handler, can drag)
        self.hovers = []        # (box, item, normal fill, hover fill)
        self.keys = {}          # location -> (box, glow, cap, strip, legend)
        self.drag = None
        self.status_message = READY

        self.scale = root.winfo_fpixels("1i") / 96
        families = set(tkfont.families(root))
        self.family = next((f for f in ("Segoe UI Variable Text", "Segoe UI")
                            if f in families), "TkDefaultFont")

        root.title("DK61 Lighting")
        root.resizable(False, False)
        self.canvas = tk.Canvas(root, width=self.px(WIDTH), height=self.px(HEIGHT),
                                bg=t.MAIN, highlightthickness=0)
        self.canvas.pack()

        self._draw_stage()
        self._draw_sidebar()
        self._draw_header()
        self._draw_keyboard()
        self._draw_panels()
        self._show_brush()

        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        self.canvas.bind("<Button-3>", self.on_right_press)
        root.bind("<Escape>", lambda e: self.select(()))
        self.canvas.bind("<Motion>", self.on_motion)

    # ---- drawing helpers ----
    def px(self, value):
        return round(value * self.scale)

    def font(self, size, bold=False):
        return (self.family, -self.px(size), "bold" if bold else "normal")

    def rect(self, x0, y0, x1, y1, fill, **options):
        return self.canvas.create_rectangle(
            self.px(x0), self.px(y0), self.px(x1), self.px(y1),
            fill=fill, width=0, **options)

    def rounded(self, x0, y0, x1, y1, radius, fill, outline=""):
        x0, y0, x1, y1, r = map(self.px, (x0, y0, x1, y1, radius))
        points = [x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0,
                  x1, y0 + r, x1, y0 + r, x1, y1 - r, x1, y1 - r, x1, y1,
                  x1 - r, y1, x1 - r, y1, x0 + r, y1, x0 + r, y1, x0, y1,
                  x0, y1 - r, x0, y1 - r, x0, y0 + r, x0, y0 + r, x0, y0]
        return self.canvas.create_polygon(points, smooth=True, fill=fill,
                                          outline=outline)

    def text(self, x, y, value, size=13, color=t.TEXT, bold=False, anchor="w"):
        return self.canvas.create_text(
            self.px(x), self.px(y), text=value, fill=color, anchor=anchor,
            font=self.font(size, bold))

    def region(self, box, handler, drag=False):
        self.regions.append((tuple(map(self.px, box)), handler, drag))

    def button(self, x0, y0, x1, y1, label, command, fill=t.BUTTON,
               hover=t.BUTTON_HOVER, size=13, bold=False):
        shape = self.rounded(x0, y0, x1, y1, 5, fill)
        caption = self.text((x0 + x1) / 2, (y0 + y1) / 2, label, size,
                            bold=bold, anchor="center")
        box = (x0, y0, x1, y1)
        self.region(box, lambda x, y: command())
        self.hovers.append((tuple(map(self.px, box)), shape, fill, hover))
        return shape, caption

    # ---- static parts ----
    def _draw_stage(self):
        # Soft gradient behind the keyboard.
        top, bottom = self.px(STAGE_TOP), self.px(PANEL_TOP)
        for y in range(top, bottom):
            depth = (y - top) / (bottom - top)
            color = t.mix("#202229", "#2a2140", depth)
            self.canvas.create_line(self.px(SIDE), y, self.px(WIDTH), y, fill=color)

    def _draw_sidebar(self):
        self.rect(0, 0, SIDE, HEIGHT, t.SIDEBAR)
        self.text(24, 36, "D K 6 1", 21, bold=True)
        self.text(25, 60, "L I G H T I N G", 10, t.MUTED)
        self.text(24, 116, "Your keyboard", 15, bold=True)
        self.rounded(14, 138, SIDE - 14, 234, 8, t.SIDEBAR_CARD)
        self.text(28, 160, "Dierya DK61", 14, bold=True)
        self.dot = self.canvas.create_oval(
            *map(self.px, (28, 181, 37, 190)), fill=t.IDLE, width=0)
        self.connection = self.text(44, 186, "Not checked", 12, t.MUTED)
        self.detail = self.text(28, 212, "USB cable connection", 11, t.MUTED)
        self.button(14, 246, SIDE - 14, 280, "Check connection",
                    self.check_connection)
        self.text(24, HEIGHT - 52, "Lighting is sent to the base layer.", 11, t.MUTED)
        self.text(24, HEIGHT - 34, "It cannot be read back,", 11, t.MUTED)
        self.text(24, HEIGHT - 16, "so save designs you like.", 11, t.MUTED)

    def _draw_header(self):
        self.text(SIDE + 28, 38, "Lights", 25)
        self.rect(SIDE + 28, 61, SIDE + 100, 64, t.ACCENT_HOVER)
        self.button(WIDTH - 266, 20, WIDTH - 146, 52, "Open design", self.open_design)
        self.button(WIDTH - 136, 20, WIDTH - 20, 52, "Save design", self.save_design)

    def _draw_keyboard(self):
        x0, y0 = KEYS_X - CASE_PAD, KEYS_Y - CASE_PAD
        x1 = KEYS_X + 15 * UNIT + CASE_PAD
        y1 = KEYS_Y + 5 * UNIT + CASE_PAD
        self.rounded(x0 + 3, y0 + 7, x1 + 3, y1 + 7, 16, "#121216")    # shadow
        self.rounded(x0, y0, x1, y1, 16, t.CASE, t.CASE_EDGE)
        for location, label, x, row, width in layout.keys():
            left, top = KEYS_X + x * UNIT, KEYS_Y + row * UNIT
            right, bottom = left + width * UNIT, top + UNIT
            glow = self.rounded(left + 1, top + 1, right - 1, bottom - 1, 9, t.CASE)
            cap = self.rounded(left + 4, top + 3, right - 4, bottom - 6, 7,
                               t.KEYCAP, t.KEYCAP_EDGE)
            strip = self.rounded(left + 9, bottom - 6, right - 9, bottom - 2.5, 2,
                                 t.CASE)
            legend = self.text((left + right) / 2, (top + bottom) / 2 - 3, label,
                               15 if len(label) == 1 else 11, bold=True,
                               anchor="center")
            box = tuple(map(self.px, (left, top, right, bottom)))
            self.keys[location] = (box, glow, cap, strip, legend)
            self._redraw(location)

        self.status = self.text(SIDE + 28, PANEL_TOP - 24, READY, 13, t.MUTED)
        self.apply_shape, self.apply_caption = self.button(
            WIDTH - 214, PANEL_TOP - 46, WIDTH - 20, PANEL_TOP - 6,
            "Apply to keyboard", self.apply, t.ACCENT, t.ACCENT_HOVER, 14, True)

    def _draw_panels(self):
        self.rect(SIDE, PANEL_TOP, WIDTH, HEIGHT, t.PANEL)
        effects, target, color = SIDE, SIDE + 240, SIDE + 490
        for x in (target, color):
            self.rect(x, PANEL_TOP, x + 1, HEIGHT, t.DIVIDER)
        heading = PANEL_TOP + 28

        self.text(effects + 22, heading, "EFFECTS", 14, bold=True)
        self.rect(effects, PANEL_TOP + 54, target, PANEL_TOP + 98, t.SELECTED_ROW)
        self.rect(effects, PANEL_TOP + 54, effects + 4, PANEL_TOP + 98, t.ACCENT_HOVER)
        self.text(effects + 22, PANEL_TOP + 76, "Static (per-key)", 14)
        self.button(effects + 20, PANEL_TOP + 114, target - 20, PANEL_TOP + 148,
                    "Paint a still rainbow", self.rainbow)
        self.text(effects + 22, PANEL_TOP + 180, "Animated effects are not", 11, t.MUTED)
        self.text(effects + 22, PANEL_TOP + 197, "supported yet.", 11, t.MUTED)

        self.text(target + 22, heading, "TARGET", 14, bold=True)
        self.button(target + 22, PANEL_TOP + 54, target + 228, PANEL_TOP + 90,
                    "Select all keys", lambda: self.select(self.colors),
                    t.ACCENT, t.ACCENT_HOVER)
        for index, name in enumerate(GROUPS):
            x = target + 22 + (index % 2) * 106
            y = PANEL_TOP + 100 + (index // 2) * 42
            self.button(x, y, x + 100, y + 34, name,
                        lambda n=name: self.select(GROUPS[n]))
        self.button(target + 22, PANEL_TOP + 190, target + 228, PANEL_TOP + 222,
                    "Deselect all", lambda: self.select(()))

        left, right = color + 22, WIDTH - 24
        self.text(left, heading, "COLOUR", 14, bold=True)
        self.hue_box = (left, PANEL_TOP + 52, right, PANEL_TOP + 90)
        self._gradient(self.hue_box, lambda f: t.to_tk(t.hsv_to_rgb(f, 1, 1)))
        self.hue_marker = self.canvas.create_rectangle(
            0, 0, 0, 0, outline="#ffffff", width=self.px(3))
        self.region(self.hue_box, self.pick_hue, drag=True)

        step = (right - left) / len(SWATCHES)
        self.swatch_boxes = []
        for index, rgb in enumerate(SWATCHES):
            x, y = left + index * step, PANEL_TOP + 102
            box = (x, y, x + step - 8, y + 28)
            self.rounded(*box, 6, t.to_tk(rgb) if rgb != OFF else t.CASE,
                         t.DIVIDER if rgb != OFF else t.MUTED)
            if rgb == OFF:
                self.text(x + (step - 8) / 2, y + 14, "Off", 11, t.MUTED,
                          anchor="center")
            self.region(box, lambda *_, c=rgb: self.set_brush(c))
            self.swatch_boxes.append(box)

        self.text(left, PANEL_TOP + 153, "Brightness of this colour", 12, t.MUTED)
        self.level_text = self.text(right, PANEL_TOP + 153, "", 12, anchor="e")
        self.level_box = (left, PANEL_TOP + 166, right, PANEL_TOP + 184)
        self.level_items = self._gradient(self.level_box, lambda f: t.CASE)
        self.level_marker = self.rounded(0, 0, 1, 1, 0, "#ffffff")
        self.region(self.level_box, self.pick_level, drag=True)

        self.preview = self.rounded(left, PANEL_TOP + 197, left + 54,
                                    PANEL_TOP + 227, 6, t.CASE, t.MUTED)
        self.text(left + 70, PANEL_TOP + 212, "Hex  #", 13, t.MUTED)
        self.hex_value = tk.StringVar(self.root)
        self.hex_entry = tk.Entry(
            self.root, textvariable=self.hex_value, width=8, relief="flat",
            bg=t.BUTTON, fg=t.TEXT, insertbackground=t.TEXT, font=self.font(14),
            justify="center")
        self.hex_entry.bind("<Return>", lambda e: self.enter_hex(force=True))
        self.hex_entry.bind("<FocusOut>", self.enter_hex)
        self.canvas.create_window(self.px(left + 120), self.px(PANEL_TOP + 212),
                                  window=self.hex_entry, anchor="w",
                                  height=self.px(30))

    def _gradient(self, box, color_at):
        x0, y0, x1, y1 = map(self.px, box)
        return [self.canvas.create_line(
            x, y0, x, y1, fill=color_at((x - x0) / (x1 - x0)))
            for x in range(x0, x1)]

    # ---- mouse ----
    @staticmethod
    def _inside(box, x, y):
        return box[0] <= x < box[2] and box[1] <= y < box[3]

    def key_at(self, x, y):
        return next((i for i, item in self.keys.items()
                     if self._inside(item[0], x, y)), None)

    def on_press(self, event):
        self.enter_hex()        # apply typed text before the selection changes
        self.canvas.focus_set()
        location = self.key_at(event.x, event.y)
        if location is not None:
            if getattr(event, "state", 0) & 0x4:          # Ctrl: add or remove
                adding = location not in self.selected
                self.select(self.selected ^ {location})
            else:
                adding = True
                self.select({location})
            self.drag = "add" if adding else "remove"
            return
        for box, handler, can_drag in self.regions:
            if self._inside(box, event.x, event.y):
                self.drag = (box, handler) if can_drag else None
                handler(event.x, event.y)
                return

    def on_drag(self, event):
        if self.drag in ("add", "remove"):
            location = self.key_at(event.x, event.y)
            if location is not None:
                change = {location}
                self.select(self.selected | change if self.drag == "add"
                            else self.selected - change)
        elif self.drag:
            self.drag[1](event.x, event.y)

    def on_right_press(self, event):
        location = self.key_at(event.x, event.y)
        if location is not None:
            self.set_brush(self.colors[location], apply=False)

    def on_motion(self, event):
        over = False
        for box, item, normal, hover in self.hovers:
            inside = self._inside(box, event.x, event.y)
            self.canvas.itemconfigure(item, fill=hover if inside else normal)
        for box, *_ in self.regions + list(self.keys.values()):
            over = over or self._inside(box, event.x, event.y)
        self.canvas.configure(cursor="hand2" if over else "")

    # ---- colour ----
    def set_brush(self, rgb, apply=True):
        self.hsv = t.rgb_to_hsv(rgb)
        self.brush = tuple(rgb)
        self._show_brush()
        if apply:
            self._colour_selection()

    def _set_hsv(self, h, s, v):
        self.hsv = (h, s, v)
        self.brush = t.hsv_to_rgb(h, s, v)
        self._show_brush()
        self._colour_selection()

    def _fraction(self, box, x):
        x0, x1 = self.px(box[0]), self.px(box[2])
        return min(max((x - x0) / (x1 - 1 - x0), 0), 1)

    def pick_hue(self, x, y):
        # Choosing a hue from white or off should give a visible, full colour.
        _, s, v = self.hsv
        self._set_hsv(min(self._fraction(self.hue_box, x), 0.999),
                      s if s > 0.05 else 1, v if v > 0 else 1)

    def pick_level(self, x, y):
        h, s, _ = self.hsv
        self._set_hsv(h, s, self._fraction(self.level_box, x))

    def enter_hex(self, event=None, force=False):
        """Enter always applies; losing focus applies only if the text changed."""
        typed = self.hex_value.get().strip()
        if not force and typed.lstrip("#").lower() == presets.to_hex(self.brush):
            return
        try:
            self.set_brush(lighting.parse_color(typed))
        except ValueError:
            self.show("Type a colour as six characters, for example ff8000.", t.BAD)
            self._show_brush()

    def _show_brush(self):
        h, s, v = self.hsv
        self.canvas.itemconfigure(self.preview, fill=t.to_tk(self.brush))
        self.hex_value.set(presets.to_hex(self.brush))
        self.canvas.itemconfigure(self.level_text, text=f"{round(v * 100)}%")
        full = t.to_tk(t.hsv_to_rgb(h, s, 1))
        count = len(self.level_items)
        for index, item in enumerate(self.level_items):
            self.canvas.itemconfigure(item, fill=t.mix("#000000", full, index / count))

        def marker(box, fraction):
            x = box[0] + fraction * (box[2] - box[0])
            return x, box[1] - 3, box[3] + 3

        x, top, bottom = marker(self.hue_box, h)
        self.canvas.coords(self.hue_marker, self.px(x - 5), self.px(top),
                           self.px(x + 5), self.px(bottom))
        x, top, bottom = marker(self.level_box, v)
        self.canvas.coords(self.level_marker, *map(self.px, (
            x - 3, top, x + 3, top, x + 3, bottom, x - 3, bottom)))
        self.canvas.itemconfigure(self.level_marker, smooth=False, outline=t.CASE)

    # ---- painting ----
    def _redraw(self, location):
        _, glow, cap, strip, legend = self.keys[location]
        rgb = self.colors[location]
        lit = rgb != OFF
        color = t.to_tk(rgb)
        self.canvas.itemconfigure(glow, fill=t.mix(t.CASE, color, 0.28) if lit else t.CASE)
        self.canvas.itemconfigure(strip, fill=color if lit else t.CASE)
        self.canvas.itemconfigure(cap, fill=t.mix(t.KEYCAP, color, 0.07) if lit else t.KEYCAP)
        self.canvas.itemconfigure(legend, fill=t.legend_color(rgb))
        chosen = location in self.selected
        self.canvas.itemconfigure(cap, outline="#ffffff" if chosen else t.KEYCAP_EDGE,
                                  width=self.px(2) if chosen else 1)

    def paint(self, location, rgb=None):
        self.colors[location] = self.brush if rgb is None else rgb
        self._redraw(location)

    def select(self, locations):
        previous, self.selected = self.selected, set(locations)
        for location in previous ^ self.selected:
            self._redraw(location)

    def _colour_selection(self):
        for location in self.selected:
            self.paint(location)
        if not self.selected:
            self.show("No keys selected. Click a key or choose a group first.")

    def rainbow(self):
        self.select(())
        for location, _, x, _, width in layout.keys():
            self.paint(location, t.hsv_to_rgb((x + width / 2) / 15 * 0.85, 1, 1))

    # ---- files ----
    def save_design(self):
        path = filedialog.asksaveasfilename(
            parent=self.root, filetypes=FILE_TYPES, defaultextension=".json")
        if path:
            try:
                presets.save(path, self.colors)
                self.show("Design saved.", t.GOOD)
            except OSError as error:
                self.show(f"Could not save: {error}", t.BAD)

    def open_design(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=FILE_TYPES)
        if path:
            try:
                loaded = presets.load(path)
            except (OSError, ValueError) as error:
                self.show(f"Could not open: {error}", t.BAD)
                return
            self.select(())
            for location, rgb in loaded.items():
                self.paint(location, rgb)
            self.show("Design opened. Apply sends it to the keyboard.", t.GOOD)

    # ---- keyboard ----
    def show(self, message, color=t.MUTED):
        # Long error messages are cut so they never run under the Apply button.
        self.status_message = message
        shown = message if len(message) <= 90 else message[:87] + "..."
        self.canvas.itemconfigure(self.status, text=shown, fill=color)

    def _run(self, function, args, done):
        """Run one keyboard job at a time without freezing the window."""
        if self.busy:
            return
        self.busy = True
        self.canvas.itemconfigure(self.apply_caption, text="Please wait...")
        self._poll(self.worker.submit(function, *args), done)

    def _poll(self, job, done):
        """Tk must only be touched from this thread."""
        if not job.done():
            self.root.after(50, self._poll, job, done)
            return
        self.busy = False
        self.canvas.itemconfigure(self.apply_caption, text="Apply to keyboard")
        done(job)

    def apply(self):
        if not self.busy:
            self.show("Sending to the keyboard...")
            self._run(self.apply_function, (dict(self.colors),), self._applied)

    def _applied(self, job):
        error = job.exception()
        if error:
            self.show(f"Failed: {error}", t.BAD)
            self._set_connection(t.BAD, "Last send failed")
        else:
            self.show(SENT, t.GOOD)
            self._set_connection(t.GOOD, "Connected")

    def check_connection(self):
        self._run(self.check_function, (), self._checked)

    def _checked(self, job):
        error = job.exception()
        if error:
            self._set_connection(t.BAD, "Not found")
            self.show(f"Connection check failed: {error}", t.BAD)
        elif not job.result()["supported"]:
            self._set_connection(t.BAD, "Unsupported model")
        else:
            self._set_connection(t.GOOD, "Connected")
            self.canvas.itemconfigure(
                self.detail, text=f"USB, firmware v{job.result()['version']}")

    def _set_connection(self, color, label):
        self.canvas.itemconfigure(self.dot, fill=color)
        self.canvas.itemconfigure(self.connection, text=label)


def make_root():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)    # sharp text when scaled
    except (AttributeError, OSError):
        pass
    return tk.Tk()


def main():
    root = make_root()
    app = App(root)
    root.after(300, app.check_connection)    # read-only
    root.mainloop()


if __name__ == "__main__":
    main()
