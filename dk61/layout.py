"""Where each key sits. A key's position in this list is its LocationCode, in the
order GK6X's keymap.js gives for model 656801823. Widths are in key units and
follow a standard 61-key layout.
"""

# (label, width) for each row, left to right.
ROWS = [
    [("Esc", 1), ("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1), ("6", 1),
     ("7", 1), ("8", 1), ("9", 1), ("0", 1), ("-", 1), ("=", 1), ("Backspace", 2)],
    [("Tab", 1.5), ("Q", 1), ("W", 1), ("E", 1), ("R", 1), ("T", 1), ("Y", 1),
     ("U", 1), ("I", 1), ("O", 1), ("P", 1), ("[", 1), ("]", 1), ("\\", 1.5)],
    [("Caps", 1.75), ("A", 1), ("S", 1), ("D", 1), ("F", 1), ("G", 1), ("H", 1),
     ("J", 1), ("K", 1), ("L", 1), (";", 1), ("'", 1), ("Enter", 2.25)],
    [("Shift", 2.25), ("Z", 1), ("X", 1), ("C", 1), ("V", 1), ("B", 1), ("N", 1),
     ("M", 1), (",", 1), (".", 1), ("/", 1), ("Shift", 2.75)],
    [("Ctrl", 1.25), ("Win", 1.25), ("Alt", 1.25), ("Space", 6.25),
     ("Alt", 1.25), ("Menu", 1.25), ("Ctrl", 1.25), ("Fn", 1.25)],
]


def keys():
    """Yield (location, label, x, row, width), with x and width in key units."""
    location = 0
    for row, entries in enumerate(ROWS):
        x = 0
        for label, width in entries:
            yield location, label, x, row, width
            location += 1
            x += width


KEY_COUNT = sum(len(row) for row in ROWS)

# Each key's LogicCode (its place in a key table), listed by LocationCode. The
# numbers are from GK6X's keymap.js for model 656801823.
LOGIC_CODES = [
    47, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 51, 52, 48,
    49, 26, 32, 14, 27, 29, 34, 30, 18, 24, 25, 53, 54, 55,
    62, 10, 28, 13, 15, 16, 17, 19, 20, 21, 56, 57, 46,
    3, 35, 33, 12, 31, 11, 23, 22, 59, 60, 61, 7,
    2, 5, 4, 50, 8, 1, 6, 0,
]
FN_LOCATION = KEY_COUNT - 1


def _where(test):
    return [location for location, label, *_ in keys() if test(label)]


# Quick selections offered by the window.
GROUPS = {
    "WASD": _where(lambda s: s in ("W", "A", "S", "D")),
    "Letters": _where(lambda s: len(s) == 1 and s.isalpha()),
    "Numbers": _where(lambda s: len(s) == 1 and s.isdigit()),
    "Modifiers": _where(lambda s: s in (
        "Tab", "Caps", "Shift", "Ctrl", "Win", "Alt", "Menu", "Fn", "Enter",
        "Backspace", "Esc")),
}
