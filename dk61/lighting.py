"""Build the lighting data uploaded with the write-lighting command.

Layout: a table of 32 slots (four int32 each, -1 when unused), followed by the
effect blocks the slots point to.
"""
import colorsys
import math
import random
import struct

from . import layout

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
# The most color settings in one animation: what GK6X's 61-key files use. 15 has
# been tried on this keyboard.
MAX_PARAMS = 22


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
    if len(blocks) > MAX_PARAMS:
        raise ValueError(f"this effect needs {len(blocks)} colors; "
                         f"use {MAX_PARAMS} colors or fewer")

    return _build([(data, records, b"".join(blocks), len(blocks))])


# Each *_plan function returns (frames, params) for dynamic_payload. The window
# draws its preview from the same plan that is sent.

def breathing_plan(rgb, count=20, stay=5):
    """One color fading in and out on every key. The defaults reproduce GK6X's
    'Blue Light Breathing' file, which covers all 132 key slots."""
    keys = range(EFFECT_KEY_SLOTS)
    return [(1, keys)], [(PARAM_BREATHING, keys, rgb, count, stay)]


def breathing_payload(rgb, count=20, stay=5):
    return dynamic_payload(*breathing_plan(rgb, count, stay))


def gradient_plan(count=30):
    """GK6X's 'Colorful Gradient' file: six groups of 22 key slots, each with its
    own starting color, all cycling. The file's Count is 30."""
    starts = [(0xFF, 0x00, 0x00), (0x00, 0x00, 0xFF), (0x00, 0xFF, 0x09),
              (0xB7, 0x00, 0xFF), (0xF7, 0xFF, 0x00), (0x00, 0xFF, 0xEA)]
    params = [(PARAM_RGB, range(i * 22, (i + 1) * 22), rgb, count, 0)
              for i, rgb in enumerate(starts)]
    return [(1, range(EFFECT_KEY_SLOTS))], params


def gradient_payload(count=30):
    return dynamic_payload(*gradient_plan(count))


def _hue_rgb(degrees):
    """The fully saturated color at a hue."""
    return tuple(round(255 * c) for c in colorsys.hsv_to_rgb(degrees / 360, 1, 1))


# How far across the board a key is, from 0 to 1, for each wave direction. The
# arguments are the key's center in key units: x is 0-15, row is 0-4.
WAVE_DIRECTIONS = {
    "horizontal": lambda x, row: x / 15,
    "vertical": lambda x, row: row / 5,
    # A row is as tall as a key unit is wide. The center is (7.5, 2).
    "radial": lambda x, row: math.hypot(x - 7.5, row - 2) / 7.8,
}
WAVE_STEPS = range(3, 13)    # degrees per tick used by GK6X's effect files


def _check_step(step):
    if step not in WAVE_STEPS:
        raise ValueError(f"effect speed out of range: {step}")


