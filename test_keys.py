"""Key remapping: safety limits, packet format, apply order and the bridge. Runs
on any Python without extra packages. Nothing is sent to the keyboard."""
import struct
import tempfile
import unittest
from pathlib import Path

from dk61 import actions, keycodes, keymap, layout, protocol as p
from dk61.bridge import Bridge

SLOTS = 112    # what the DK61 here reports; the app always asks the keyboard
BUILT_IN = 0xFFFFFFFF


def values(payload):
    return struct.unpack(f"<{len(payload) // 4}I", payload)


def with_value(value, slot=10, slots=SLOTS):
    table = [BUILT_IN] * slots
    table[slot] = value
    return struct.pack(f"<{slots}I", *table)


class KeyCodeTests(unittest.TestCase):
    def test_values_match_gk6x(self):
        self.assertEqual(keycodes.value_for("key.a"), 0x02000400)
        self.assertEqual(keycodes.value_for("key.q"), 0x02001400)
        self.assertEqual(keycodes.value_for("key.1"), 0x02001E00)
        self.assertEqual(keycodes.value_for("key.0"), 0x02002700)
        self.assertEqual(keycodes.value_for("key.f12"), 0x02004500)
        self.assertEqual(keycodes.value_for("key.f13"), 0x02006800)
        self.assertEqual(keycodes.value_for("key.c", ["ctrl"]), 0x02000601)    # Copy
        self.assertEqual(keycodes.value_for("key.v", ["ctrl"]), 0x02001901)    # Paste
        self.assertEqual(keycodes.value_for("mod.lshift"), 0x02000002)
        self.assertEqual(keycodes.value_for("media.play"), 0x030000CD)
        self.assertEqual(keycodes.value_for("mouse.left"), 0x01010001)
        self.assertEqual(keycodes.value_for("none"), 0x02000000)

    def test_every_offered_action_passes_the_safety_list(self):
        ids = [item[0] for _, _, entries in keycodes.GROUPS for item in entries]
        self.assertEqual(len(ids), len(set(ids)))
        for action, (_, value, combines) in keycodes.ACTIONS.items():
            self.assertTrue(keycodes.is_allowed(value), action)
            if combines:
                self.assertTrue(keycodes.is_allowed(
                    keycodes.value_for(action, ["ctrl", "shift", "alt", "win"])))

    def test_dangerous_and_unknown_values_are_rejected(self):
        bad = [0, 1, 0xFFFFFFFE,
               *range(0x0A070000, 0x0A070010),    # temporary layer switches
               *range(0x0A060000, 0x0A060005),    # layer buttons
               0x0A020002, 0x0A020007, 0x0A020008,    # lock and Bluetooth toggles
               0x0A010000,                        # macros: not supported yet
               0x09010010, 0x09060002,            # lighting controls
               0x02006600, 0x02FF0000, 0x02010400, 0x03000001, 0x01010020]
        for value in bad:
            self.assertFalse(keycodes.is_allowed(value), hex(value))

    def test_bad_modifiers(self):
        for args in (("media.play", ["ctrl"]), ("key.a", ["hyper"]),
                     ("key.a", [1]), ("nope", []), (None, [])):
            with self.assertRaises(ValueError, msg=args):
                keycodes.value_for(*args)


