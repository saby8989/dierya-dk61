"""Offline tests: no keyboard needed.  Run:  python -m unittest -v"""
import struct
import unittest

from dk61 import lighting, protocol as p


class ProtocolTests(unittest.TestCase):
    def test_crc_standard_vector(self):
        self.assertEqual(p.crc16(b"123456789"), 0x29B1)

    def test_crc_matches_reply_captured_from_this_keyboard(self):
        head = bytes.fromhex("0108010000008F551F002627FFFF19DF")
        packet = p.parse_reply(b"\0" + head + bytes(48))
        self.assertEqual(struct.unpack_from("<I", packet, 8)[0], 656801823)

    def test_corrupt_reply_rejected(self):
        with self.assertRaises(IOError):
            p.parse_reply(bytes(65))

    def test_only_allow_listed_commands_can_be_built(self):
        """Try every command, subcommand and the interesting data types."""
        built = set()
        for command in range(256):
            for sub in range(256):
                for data_type in range(8):
                    try:
                        p.build_reports(command, sub, data_type=data_type)
                    except p.BlockedCommand:
                        continue
                    built.add((command, sub, data_type))
        layers = range(1, 5)
        expected = {(1, s, 0) for s in (1, 8, 9)}
        expected |= {(c, n, 0) for c in (0x0B, 0x27) for n in layers}
        expected |= {(0x21, n, 6) for n in layers}
        expected |= {(0x21, n, 1) for n in (2, 3, 4)}    # keys: never the base
        # 0x22 is absent because it is refused without a safe key table.
        self.assertEqual(built, expected)

    def test_clear_packet(self):
        report, = p.build_reports(0x21, 4, data_type=6)
        self.assertEqual(report[:7], bytes([0, 0x21, 4, 6, 0, 0, 0]))
        self.assertEqual(report[9:], bytes(56))

    def test_chunking_reassembles_payload(self):
        payload = lighting.solid_payload((255, 0, 0))
        reports = p.build_reports(0x27, 4, payload)
        self.assertEqual(len(reports), 22)
        rebuilt = b""
        for report in reports:
            self.assertEqual(len(report), 65)
            self.assertEqual(report[3] | report[4] << 8, len(rebuilt))
            rebuilt += report[9:9 + report[6]]
            blank = bytearray(report[1:])
            blank[6:8] = b"\0\0"
            self.assertEqual(p.crc16(blank), report[7] | report[8] << 8)
        self.assertEqual(rebuilt, payload)
        self.assertEqual(reports[-1][6], 44)


class LightingTests(unittest.TestCase):
    def test_static_layout(self):
        payload = lighting.static_payload({0: (1, 2, 3), 5: (0, 0, 0)})
        self.assertEqual(len(payload), 1220)
        self.assertEqual(struct.unpack_from("<4i", payload, 0), (512, 1, 0, 0))
        self.assertEqual(payload[16:512], b"\xff" * 496)
        self.assertEqual(struct.unpack_from("<HH", payload, 512), (0, 704))
        self.assertEqual(payload[516:520], bytes([1, 2, 3, 255]))
        self.assertEqual(payload[536:540], bytes(4))

    def test_solid_fills_key_slots_only(self):
        block = lighting.solid_payload((255, 0, 0))[516:]
        self.assertEqual(block, bytes([255, 0, 0, 255]) * 61 + bytes(460))

    def test_blue_breathing_matches_gk6x_byte_for_byte(self):
        """Built by hand from 'Blue Light Breathing.le' and GK6X's writer: one
        frame and one breathing param over keys 0-131, Count 20, StayCount 5."""
        mask = b"\xff" * 16 + b"\x0f" + bytes(5)    # bits 0-131 of 176
        table = struct.pack("<4i", 512, 1, 538, 1) + b"\xff" * 496
        frame = bytes([3, 0, 22, 0]) + mask
        param = bytes([2, 32]) + mask + bytes([0, 0, 255, 0]) + bytes([5, 0, 5, 0])
        expected = table + frame + param
        self.assertEqual(len(expected), 570)
        self.assertEqual(lighting.breathing_payload((0, 0, 255)), expected)
        self.assertEqual(len(p.build_reports(0x27, 1, expected)), 11)

    def test_gradient_matches_gk6x_file_values(self):
        payload = lighting.gradient_payload()
        self.assertEqual(struct.unpack_from("<4i", payload), (512, 1, 538, 6))
        self.assertEqual(len(payload), 538 + 6 * 32)
        covered = 0
        for i in range(6):
            record = payload[538 + i * 32:570 + i * 32]
            self.assertEqual(record[:2], bytes([1, 32]))
            mask = int.from_bytes(record[2:24], "little")
            self.assertEqual(mask, ((1 << 22) - 1) << (22 * i))
            covered |= mask
            self.assertEqual(record[28:], bytes([12, 0, 0, 0]))
        self.assertEqual(covered, (1 << 132) - 1)
        self.assertEqual(payload[538 + 32 + 24:538 + 32 + 28], bytes([0, 0, 255, 0]))

    def test_dynamic_repeats_speeds_and_empty_params(self):
        payload = lighting.dynamic_payload(
            [(3, [0, 9]), (0, [1])],
            [(1, [8], (1, 2, 3), 30, 7), (2, [], (9, 9, 9), 20, 5),
             (0, [0], (4, 5, 6), 0, 0)])
        self.assertEqual(struct.unpack_from("<4i", payload), (512, 4, 616, 2))
        self.assertEqual(payload[512:538], payload[538:564])
        self.assertEqual(payload[516:518], bytes([1, 2]))    # keys 0 and 9
        rgb, mono = payload[616:648], payload[648:]
        self.assertEqual(rgb[24:], bytes([1, 2, 3, 0, 12, 0, 0, 0]))
        self.assertEqual(mono[24:], bytes([4, 5, 6, 0, 0, 0, 0, 0]))
        with self.assertRaises(ValueError):
            lighting.dynamic_payload([(1, [176])], [])

    def test_parse_color(self):
        self.assertEqual(lighting.parse_color("#FF8000"), (255, 128, 0))
        for bad in ("red", "fff", "ff00001", "ff 0 0"):
            with self.assertRaises(ValueError):
                lighting.parse_color(bad)


if __name__ == "__main__":
    unittest.main()
