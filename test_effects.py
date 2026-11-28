"""The animations: limits, settings checks, preview and the bridge. Runs on any
Python without extra packages. Nothing is sent to the keyboard."""
import hashlib
import itertools
import struct
import tempfile
import unittest
from pathlib import Path

from dk61 import effects, layout, lighting, protocol as p
from dk61.bridge import Bridge

ALL_BLUE = {str(i): "0000ff" for i in range(61)}


def spec(name, **changes):
    """An effect with its default settings, orange where it takes a color."""
    meta = next(e for e in effects.catalog() if e["id"] == name)
    made = {"name": name, **meta["defaults"]}
    if "color" in meta["settings"] or made.get("paint") == "one":
        made["color"] = "ff5000"
    if "design" in meta["settings"]:
        made["design"] = dict(ALL_BLUE)
    made.update(changes)
    if made.get("paint") == "gradient":
        made.setdefault("color", "ff5000")
        made.setdefault("color2", "0000ff")
    if made.get("paint") == "design":
        made.pop("color", None)
        made.setdefault("design", dict(ALL_BLUE))
    return made


def read(payload):
    """(frame key sets, color settings as (kind, keys, rgb, step)) from an upload."""
    start, records, params_at, count = struct.unpack_from("<4i", payload)

    def keys(mask):
        bits = int.from_bytes(mask, "little")
        return {i for i in range(176) if bits >> i & 1}

    frames = [keys(payload[start + 26 * i + 4:start + 26 * i + 26])
              for i in range(records)]
    params = []
    for i in range(count):
        block = payload[params_at + 32 * i:params_at + 32 * i + 32]
        params.append((block[0], keys(block[2:24]), tuple(block[24:27]),
                       struct.unpack_from("<H", block, 28)[0]))
    return frames, params


class TestedOnTheKeyboardTests(unittest.TestCase):
    """These four were seen working on the keyboard, so their bytes are pinned."""

    def test_bytes_are_unchanged(self):
        def digest(data):
            return hashlib.sha256(data).hexdigest()[:16]

        self.assertEqual(digest(effects.payload(spec("breathing", color="0000ff"))),
                         "a438ce03cd8d54d2")
        self.assertEqual(digest(effects.payload(spec("rainbow"))), "b3092c1e3eb72814")
        self.assertEqual(digest(effects.payload(spec("wave", speed=4))),
                         "a7a754824f67fe1a")
        self.assertEqual(digest(effects.payload(spec("sweep"))), "354df75b0b0d63a9")


class LimitTests(unittest.TestCase):
    def test_every_setting_combination_at_its_extremes_can_be_sent(self):
        built = 0
        for name, (_, _, settings, _) in effects.EFFECTS.items():
            choices = {}
            for setting in settings:
                if setting in effects.NUMBERS:
                    choices[setting] = effects.NUMBERS[setting]
                elif setting == "direction":
                    choices[setting] = tuple(lighting.WAVE_DIRECTIONS)
                elif setting == "reverse":
                    choices[setting] = (False, True)
                elif setting == "paint":
                    choices[setting] = tuple(effects.PAINTS)
            for values in itertools.product(*choices.values()):
                chosen = spec(name, **dict(zip(choices, values)))
                data = effects.payload(chosen)
                self.assertLess(len(data), 0x10000, chosen["name"])
                p.build_reports(0x27, p.LAYER_BASE, data)
                frames, params = read(data)
                self.assertLessEqual(len(params), lighting.MAX_PARAMS)
                colored = set().union(*(keys for _, keys, _, _ in params))
                for frame in frames:
                    self.assertLessEqual(frame, colored, "a lit key has no color")
                built += 1
        self.assertEqual(built, 224)

    def test_too_many_colors_is_refused_with_a_clear_message(self):
        design = {str(i): "%02x0000" % (i + 1) for i in range(61)}
        for chosen in (spec("glow", design=design),
                       spec("sweep", paint="design", design=design)):
            with self.assertRaisesRegex(ValueError, "22 colors or fewer"):
                effects.payload(chosen)
        limit = {str(i): "%02x0000" % (i % 22 + 1) for i in range(61)}
        effects.payload(spec("glow", design=limit))

    def test_off_keys_are_left_out_of_animations(self):
        design = {str(i): "000000" for i in range(61)}
        design.update({"29": "ff0000", "30": "00ff00"})
        for name in ("sweep", "scanner", "fill", "twinkle", "glow"):
            chosen = (spec(name, design=design) if name == "glow"
                      else spec(name, paint="design", design=design))
            frames, params = read(effects.payload(chosen))
            self.assertEqual(set().union(*(k for _, k, _, _ in params)), {29, 30})
            self.assertLessEqual(set().union(*frames), {29, 30}, name)

    def test_all_off_is_refused(self):
        off = {str(i): "000000" for i in range(61)}
        for chosen in (spec("glow", design=off), spec("sweep", color="000000"),
                       spec("breathing", color="000000"),
                       spec("shift", color="000000")):
            with self.assertRaises(ValueError, msg=chosen["name"]):
                effects.payload(chosen)


