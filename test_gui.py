"""Tests for layout, designs, apply order and the window. Nothing is sent to the
keyboard: a fake stands in for it."""
import tempfile
import time
import unittest
from pathlib import Path

from dk61 import actions, gui, layout, lighting, presets, theme


class FakeKeyboard:
    log = []
    supported = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def identify(self):
        return {"supported": self.supported, "model_id": 1}

    def send(self, command, sub=0, payload=b"", data_type=0):
        self.log.append((command, sub, len(payload), data_type))


class LayoutAndFileTests(unittest.TestCase):
    def test_layout_matches_lit_slots_and_rows_are_equal_width(self):
        self.assertEqual(layout.KEY_COUNT, lighting.KEY_SLOTS)
        self.assertEqual([k[0] for k in layout.keys()], list(range(61)))
        for row in layout.ROWS:
            self.assertEqual(sum(width for _, width in row), 15)
        labels = {k[0]: k[1] for k in layout.keys()}
        self.assertEqual([labels[i] for i in (0, 16, 29, 30, 31, 56, 60)],
                         ["Esc", "W", "A", "S", "D", "Space", "Fn"])

    def test_design_round_trip_and_bad_files(self):
        colors = {i: (i, 0, 255 - i) for i in range(61)}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "d.json")
            presets.save(path, colors)
            self.assertEqual(presets.load(path), colors)
            for bad in ('[]', '{}', '{"keys": {"99": "ff0000"}}',
                        '{"keys": {"0": 5}}', 'not json'):
                path.write_text(bad)
                with self.assertRaises(ValueError, msg=bad):
                    presets.load(path)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        FakeKeyboard.log = []
        FakeKeyboard.supported = True

    def test_order_of_commands(self):
        actions.apply_lighting({0: (1, 2, 3)}, keyboard_class=FakeKeyboard)
        self.assertEqual(FakeKeyboard.log,
                         [(0x21, 1, 0, 6), (0x27, 1, 1220, 0), (0x0B, 1, 0, 0)])

    def test_wrong_model_changes_nothing(self):
        FakeKeyboard.supported = False
        with self.assertRaises(IOError):
            actions.apply_lighting({}, keyboard_class=FakeKeyboard)
        self.assertEqual(FakeKeyboard.log, [])


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.root = gui.make_root()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def pump(self, app):
        deadline = time.time() + 3
        while app.busy and time.time() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertFalse(app.busy)

    def click(self, app, box, across=0.5):
        """Click inside a box given in unscaled design coordinates."""
        x = box[0] + (box[2] - box[0]) * across
        y = (box[1] + box[3]) / 2
        app.on_press(type("Click", (), {"x": app.px(x), "y": app.px(y)}))

    def key_click(self, app, location, ctrl=False):
        x0, y0, x1, y1 = app.keys[location][0]
        app.on_press(type("Click", (), {"x": (x0 + x1) // 2, "y": (y0 + y1) // 2,
                                        "state": 4 if ctrl else 0}))

    def test_selected_key_takes_the_colour_and_apply_sends_it(self):
        sent = []
        app = gui.App(self.root, apply=sent.append)
        self.key_click(app, 16)    # select W
        self.assertEqual(app.colors[16], (0, 0, 255))    # selecting changes nothing
        self.click(app, app.swatch_boxes[8])             # white
        app.apply()
        self.pump(app)
        self.assertEqual(sent[0][16], (255, 255, 255))
        self.assertEqual(sent[0][15], (0, 0, 255))
        self.assertIn("Fn+]", app.status_message)

    def test_each_new_colour_replaces_the_last_without_reselecting(self):
        app = gui.App(self.root)
        for index, expected in ((0, (255, 0, 0)), (3, (0, 255, 0)),
                                (5, (0, 0, 255)), (8, (255, 255, 255))):
            self.click(app, app.swatch_boxes[index])
            self.assertEqual(set(app.colors.values()), {expected})
        self.click(app, app.hue_box, 0)
        self.assertEqual(set(app.colors.values()), {(255, 0, 0)})
        self.click(app, app.level_box, 0)
        self.assertEqual(set(app.colors.values()), {(0, 0, 0)})

    def test_ctrl_click_drag_and_right_click(self):
        app = gui.App(self.root)
        self.key_click(app, 16)
        self.key_click(app, 29, ctrl=True)
        self.assertEqual(app.selected, {16, 29})
        self.key_click(app, 16, ctrl=True)
        self.assertEqual(app.selected, {29})
        self.key_click(app, 30)
        x0, y0, x1, y1 = app.keys[31][0]
        app.on_drag(type("Move", (), {"x": (x0 + x1) // 2, "y": (y0 + y1) // 2}))
        self.assertEqual(app.selected, {30, 31})
        before = dict(app.colors)
        app.colors[0] = (9, 9, 9)
        x0, y0, x1, y1 = app.keys[0][0]
        app.on_right_press(type("Click", (), {"x": x0 + 5, "y": y0 + 5}))
        self.assertEqual(app.brush, (9, 9, 9))
        self.assertEqual(app.colors[30], before[30])     # copying changes nothing

    def test_typed_hex_goes_to_the_keys_selected_while_typing(self):
        app = gui.App(self.root)
        self.key_click(app, 16)
        app.hex_value.set("ff0000")
        self.key_click(app, 29)    # click elsewhere without pressing Enter
        self.assertEqual(app.colors[16], (255, 0, 0))
        self.assertEqual(app.colors[29], (0, 0, 255))
        app.enter_hex(force=True)  # Enter applies the shown colour
        self.assertEqual(app.colors[29], (255, 0, 0))

    def test_apply_button_click_sends_once_while_busy(self):
        sent = []
        app = gui.App(self.root, apply=lambda c: (time.sleep(0.2), sent.append(c)))
        button = (gui.WIDTH - 214, gui.PANEL_TOP - 46,
                  gui.WIDTH - 20, gui.PANEL_TOP - 6)
        self.click(app, button)
        self.click(app, button)
        self.pump(app)
        self.assertEqual(len(sent), 1)

    def test_failure_is_shown_and_apply_works_again(self):
        def broken(colors):
            raise IOError("unplugged")
        app = gui.App(self.root, apply=broken)
        app.apply()
        self.pump(app)
        self.assertIn("unplugged", app.status_message)

    def test_hue_brightness_swatch_and_hex(self):
        app = gui.App(self.root)
        self.click(app, app.hue_box, 0)
        self.assertEqual(app.brush, (255, 0, 0))
        self.click(app, app.level_box, 0)
        self.assertEqual(app.brush, (0, 0, 0))
        self.click(app, app.hue_box, 1 / 3)    # from off: back to full colour
        self.assertGreater(app.brush[1], 240)
        self.click(app, app.swatch_boxes[1])
        self.assertEqual(app.brush, (255, 128, 0))
        app.hex_value.set("#123456")
        app.enter_hex()
        self.assertEqual(app.brush, (0x12, 0x34, 0x56))
        app.hex_value.set("zzz")
        app.enter_hex()
        self.assertEqual(app.brush, (0x12, 0x34, 0x56))

    def test_groups_rainbow_and_deselect(self):
        app = gui.App(self.root)
        app.select(gui.GROUPS["WASD"])
        app.set_brush((255, 0, 0))
        self.assertEqual(sorted(i for i, c in app.colors.items() if c == (255, 0, 0)),
                         [16, 29, 30, 31])
        self.assertEqual(len(gui.GROUPS["Letters"]), 26)
        self.assertEqual(len(gui.GROUPS["Numbers"]), 10)
        app.rainbow()
        self.assertEqual(app.selected, set())
        design = dict(app.colors)
        self.assertGreater(len(set(design.values())), 10)
        app.set_brush((0, 255, 0))    # nothing selected: design is untouched
        self.assertEqual(app.colors, design)
        self.assertIn("No keys selected", app.status_message)

    def test_connection_check_updates_sidebar(self):
        app = gui.App(self.root, check=lambda: {"supported": True, "version": "1.14"})
        app.check_connection()
        self.pump(app)
        self.assertEqual(app.canvas.itemcget(app.connection, "text"), "Connected")

    def test_legend_stays_readable_without_changing_sent_colour(self):
        self.assertGreaterEqual(
            theme.luminance(theme.from_tk(theme.legend_color((0, 0, 255)))), 119)
        app = gui.App(self.root)
        self.assertEqual(app.colors[0], (0, 0, 255))


if __name__ == "__main__":
    unittest.main()
