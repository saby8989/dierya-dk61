"""What a remapped key is allowed to do. Pure data: nothing here talks to the
keyboard.

The 32-bit values are the ones GK6X sends (KeyValues.cs). This is also the
safety list for key writes: a value that is_allowed() rejects is never sent.
Left out on purpose are the layer switching and Bluetooth values (0x0A......),
which include ones GK6X says can freeze the keyboard until it is replugged.
"""

DEFAULT = 0xFFFFFFFF    # "use what is built into the keyboard"
DISABLED = 0x02000000

MODIFIERS = {"ctrl": 0x01, "shift": 0x02, "alt": 0x04, "win": 0x08}


def _key(usage):
    """A normal key, by its USB HID usage number."""
    return 0x02000000 | usage << 8


def _held(mask):
    """A modifier key on its own."""
    return 0x02000000 | mask


def _items(prefix, entries):
    return [(f"{prefix}.{name}", label, value) for name, label, value in entries]


_LETTERS = [(c.lower(), c, _key(0x04 + i))
            for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")]
_DIGITS = [(c, c, _key(0x1E + i)) for i, c in enumerate("1234567890")]
_FUNCTION = ([(f"f{n}", f"F{n}", _key(0x3A + n - 1)) for n in range(1, 13)]
             + [(f"f{n}", f"F{n}", _key(0x68 + n - 13)) for n in range(13, 25)])
_EDITING = [(name, label, _key(usage)) for name, label, usage in (
    ("esc", "Esc", 0x29), ("tab", "Tab", 0x2B), ("caps", "Caps Lock", 0x39),
    ("enter", "Enter", 0x28), ("backspace", "Backspace", 0x2A),
    ("space", "Space", 0x2C), ("minus", "-", 0x2D), ("equals", "=", 0x2E),
    ("lbracket", "[", 0x2F), ("rbracket", "]", 0x30), ("backslash", "\\", 0x31),
    ("semicolon", ";", 0x33), ("quote", "'", 0x34), ("backtick", "`", 0x35),
    ("comma", ",", 0x36), ("period", ".", 0x37), ("slash", "/", 0x38),
    ("menu", "Menu", 0x65))]
_NAVIGATION = [(name, label, _key(usage)) for name, label, usage in (
    ("up", "Up arrow", 0x52), ("down", "Down arrow", 0x51),
    ("left", "Left arrow", 0x50), ("right", "Right arrow", 0x4F),
    ("home", "Home", 0x4A), ("end", "End", 0x4D), ("pageup", "Page Up", 0x4B),
    ("pagedown", "Page Down", 0x4E), ("insert", "Insert", 0x49),
    ("delete", "Delete", 0x4C), ("printscreen", "Print Screen", 0x46),
    ("scrolllock", "Scroll Lock", 0x47), ("pause", "Pause", 0x48))]
_MODIFIER_KEYS = [
    ("lctrl", "Left Ctrl", _held(0x01)), ("lshift", "Left Shift", _held(0x02)),
    ("lalt", "Left Alt", _held(0x04)), ("lwin", "Left Win", _held(0x08)),
    ("rctrl", "Right Ctrl", _held(0x10)), ("rshift", "Right Shift", _held(0x20)),
    ("ralt", "Right Alt", _held(0x40)), ("rwin", "Right Win", _held(0x80))]
_MEDIA = [(name, label, 0x03000000 | code) for name, label, code in (
    ("play", "Play or pause", 0xCD), ("stop", "Stop", 0xB7),
    ("previous", "Previous track", 0xB6), ("next", "Next track", 0xB5),
    ("volumeup", "Volume up", 0xE9), ("volumedown", "Volume down", 0xEA),
    ("mute", "Mute", 0xE2), ("player", "Open media player", 0x183),
    ("calculator", "Open calculator", 0x192),
    ("computer", "Open My Computer", 0x194), ("email", "Open email", 0x18A),
    ("browserback", "Browser back", 0x224),
    ("browserforward", "Browser forward", 0x225),
    ("browserrefresh", "Browser refresh", 0x227),
    ("browserhome", "Browser home", 0x223))]
_MOUSE = [("left", "Left click", 0x01010001), ("right", "Right click", 0x01010002),
          ("middle", "Middle click", 0x01010004), ("back", "Mouse back", 0x01010008),
          ("forward", "Mouse forward", 0x01010010)]

# (group title, can be combined with Ctrl/Shift/Alt/Win, entries)
GROUPS = [
    ("Letters", True, _items("key", _LETTERS)),
    ("Numbers", True, _items("key", _DIGITS)),
    ("Editing and symbols", True, _items("key", _EDITING)),
    ("Arrows and navigation", True, _items("key", _NAVIGATION)),
    ("Function keys", True, _items("key", _FUNCTION)),
    ("Modifier keys", False, _items("mod", _MODIFIER_KEYS)),
    ("Media and apps", False, _items("media", _MEDIA)),
    ("Mouse", False, _items("mouse", _MOUSE)),
    ("Other", False, [("none", "Do nothing", DISABLED)]),
]

ACTIONS = {action: (label, value, combines)
           for _, combines, entries in GROUPS
           for action, label, value in entries}

_USAGES = {value >> 8 & 0xFF for _, value, combines in ACTIONS.values() if combines}
_FIXED = {value for _, value, _ in ACTIONS.values() if value >> 24 != 0x02}


def value_for(action, modifiers=()):
    """The value to send for an action id, optionally with Ctrl/Shift/Alt/Win."""
    if not isinstance(action, str) or action not in ACTIONS:
        raise ValueError(f"unknown key action: {action!r}")
    _, value, combines = ACTIONS[action]
    if modifiers and not combines:
        raise ValueError("that action can't be combined with Ctrl, Shift, Alt or Win")
    for name in modifiers:
        if not isinstance(name, str) or name not in MODIFIERS:
            raise ValueError(f"unknown modifier: {name!r}")
        value |= MODIFIERS[name]
    return value


def is_allowed(value):
    if value == DEFAULT or value in _FIXED:
        return True
    if value >> 16 != 0x0200:
        return False
    usage = value >> 8 & 0xFF
    # Usage 0 is "modifiers only" (or nothing at all); otherwise a known key.
    return usage == 0 or usage in _USAGES