def wave_plan(direction="horizontal", step=6, spread=1.0, reverse=False):
    """A moving rainbow. Every key cycles through the hues at the same speed and
    starts at a hue set by where it is, so the colors appear to travel.

    step is the speed. spread is how many full rainbows fit across the board.
    """
    if direction not in WAVE_DIRECTIONS:
        raise ValueError(f"unknown wave direction: {direction!r}")
    _check_step(step)
    if not 0.25 <= spread <= 2:
        raise ValueError(f"wave spread out of range: {spread}")

    bands = {}
    for location, _, x, row, width in layout.keys():
        # Bands one key wide keep the number of color settings small.
        center = x + width / 2
        if direction == "horizontal":
            center = int(center) + 0.5
        position = WAVE_DIRECTIONS[direction](center, row)
        if direction == "radial":
            position = round(position * 10) / 10
        sign = 1 if reverse else -1
        hue = round(sign * position * spread * 360) % 360
        bands.setdefault(hue, []).append(location)

    # 360 // (360 // step) == step for every speed in WAVE_STEPS.
    params = [(PARAM_RGB, keys, _hue_rgb(hue), 360 // step, 0)
              for hue, keys in sorted(bands.items())]
    return [(1, range(KEY_SLOTS))], params


def wave_payload(direction="horizontal", step=6, spread=1.0, reverse=False):
    return dynamic_payload(*wave_plan(direction, step, spread, reverse))


def shift_plan(rgb, step=6):
    """The whole board cycles through the colors together, starting at rgb."""
    _check_step(step)
    keys = range(KEY_SLOTS)
    return [(1, keys)], [(PARAM_RGB, keys, rgb, 360 // step, 0)]


def _lit(colors):
    """The keys that have a color. Off keys are left out of animations."""
    lit = {location: tuple(rgb) for location, rgb in sorted(colors.items()) if any(rgb)}
    if not lit:
        raise ValueError("every key is off; give at least one key a color")
    return lit


def _by_color(lit, kind, count=0, stay=0):
    """One color setting for each distinct color."""
    groups = {}
    for location, rgb in lit.items():
        groups.setdefault(rgb, []).append(location)
    return [(kind, keys, rgb, count, stay) for rgb, keys in groups.items()]


def design_breathing_plan(colors, count=20, stay=5):
    """A painted design fading in and out, each key keeping its own color."""
    lit = _lit(colors)
    return [(1, sorted(lit))], _by_color(lit, PARAM_BREATHING, count, stay)


def gradient_colors(first, second, direction="horizontal", reverse=False):
    """{location: (r, g, b)} blending first into second across the board."""
    spots = _positions(direction, reverse)
    furthest = max(spots.values()) or 1
    return {location: tuple(round(a + (b - a) * spot / furthest)
                            for a, b in zip(first, second))
            for location, spot in spots.items()}


def _positions(direction, reverse):
    """{location: step}, counting key-wide columns, rows or rings from where a
    movement in this direction starts."""
    if not isinstance(direction, str) or direction not in WAVE_DIRECTIONS:
        raise ValueError(f"unknown direction: {direction!r}")
    spots = {}
    for location, _, x, row, width in layout.keys():
        center = x + width / 2
        if direction == "horizontal":
            spots[location] = int(center)
        elif direction == "vertical":
            spots[location] = row
        else:
            spots[location] = round(math.hypot(center - 7.5, row - 2))
    low, high = min(spots.values()), max(spots.values())
    return {location: high - spot if reverse else spot - low
            for location, spot in spots.items()}


# The effects below turn groups of keys on and off. Every key keeps the color it
# has in `colors`. hold is how many ticks each frame lasts: bigger is slower.

def _check_range(name, value, low, high):
    if not low <= value <= high:
        raise ValueError(f"effect {name} out of range: {value}")


def _frame_plan(lit, hold, key_sets):
    _check_range("speed", hold, 1, 10)
    frames = [(hold, [k for k in keys if k in lit]) for keys in key_sets]
    return frames, _by_color(lit, PARAM_MONOCHROME)


def _band(spots, front, width):
    return [k for k, spot in spots.items() if front - width < spot <= front]


def sweep_plan(colors, direction="horizontal", reverse=False, hold=4, width=3):
    """A band that travels across the board: in one side and out the other."""
    _check_range("width", width, 1, 6)
    spots = _positions(direction, reverse)
    return _frame_plan(_lit(colors), hold,
                       [_band(spots, front, width)
                        for front in range(max(spots.values()) + width)])


def sweep_payload(colors, direction="horizontal", reverse=False, hold=4, width=3):
    return dynamic_payload(*sweep_plan(colors, direction, reverse, hold, width))


def scanner_plan(colors, direction="horizontal", reverse=False, hold=4, width=3):
    """A band that goes across the board and back."""
    _check_range("width", width, 1, 6)
    spots = _positions(direction, reverse)
    last = max(spots.values())
    fronts = list(range(last + 1)) + list(range(last - 1, 0, -1))
    return _frame_plan(_lit(colors), hold,
                       [_band(spots, front, width) for front in fronts])


def fill_plan(colors, direction="horizontal", reverse=False, hold=4):
    """The board fills from one side, then empties from the same side."""
    spots = _positions(direction, reverse)
    steps = range(max(spots.values()) + 1)
    filling = [[k for k, spot in spots.items() if spot <= front] for front in steps]
    emptying = [[k for k, spot in spots.items() if spot > front] for front in steps]
    return _frame_plan(_lit(colors), hold, filling + emptying)


TWINKLE_FRAMES = 24


def twinkle_plan(colors, hold=4, density=2):
    """A few random keys at a time. The seed is fixed, so the same settings
    always send the same bytes."""
    _check_range("density", density, 1, 5)
    lit = _lit(colors)
    chooser = random.Random(61)
    size = min(density * 4, len(lit))
    return _frame_plan(lit, hold, [sorted(chooser.sample(sorted(lit), size))
                                   for _ in range(TWINKLE_FRAMES)])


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