class KeyPacketTests(unittest.TestCase):
    def test_only_layers_1_to_3_and_only_the_normal_keys(self):
        table = with_value(keycodes.value_for("key.b"))
        built = set()
        for sub in range(256):
            try:
                p.build_reports(0x22, sub, table)
            except p.BlockedCommand:
                continue
            built.add(sub)
        self.assertEqual(built, {2, 3, 4})
        for command in (0x23, 0x24, 0x25, 0x26, 0x31):
            with self.assertRaises(p.BlockedCommand):
                p.build_reports(command, 2, table)

    def test_unsafe_tables_are_blocked(self):
        for table in (b"",
                      with_value(0x0A070002),
                      with_value(0x0A060002),
                      with_value(keycodes.value_for("key.a"), slot=p.FN_SLOT),
                      bytes(4 * SLOTS),
                      with_value(BUILT_IN)[:-1],
                      with_value(BUILT_IN, slots=62),
                      with_value(BUILT_IN, slots=1025)):
            with self.assertRaises(p.BlockedCommand):
                p.build_reports(0x22, 2, table)

    def test_key_writes_put_the_chunk_length_in_byte_5(self):
        """GK6X: offset in bytes 3-4, length in byte 5 for keys, 6 for lighting."""
        table = with_value(keycodes.value_for("key.b"), slot=62)
        reports = p.build_reports(0x22, 3, table)
        # 448 bytes is exactly 8 chunks; like GK6X, an empty ninth one follows.
        self.assertEqual((len(reports), reports[-1][5]), (9, 0))
        rebuilt = b""
        for report in reports:
            self.assertEqual(report[:3], bytes([0, 0x22, 3]))
            self.assertEqual(report[3] | report[4] << 8, len(rebuilt))
            self.assertEqual(report[6], 0)
            rebuilt += report[9:9 + report[5]]
            blank = bytearray(report[1:])
            blank[6:8] = b"\0\0"
            self.assertEqual(p.crc16(blank), report[7] | report[8] << 8)
        self.assertEqual(rebuilt, table)
        lighting = p.build_reports(0x27, 1, bytes(100))
        self.assertEqual([(r[5], r[6]) for r in lighting], [(0, 56), (0, 44)])


class TableTests(unittest.TestCase):
    def test_logic_codes_cover_every_key_once(self):
        self.assertEqual(len(layout.LOGIC_CODES), layout.KEY_COUNT)
        self.assertEqual(len(set(layout.LOGIC_CODES)), layout.KEY_COUNT)
        self.assertEqual(max(layout.LOGIC_CODES) + 1, p.KEY_SLOTS_MIN)
        self.assertEqual(layout.LOGIC_CODES[layout.FN_LOCATION], p.FN_SLOT)
        # Esc, W, A, S, D, Space
        self.assertEqual([layout.LOGIC_CODES[i] for i in (0, 16, 29, 30, 31, 56)],
                         [47, 32, 10, 28, 13, 50])

    def test_table_changes_only_the_listed_keys(self):
        table = values(keymap.table({29: ("key.b", ()), 0: ("key.c", ("ctrl",))}, SLOTS))
        self.assertEqual(len(table), SLOTS)
        self.assertEqual({i: v for i, v in enumerate(table) if v != BUILT_IN},
                         {10: 0x02000500, 47: 0x02000601})
        self.assertEqual(set(values(keymap.table({}, SLOTS))), {BUILT_IN})

    def test_table_refuses_fn_and_odd_sizes(self):
        for remaps, slots in (({60: ("key.a", ())}, SLOTS), ({61: ("key.a", ())}, SLOTS),
                              ({-1: ("key.a", ())}, SLOTS), ({}, 0), ({}, 62)):
            with self.assertRaises(ValueError):
                keymap.table(remaps, slots)

    def test_page_data_is_validated(self):
        good = {"29": {"action": "key.b", "mods": ["shift", "ctrl", "ctrl"]},
                "13": {"action": "media.mute"}}
        self.assertEqual(keymap.parse_layer(good),
                         {29: ("key.b", ("ctrl", "shift")), 13: ("media.mute", ())})
        entry = {"action": "key.a", "mods": []}
        for bad in (None, [], {"60": entry}, {"61": entry}, {"-1": entry},
                    {"029": entry}, {"x": entry}, {29: entry}, {"²": entry},
                    {"1": "key.a"}, {"1": {}}, {"1": {"action": "0x0A070002"}},
                    {"1": {"action": ["key.a"]}},
                    {"1": {"action": "key.a", "mods": "ctrl"}},
                    {"1": {"action": "media.play", "mods": ["ctrl"]}}):
            with self.assertRaises(ValueError, msg=bad):
                keymap.parse_layer(bad)

    def test_key_files_round_trip_and_bad_files(self):
        layers = {1: {29: ("key.b", ("ctrl",))}, 2: {}, 3: {0: ("none", ())}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "k.json")
            keymap.save(path, layers)
            self.assertEqual(keymap.load(path), layers)
            for bad in ('[]', '{}', 'not json', '{"keys": {}}',
                        '{"dk61_keys": 1, "layers": {"4": {}}}',
                        '{"dk61_keys": 2, "layers": {}}'):
                path.write_text(bad)
                with self.assertRaises(ValueError, msg=bad):
                    keymap.load(path)


