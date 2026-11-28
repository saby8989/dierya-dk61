"""Colours and colour maths for the window."""
import colorsys

SIDEBAR = "#2b2d33"
SIDEBAR_CARD = "#383b43"
MAIN = "#17181c"
PANEL = "#1f2025"
DIVIDER = "#33353d"
BUTTON = "#3a3c45"
BUTTON_HOVER = "#474a55"
ACCENT = "#574b94"
ACCENT_HOVER = "#6a5cb0"
SELECTED_ROW = "#2c2750"
TEXT = "#f1f1f4"
MUTED = "#9a9ca6"
CASE = "#0b0b0d"
CASE_EDGE = "#2e3038"
KEYCAP = "#1d1e23"
KEYCAP_EDGE = "#2b2d34"
OFF_LEGEND = "#6d707a"
GOOD = "#4fd18b"
BAD = "#ff6b6b"
IDLE = "#777a85"


def to_tk(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


def from_tk(text):
    return tuple(bytes.fromhex(text.lstrip("#")))


def mix(a, b, amount):
    """Blend two '#rrggbb' colours; amount 0 gives a, 1 gives b."""
    return to_tk(round(x + (y - x) * amount) for x, y in zip(from_tk(a), from_tk(b)))


def luminance(rgb):
    r, g, b = rgb
    return 0.299 * r + 0.587 * g + 0.114 * b


def legend_color(rgb):
    """A readable on-screen version of a key colour (pure blue is too dim on a
    dark keycap). For display only: the value sent to the keyboard is unchanged."""
    if rgb == (0, 0, 0):
        return OFF_LEGEND
    color = to_tk(rgb)
    amount = 0.0
    while luminance(from_tk(mix(color, "#ffffff", amount))) < 120:
        amount += 0.05
    return mix(color, "#ffffff", amount)


def hsv_to_rgb(h, s, v):
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v))


def rgb_to_hsv(rgb):
    return colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