class MotionTests(unittest.TestCase):
    def columns(self, frame):
        spots = lighting._positions("horizontal", False)
        return sorted({spots[k] for k in frame})

    def test_sweep_goes_right_and_reverse_goes_left(self):
        frames, _ = read(effects.payload(spec("sweep", speed=10)))
        self.assertEqual(self.columns(frames[0]), [0])
        self.assertEqual(self.columns(frames[-1]), [14])
        frames, _ = read(effects.payload(spec("sweep", speed=10, reverse=True)))
        self.assertEqual(self.columns(frames[0]), [14])

    def test_scanner_comes_back_without_repeating_the_ends(self):
        frames, _ = read(effects.payload(spec("scanner", speed=10, width=1)))
        fronts = [self.columns(f)[-1] for f in frames if f]
        self.assertEqual(fronts, list(range(15)) + list(range(13, 0, -1)))

    def test_fill_grows_then_empties(self):
        frames, _ = read(effects.payload(spec("fill", speed=10)))
        sizes = [len(f) for f in frames]
        self.assertEqual((len(frames), sizes[14], sizes[-1]), (30, 61, 0))
        self.assertEqual(sizes[:15], sorted(sizes[:15]))

    def test_speed_changes_how_long_each_frame_lasts(self):
        fast = len(read(effects.payload(spec("sweep", speed=10)))[0])
        slow = len(read(effects.payload(spec("sweep", speed=1)))[0])
        self.assertEqual(slow, fast * 10)

    def test_twinkle_sends_the_same_bytes_every_time(self):
        chosen = spec("twinkle", density=3)
        self.assertEqual(effects.payload(chosen), effects.payload(chosen))
        frames, _ = read(effects.payload(spec("twinkle", speed=10, density=3)))
        self.assertEqual({len(f) for f in frames}, {12})

    def test_color_choices(self):
        _, params = read(effects.payload(spec("sweep", paint="gradient")))
        self.assertEqual(len(params), 15)
        by_key = {k: rgb for _, keys, rgb, _ in params for k in keys}
        self.assertEqual((by_key[0], by_key[13]), ((255, 80, 0), (0, 0, 255)))
        # Reversing the motion leaves the colors where they are.
        _, back = read(effects.payload(spec("sweep", paint="gradient", reverse=True)))
        self.assertEqual({k: rgb for _, keys, rgb, _ in back for k in keys}, by_key)


