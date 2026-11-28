"""Key remaps: checking them, saving them, and turning them into a key table.

A layer's remaps are {location: (action id, (modifier names))}. Keys that are
not listed keep what is built into the keyboard.
"""
import json
import struct
from pathlib import Path

from . import keycodes, layout, protocol as p

# The layers as the window numbers them -> the protocol's layer numbers.
LAYERS = dict(zip((1, 2, 3), p.REMAP_LAYERS))
FILE_VERSION = 1


def parse_layer(data):
    """Validate {"29": {"action": "key.b", "mods": ["ctrl"]}, ...}."""
    if not isinstance(data, dict):
        raise ValueError("the key changes must be a list of keys")
    remaps = {}
    for name, entry in data.items():
        location = int(name) if isinstance(name, str) and name.isdecimal() else -1
        if str(location) != name or not 0 <= location < layout.KEY_COUNT:
            raise ValueError(f"unknown key: {name!r}")
        if location == layout.FN_LOCATION:
            raise ValueError("the Fn key can't be changed")
        if not isinstance(entry, dict):
            raise ValueError("a key change must name an action")
        mods = entry.get("mods", [])
        if not isinstance(mods, (list, tuple)):
            raise ValueError("modifiers must be a list")
        keycodes.value_for(entry.get("action"), mods)    # raises if not allowed
        remaps[location] = (entry["action"], tuple(sorted(set(mods))))
    return remaps


def wire_layer(remaps):
    """The reverse of parse_layer."""
    return {str(location): {"action": action, "mods": list(mods)}
            for location, (action, mods) in sorted(remaps.items())}


def table(remaps, slots):
    """The bytes for a key write. Raises ValueError rather than guessing."""
    if not p.KEY_SLOTS_MIN <= slots <= p.KEY_SLOTS_MAX:
        raise ValueError(f"unexpected key table size from the keyboard: {slots}")
    values = [keycodes.DEFAULT] * slots
    for location, (action, mods) in remaps.items():
        if not 0 <= location < layout.KEY_COUNT or location == layout.FN_LOCATION:
            raise ValueError(f"that key can't be changed: {location}")
        values[layout.LOGIC_CODES[location]] = keycodes.value_for(action, mods)
    return struct.pack(f"<{slots}I", *values)


def parse_layers(data):
    """Validate {"1": {...}, "2": {...}, "3": {...}}. Missing layers are empty."""
    if not isinstance(data, dict) or set(data) - {str(n) for n in LAYERS}:
        raise ValueError("not a set of DK61 layers")
    return {n: parse_layer(data.get(str(n), {})) for n in LAYERS}


def save(path, layers):
    data = {"dk61_keys": FILE_VERSION,
            "layers": {str(n): wire_layer(r) for n, r in layers.items()}}
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("dk61_keys") != FILE_VERSION:
        raise ValueError("not a DK61 key file")
    return parse_layers(data.get("layers"))
