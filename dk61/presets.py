"""Save and load colour designs. The keyboard cannot be read back, so these files
are the only record of a design."""
import json
from pathlib import Path

from . import layout, lighting


def to_hex(rgb):
    return "%02x%02x%02x" % rgb


def save(path, colors):
    data = {"keys": {str(location): to_hex(rgb) for location, rgb in colors.items()}}
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def load(path):
    """Return {location: (r, g, b)} for every key. Raises ValueError if invalid."""
    return parse(json.loads(Path(path).read_text(encoding="utf-8")))


def parse(data):
    """Validate design data. Keys it does not mention are off."""
    try:
        entries = data["keys"].items()
        loaded = {int(k): lighting.parse_color(v) for k, v in entries}
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("not a DK61 design file") from error
    if any(not 0 <= location < layout.KEY_COUNT for location in loaded):
        raise ValueError("design refers to a key this keyboard does not have")
    return {i: loaded.get(i, (0, 0, 0)) for i in range(layout.KEY_COUNT)}
