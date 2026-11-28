"""Packet format and the safety allow-list. No hardware access in this file.

A request is 65 bytes: report ID 0, then a 64-byte packet.
Offsets below are within the 65-byte report.

    [1]     command
    [2]     subcommand, or layer number
    [3]     data type (clear command), or payload offset bits 0-7
    [4]     payload offset bits 8-15
    [5]     chunk length (key writes)
    [6]     chunk length (lighting writes)
    [7:9]   CRC-16 of bytes 1..64, little-endian
    [9:]    payload, up to 56 bytes

Protocol learned from the GK6X project (github.com/pixeltris/GK6X).
"""
import struct

from . import keycodes

REPORT_LEN = 65
CHUNK_LEN = 56

CMD_INFO = 0x01
CMD_SET_LAYER = 0x0B
CMD_CLEAR_LAYER_DATA = 0x21
CMD_WRITE_KEYS = 0x22
CMD_WRITE_LIGHTING = 0x27

# Where each kind of write puts its chunk length. The commands listed here are
# the only ones that take a payload.
LENGTH_AT = {CMD_WRITE_KEYS: 5, CMD_WRITE_LIGHTING: 6}

INFO_FIRMWARE = 0x01
INFO_MODEL = 0x08
INFO_INIT_BUFFERS = 0x09

DATA_KEYS = 0x01
DATA_LIGHTING = 0x06

LAYER_BASE = 1
LAYER_1 = 2
LAYER_2 = 3
LAYER_3 = 4

# Keys can't be changed on the base layer: if a write went wrong there, there
# would be no working layer to fall back to.
REMAP_LAYERS = (LAYER_1, LAYER_2, LAYER_3)
# A key table is indexed by LogicCode. The DK61 uses 0 (Fn) to 62.
KEY_SLOTS_MIN = 63
KEY_SLOTS_MAX = 1024
FN_SLOT = 0


class BlockedCommand(Exception):
    """Raised for any command that is not on the allow-list."""


def check_allowed(command, sub, data_type):
    """Default deny. Other opcodes in this protocol can reboot the keyboard into
    its bootloader (0x03), upload firmware (0x02) or change its USB identity
    (0x41). Only add an entry here once its effect is understood."""
    layers = (LAYER_BASE, LAYER_1, LAYER_2, LAYER_3)
    allowed = (
        (command == CMD_INFO and data_type == 0
         and sub in (INFO_FIRMWARE, INFO_MODEL, INFO_INIT_BUFFERS))
        or (command == CMD_SET_LAYER and sub in layers and data_type == 0)
        or (command == CMD_CLEAR_LAYER_DATA and sub in layers
            and data_type == DATA_LIGHTING)
        or (command == CMD_CLEAR_LAYER_DATA and sub in REMAP_LAYERS
            and data_type == DATA_KEYS)  # other types erase Fn keys or macros
        or (command == CMD_WRITE_KEYS and sub in REMAP_LAYERS and data_type == 0)
        or (command == CMD_WRITE_LIGHTING and sub in layers and data_type == 0)
    )
    if not allowed:
        raise BlockedCommand(
            f"blocked: command 0x{command:02X}, sub 0x{sub:02X}, type 0x{data_type:02X}")


def crc16(data):
    """CRC-16/CCITT-FALSE."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def check_key_table(payload):
    """Default deny for what a key write contains, not just for the command."""
    slots, rest = divmod(len(payload), 4)
    if rest or not KEY_SLOTS_MIN <= slots <= KEY_SLOTS_MAX:
        raise BlockedCommand(f"blocked: key table of {len(payload)} bytes")
    values = struct.unpack(f"<{slots}I", payload)
    if values[FN_SLOT] != keycodes.DEFAULT:
        raise BlockedCommand("blocked: the Fn key can't be changed")
    for value in values:
        if not keycodes.is_allowed(value):
            raise BlockedCommand(f"blocked: key value 0x{value:08X}")


def build_reports(command, sub=0, payload=b"", data_type=0):
    """Split one command into the list of 65-byte reports to send."""
    check_allowed(command, sub, data_type)
    if payload and command not in LENGTH_AT:
        raise BlockedCommand(f"command 0x{command:02X} takes no payload")
    if command == CMD_WRITE_KEYS:
        check_key_table(payload)

    # Matches GK6X: a payload that is an exact multiple of 56 gets one extra,
    # empty chunk.
    count = len(payload) // CHUNK_LEN + 1
    reports = []
    for index in range(count):
        offset = index * CHUNK_LEN
        chunk = payload[offset:offset + CHUNK_LEN]
        report = bytearray(REPORT_LEN)
        report[1] = command
        report[2] = sub
        if data_type:
            report[3] = data_type
        if count > 1:
            if offset > 0xFFFF:
                raise ValueError("payload too large")
            report[3] = offset & 0xFF
            report[4] = offset >> 8
            report[LENGTH_AT[command]] = len(chunk)
        report[9:9 + len(chunk)] = chunk
        crc = crc16(report[1:])
        report[7] = crc & 0xFF
        report[8] = crc >> 8
        reports.append(bytes(report))
    return reports


def parse_reply(report):
    """Return the 64-byte packet from a 65-byte input report, after a CRC check."""
    if len(report) != REPORT_LEN or report[0] != 0:
        raise IOError("malformed reply")
    packet = bytearray(report[1:])
    received = packet[6] | packet[7] << 8
    packet[6] = packet[7] = 0
    if crc16(packet) != received:
        raise IOError("reply failed its checksum")
    packet[6], packet[7] = received & 0xFF, received >> 8
    return bytes(packet)
