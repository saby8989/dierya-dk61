"""Layout, design files, apply order and the page-to-Python bridge. Runs on any
Python without extra packages. Nothing is sent to the keyboard."""
import tempfile
import threading
import unittest
from pathlib import Path

from dk61 import actions, guide, layout, lighting, presets
from dk61.bridge import Bridge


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


def wire(rgb="0000ff"):
    return {str(i): rgb for i in range(61)}


class LayoutAndFileTests(unittest.TestCase):
    def test_layout_matches_lit_slots_and_rows_are_equal_width(self):
        self.assertEqual(layout.KEY_COUNT, lighting.KEY_SLOTS)
        self.assertEqual([k[0] for k in layout.keys()], list(range(61)))
        for row in layout.ROWS:
            self.assertEqual(sum(width for _, width in row), 15)
        labels = {k[0]: k[1] for k in layout.keys()}
        self.assertEqual([labels[i] for i in (0, 16, 29, 30, 31, 56, 60)],
                         ["Esc", "W", "A", "S", "D", "Space", "Fn"])
        self.assertEqual(layout.GROUPS["WASD"], [16, 29, 30, 31])
        self.assertEqual(len(layout.GROUPS["Letters"]), 26)
        self.assertEqual(len(layout.GROUPS["Numbers"]), 10)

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

    def test_effects_use_the_same_command_order(self):
        for name, size in (("breathing", 570), ("rainbow", 730)):
            FakeKeyboard.log = []
            actions.apply_effect(name, (0, 0, 255), keyboard_class=FakeKeyboard)
            self.assertEqual(FakeKeyboard.log,
                             [(0x21, 1, 0, 6), (0x27, 1, size, 0), (0x0B, 1, 0, 0)])
        with self.assertRaises(ValueError):
            actions.apply_effect("wave", keyboard_class=FakeKeyboard)

    def test_wrong_model_changes_nothing(self):
        FakeKeyboard.supported = False
        with self.assertRaises(IOError):
            actions.apply_lighting({}, keyboard_class=FakeKeyboard)
        self.assertEqual(FakeKeyboard.log, [])


class GuideTests(unittest.TestCase):
    def test_every_entry_says_where_it_came_from(self):
        combos = []
        for section in guide.SECTIONS:
            for row in section["rows"]:
                self.assertIn(row["source"], guide.SOURCES)
                self.assertTrue(row["keys"] and row["action"])
                combos.append("+".join(row["keys"]))
        self.assertEqual(len(combos), len(set(combos)))
        self.assertIn("not the printed manual", guide.NOTE)


class BridgeTests(unittest.TestCase):
    def test_only_these_methods_are_exposed_to_the_page(self):
        public = {n for n in dir(Bridge()) if not n.startswith("_")}
        self.assertEqual(public, {"get_layout", "check", "apply", "apply_effect",
                                  "save_design", "open_design"})

    def test_effects_are_validated(self):
        sent = []
        bridge = Bridge(effect=lambda *a: sent.append(a))
        self.assertTrue(bridge.apply_effect("breathing", "ff8000")["ok"])
        self.assertTrue(bridge.apply_effect("rainbow", "junk")["ok"])
        for bad in (("wave",), (None,), ([],), ("breathing",), ("breathing", 5),
                    ("breathing", "red"), ("breathing", "000000")):
            self.assertFalse(bridge.apply_effect(*bad)["ok"], bad)
        self.assertEqual(sent, [("breathing", (255, 128, 0)), ("rainbow", None)])

    def test_apply_converts_and_sends_the_design(self):
        sent = []
        self.assertTrue(Bridge(apply=sent.append).apply(wire("ff8000"))["ok"])
        self.assertEqual(sent, [{i: (255, 128, 0) for i in range(61)}])

    def test_apply_rejects_bad_input_without_sending(self):
        sent = []
        bridge = Bridge(apply=sent.append)
        twice = wire()
        del twice["1"]
        twice["00"] = "ff0000"
        out_of_range = wire()
        del out_of_range["0"]
        out_of_range["61"] = "ff0000"
        for bad in (None, [], "x", {}, {"0": "ff0000"}, wire("red"), wire(5),
                    twice, out_of_range):
            result = bridge.apply(bad)
            self.assertFalse(result["ok"], bad)
        self.assertEqual(sent, [])

    def test_errors_become_messages(self):
        def broken(*_):
            raise IOError("unplugged")
        bridge = Bridge(apply=broken, check=broken)
        self.assertEqual(bridge.apply(wire()), {"ok": False, "message": "unplugged"})
        self.assertEqual(bridge.check()["message"], "unplugged")
        self.assertTrue(Bridge(apply=lambda c: None).apply(wire())["ok"])

    def test_only_one_keyboard_job_at_a_time(self):
        started, release, sent = threading.Event(), threading.Event(), []

        def slow(design):
            started.set()
            release.wait(5)
            sent.append(design)

        bridge = Bridge(apply=slow, check=lambda: {"supported": True})
        worker = threading.Thread(target=bridge.apply, args=(wire(),))
        worker.start()
        self.assertTrue(started.wait(5))
        self.assertTrue(bridge.apply(wire())["busy"])
        self.assertTrue(bridge.check()["busy"])
        release.set()
        worker.join(5)
        self.assertEqual(len(sent), 1)
        self.assertTrue(bridge.check()["ok"])

    def test_save_open_and_cancel(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder, "d.json"))
            bridge = Bridge(dialog=lambda kind: path)
            self.assertTrue(bridge.save_design(wire("123456"))["ok"])
            self.assertEqual(bridge.open_design(),
                             {"ok": True, "colors": wire("123456")})
        cancelled = Bridge(dialog=lambda kind: None)
        self.assertTrue(cancelled.save_design(wire())["cancelled"])
        self.assertTrue(cancelled.open_design()["cancelled"])


if __name__ == "__main__":
    unittest.main()
