"""The only things the window's page can ask Python to do.

pywebview exposes every public method here to the page, so keep the public list
short and keep everything else prefixed with an underscore. Arguments come from
the page and are validated before use. Methods return plain dictionaries and
never raise.
"""
import threading

from . import guide, layout, lighting, presets
from .actions import EFFECTS, apply_effect, apply_lighting, check_connection


def _wire(colors):
    return {str(location): presets.to_hex(rgb) for location, rgb in colors.items()}


def _failure(message, **extra):
    return {"ok": False, "message": message, **extra}


class Bridge:
    def __init__(self, apply=apply_lighting, check=check_connection, dialog=None,
                 effect=apply_effect):
        self._apply = apply
        self._effect = effect
        self._check = check
        self._dialog = dialog        # dialog("open" | "save") -> path or None
        self._device = threading.Lock()    # one keyboard job at a time

    def get_layout(self):
        return {
            "keys": [{"id": i, "label": label, "x": x, "row": row, "width": width}
                     for i, label, x, row, width in layout.keys()],
            "groups": layout.GROUPS,
            "guide": {"note": guide.NOTE, "sources": guide.SOURCES,
                      "sections": guide.SECTIONS},
        }

    def check(self):
        """Read the keyboard's IDs. Changes nothing."""
        if not self._device.acquire(blocking=False):
            return _failure("The keyboard is busy.", busy=True)
        try:
            info = self._check()
            return {"ok": True, "supported": bool(info["supported"]),
                    "version": info.get("version", "")}
        except Exception as error:
            return _failure(str(error))
        finally:
            self._device.release()

    def apply(self, colors):
        try:
            design = self._design(colors)
        except ValueError as error:
            return _failure(str(error))
        return self._send(self._apply, design)

    def apply_effect(self, name, color=None):
        """Send an animation. Only breathing takes a color ("rrggbb")."""
        if not isinstance(name, str) or name not in EFFECTS:
            return _failure("unknown effect")
        rgb = None
        if name == "breathing":
            try:
                rgb = lighting.parse_color(color)
            except (ValueError, TypeError, AttributeError):
                return _failure("breathing needs a color")
            if rgb == (0, 0, 0):
                return _failure("pick a color other than black")
        return self._send(self._effect, name, rgb)

    def _send(self, function, *args):
        if not self._device.acquire(blocking=False):
            return _failure("The keyboard is busy.", busy=True)
        try:
            function(*args)
            return {"ok": True}
        except Exception as error:
            return _failure(str(error))
        finally:
            self._device.release()

    def save_design(self, colors):
        try:
            design = self._design(colors)
            path = self._dialog("save")
            if not path:
                return _failure("", cancelled=True)
            presets.save(path, design)
            return {"ok": True}
        except Exception as error:
            return _failure(str(error))

    def open_design(self):
        try:
            path = self._dialog("open")
            if not path:
                return _failure("", cancelled=True)
            return {"ok": True, "colors": _wire(presets.load(path))}
        except Exception as error:
            return _failure(str(error))

    @staticmethod
    def _design(colors):
        """Validate {"0": "ff0000", ...} from the page; every key is required."""
        if not isinstance(colors, dict) or len(colors) != layout.KEY_COUNT:
            raise ValueError("the design must list every key")
        design = presets.parse({"keys": colors})
        if len({int(k) for k in colors}) != layout.KEY_COUNT:
            raise ValueError("the design lists a key twice")
        return design
