"""Build the lighting data uploaded with the write-lighting command.

Layout: a table of 32 slots (four int32 each, -1 when unused), followed by the
effect blocks the slots point to.
"""
import struct

MAX_EFFECTS = 32
TABLE_LEN = MAX_EFFECTS * 16
COLOR_SLOTS = 176          # entries in a static colour block
KEY_SLOTS = 61             # LocationCodes 0-60 in GK6X's keymap for this model
EFFECT_STATIC = 0


def parse_color(text):
    """'ff0000' or '#ff0000' -> (255, 0, 0)."""
    digits = text.removeprefix("#")
    if len(digits) != 6 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        raise ValueError(f"not a RRGGBB colour: {text!r}")
    return tuple(bytes.fromhex(digits))


def static_payload(colors):
    """colors maps a key's LocationCode to (r, g, b). Unlisted keys are off."""
    block = bytearray(COLOR_SLOTS * 4)
    for location, (r, g, b) in colors.items():
        if not 0 <= location < COLOR_SLOTS:
            raise ValueError(f"key location out of range: {location}")
        alpha = 0xFF if (r or g or b) else 0
        block[location * 4:location * 4 + 4] = bytes((r, g, b, alpha))

    effect = struct.pack("<HH", EFFECT_STATIC, len(block)) + block
    # Slot: first block offset, block count, params offset, params count.
    table = struct.pack("<4i", TABLE_LEN, 1, 0, 0)
    table += struct.pack("<4i", -1, -1, -1, -1) * (MAX_EFFECTS - 1)
    return table + effect


def solid_payload(rgb):
    """Every key the same colour."""
    return static_payload({location: rgb for location in range(KEY_SLOTS)})
