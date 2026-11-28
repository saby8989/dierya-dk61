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
EFFECT_DYNAMIC = 3
MASK_LEN = 22              # bytes in a key bitmask (176 keys)
PARAM_LEN = 32
EFFECT_KEY_SLOTS = 132     # keys named by GK6X's full-board effect files
PARAM_MONOCHROME, PARAM_RGB, PARAM_BREATHING = 0, 1, 2


def parse_color(text):
    """'ff0000' or '#ff0000' -> (255, 0, 0)."""
    digits = text.removeprefix("#")
    if len(digits) != 6 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        raise ValueError(f"not a RRGGBB colour: {text!r}")
    return tuple(bytes.fromhex(digits))


def _build(effects):
    """effects is a list of (data, block_count, params, param_count). Writes the
    slot table, with offsets measured from the start of the payload."""
    if len(effects) > MAX_EFFECTS:
        raise ValueError("too many effects")
    table, body = b"", b""
    for data, count, params, param_count in effects:
        start = TABLE_LEN + len(body)
        params_at = 0 if params is None else start + len(data)
        # Slot: first block offset, block count, params offset, params count.
        table += struct.pack("<4i", start, count, params_at, param_count)
        body += data + (params or b"")
    table += struct.pack("<4i", -1, -1, -1, -1) * (MAX_EFFECTS - len(effects))
    return table + body


def _key_mask(keys):
    """22 bytes with one bit per key location."""
    mask = bytearray(MASK_LEN)
    for key in keys:
        if not 0 <= key < MASK_LEN * 8:
            raise ValueError(f"key location out of range: {key}")
        mask[key // 8] |= 1 << key % 8
    return bytes(mask)


def dynamic_payload(frames, params):
    """An animated effect.

    frames: [(repeat, keys)] says which keys each frame covers.
    params: [(kind, keys, (r, g, b), count, stay)] says how keys are colored.
            count controls speed as in GK6X's effect files; stay is only used
            by breathing.
    """
    data, records = b"", 0
    for repeat, keys in frames:
        record = struct.pack("<HH", EFFECT_DYNAMIC, MASK_LEN) + _key_mask(keys)
        data += record * max(repeat, 1)
        records += max(repeat, 1)

    blocks = []
    for kind, keys, (r, g, b), count, stay in params:
        if kind not in (PARAM_MONOCHROME, PARAM_RGB, PARAM_BREATHING):
            raise ValueError(f"unknown effect kind: {kind}")
        if not keys:
            continue
        if kind == PARAM_BREATHING:
            values = (100 // count if count else 0, stay)
        else:
            values = (360 // count if count else 0, 0)
        # Unlike static colors, the fourth color byte stays 0 here.
        blocks.append(struct.pack("<BB", kind, PARAM_LEN) + _key_mask(keys)
                      + bytes((r, g, b, 0)) + struct.pack("<HH", *values))

    return _build([(data, records, b"".join(blocks), len(blocks))])


def breathing_payload(rgb, count=20, stay=5):
    """One color fading in and out on every key. The defaults reproduce GK6X's
    'Blue Light Breathing' file, which covers all 132 key slots."""
    keys = range(EFFECT_KEY_SLOTS)
    return dynamic_payload([(1, keys)], [(PARAM_BREATHING, keys, rgb, count, stay)])


def gradient_payload():
    """GK6X's 'Colorful Gradient' file: six groups of 22 key slots, each with its
    own starting color, all cycling at Count 30."""
    starts = [(0xFF, 0x00, 0x00), (0x00, 0x00, 0xFF), (0x00, 0xFF, 0x09),
              (0xB7, 0x00, 0xFF), (0xF7, 0xFF, 0x00), (0x00, 0xFF, 0xEA)]
    params = [(PARAM_RGB, range(i * 22, (i + 1) * 22), rgb, 30, 0)
              for i, rgb in enumerate(starts)]
    return dynamic_payload([(1, range(EFFECT_KEY_SLOTS))], params)


def static_payload(colors):
    """colors maps a key's LocationCode to (r, g, b). Unlisted keys are off."""
    block = bytearray(COLOR_SLOTS * 4)
    for location, (r, g, b) in colors.items():
        if not 0 <= location < COLOR_SLOTS:
            raise ValueError(f"key location out of range: {location}")
        alpha = 0xFF if (r or g or b) else 0
        block[location * 4:location * 4 + 4] = bytes((r, g, b, alpha))

    effect = struct.pack("<HH", EFFECT_STATIC, len(block)) + block
    return _build([(effect, 1, None, 0)])


def solid_payload(rgb):
    """Every key the same colour."""
    return static_payload({location: rgb for location in range(KEY_SLOTS)})