class FakeKeyboard:
    log = []
    slots = SLOTS
    supported = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def identify(self):
        return {"supported": self.supported, "model_id": 1, "key_slots": self.slots}

    def send(self, command, sub=0, payload=b"", data_type=0):
        p.build_reports(command, sub, payload, data_type)    # the real safety checks
        self.log.append((command, sub, payload, data_type))


class ApplyKeyTests(unittest.TestCase):
    def setUp(self):
        FakeKeyboard.log = []
        FakeKeyboard.slots = SLOTS
        FakeKeyboard.supported = True

    def test_order_and_layer_numbers(self):
        actions.apply_keys(1, {29: ("key.b", ())}, keyboard_class=FakeKeyboard)
        self.assertEqual([(c, s, len(d), t) for c, s, d, t in FakeKeyboard.log],
                         [(0x21, 2, 0, 1), (0x22, 2, 4 * SLOTS, 0), (0x0B, 2, 0, 0)])

    def test_reset_writes_only_built_in_keys(self):
        actions.reset_keys(3, keyboard_class=FakeKeyboard)
        clear, write, select = FakeKeyboard.log
        self.assertEqual((clear[:2], write[:2], select[:2]),
                         ((0x21, 4), (0x22, 4), (0x0B, 4)))
        self.assertEqual(set(values(write[2])), {BUILT_IN})

    def test_nothing_is_erased_when_a_check_fails(self):
        for layer in (0, 4, "1", None):
            with self.assertRaises(ValueError):
                actions.apply_keys(layer, {}, keyboard_class=FakeKeyboard)
        with self.assertRaises(ValueError):
            actions.apply_keys(1, {60: ("key.a", ())}, keyboard_class=FakeKeyboard)
        for slots in (0, 62, 5000):
            FakeKeyboard.slots = slots
            with self.assertRaises(ValueError):
                actions.apply_keys(1, {}, keyboard_class=FakeKeyboard)
        FakeKeyboard.slots = SLOTS
        FakeKeyboard.supported = False
        with self.assertRaises(IOError):
            actions.apply_keys(1, {}, keyboard_class=FakeKeyboard)
        self.assertEqual(FakeKeyboard.log, [])


class KeyBridgeTests(unittest.TestCase):
    def test_apply_validates_before_sending(self):
        sent = []
        bridge = Bridge(remap=lambda *a: sent.append(a))
        self.assertTrue(bridge.apply_keys(2, {"29": {"action": "key.b"}})["ok"])
        for layer, changes in ((0, {}), (4, {}), (True, {}), ("1", {}), (1.0, {}),
                               (1, None), (1, {"60": {"action": "key.a"}})):
            self.assertFalse(bridge.apply_keys(layer, changes)["ok"], (layer, changes))
        self.assertEqual(sent, [(2, {29: ("key.b", ())})])

    def test_save_open_and_cancel(self):
        wire = {"1": {"29": {"action": "key.b", "mods": ["ctrl"]}}, "2": {}, "3": {}}
        kinds = []
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder, "k.json"))
            bridge = Bridge(dialog=lambda kind: kinds.append(kind) or path)
            self.assertTrue(bridge.save_keys(wire)["ok"])
            self.assertEqual(bridge.open_keys(), {"ok": True, "layers": wire})
        self.assertEqual(kinds, ["save-keys", "open-keys"])
        cancelled = Bridge(dialog=lambda kind: None)
        self.assertTrue(cancelled.save_keys(wire)["cancelled"])
        self.assertTrue(cancelled.open_keys()["cancelled"])


if __name__ == "__main__":
    unittest.main()