class SettingTests(unittest.TestCase):
    def test_bad_settings_are_rejected(self):
        good = spec("sweep")
        bad = [None, [], "sweep", {}, {"name": "nope"}, {"name": ["sweep"]},
               {**good, "extra": 1}, {k: v for k, v in good.items() if k != "width"}]
        for key, values in (("speed", (0, 11, True, 5.0, "5", None, float("nan"))),
                            ("width", (0, 7)), ("direction", ("up", None, ["x"])),
                            ("reverse", (0, 1, "yes", None)),
                            ("paint", ("rainbow", None, [])),
                            ("color", ("red", 5, None))):
            bad += [{**good, key: value} for value in values]
        bad += [spec("sweep", paint="design", design={"0": "ff0000"}),
                spec("glow", design={**ALL_BLUE, "0": "red"}),
                {**spec("sweep", paint="gradient"), "design": ALL_BLUE}]
        for chosen in bad:
            with self.assertRaises(ValueError, msg=repr(chosen)):
                effects.payload(chosen)

    def test_files_round_trip_and_bad_files(self):
        chosen = spec("scanner", paint="gradient", reverse=True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "e.json")
            effects.save(path, chosen)
            self.assertEqual(effects.load(path), chosen)
            for bad in ("[]", "{}", "not json", '{"dk61_effect": 2}',
                        '{"dk61_effect": 1, "effect": {"name": "nope"}}'):
                path.write_text(bad)
                with self.assertRaises(ValueError, msg=bad):
                    effects.load(path)


class PreviewTests(unittest.TestCase):
    def test_preview_matches_what_is_sent(self):
        for name in effects.EFFECTS:
            chosen = spec(name)
            shown = effects.preview(chosen)
            frames, params = read(effects.payload(chosen))
            colored = {k for _, keys, _, _ in params for k in keys if k < 61}
            self.assertEqual({int(k) for k in shown["colors"]}, colored, name)
            if shown["kind"] == "frames":
                sent = [sorted(f) for f in frames]
                drawn = [sorted(f["keys"]) for f in shown["frames"]
                         for _ in range(f["ticks"])]
                self.assertEqual(drawn, sent, name)
            else:
                self.assertEqual(shown["step"], max(s for *_, s in params), name)


class BridgeEffectTests(unittest.TestCase):
    def test_apply_checks_before_sending(self):
        sent = []
        bridge = Bridge(effect=sent.append)
        self.assertTrue(bridge.apply_effect(spec("wave"))["ok"])
        design = {str(i): "%02x0000" % (i + 1) for i in range(61)}
        for bad in (None, "wave", {"name": "wave"}, spec("glow", design=design)):
            self.assertFalse(bridge.apply_effect(bad)["ok"], bad)
        self.assertEqual(sent, [spec("wave")])

    def test_preview_and_gradient(self):
        bridge = Bridge()
        self.assertEqual(bridge.preview_effect(spec("sweep"))["kind"], "frames")
        self.assertFalse(bridge.preview_effect({"name": "nope"})["ok"])
        result = bridge.gradient("ff0000", "0000ff", "horizontal")
        self.assertEqual((result["colors"]["0"], result["colors"]["13"],
                          len(result["colors"])), ("ff0000", "0000ff", layout.KEY_COUNT))
        for bad in (("red", "0000ff", "horizontal"), (None, None, None),
                    ("ff0000", "0000ff", "up"), ("ff0000", "0000ff", ["x"])):
            self.assertFalse(bridge.gradient(*bad)["ok"], bad)

    def test_save_open_and_cancel(self):
        kinds = []
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder, "e.json"))
            bridge = Bridge(dialog=lambda kind: kinds.append(kind) or path)
            self.assertTrue(bridge.save_effect(spec("fill"))["ok"])
            self.assertEqual(bridge.open_effect(),
                             {"ok": True, "effect": spec("fill")})
        self.assertEqual(kinds, ["save-effect", "open-effect"])
        cancelled = Bridge(dialog=lambda kind: None)
        self.assertTrue(cancelled.save_effect(spec("fill"))["cancelled"])
        self.assertTrue(cancelled.open_effect()["cancelled"])


if __name__ == "__main__":
    unittest.main()
