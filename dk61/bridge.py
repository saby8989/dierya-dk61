"""The only things the window's page can ask Python to do.

pywebview exposes every public method here to the page, so keep the public list
short and keep everything else prefixed with an underscore. Arguments come from
the page and are validated before use. Methods return plain dictionaries and
never raise.
"""
import threading

from . import effects, guide, keycodes, keymap, layout, lighting, presets
from .actions import apply_effect, apply_keys, apply_lighting, check_connection


def _wire(colors):
    return {str(location): presets.to_hex(rgb) for location, rgb in colors.items()}


def _failure(message, **extra):
    return {"ok": False, "message": message, **extra}


class Bridge:
    def __init__(self, apply=apply_lighting, check=check_connection, dialog=None,
                 effect=apply_effect, remap=apply_keys):
        self._apply = apply
        self._effect = effect
        self._remap = remap
        self._check = check
        # dialog("open" | "save", plus "-keys" or "-effect") -> path or None
        self._dialog = dialog
        self._device = threading.Lock()    # one keyboard job at a time

    def get_layout(self):
        return {
            "keys": [{"id": i, "label": label, "x": x, "row": row, "width": width}
                     for i, label, x, row, width in layout.keys()],
            "groups": layout.GROUPS,
            "effects": effects.catalog(),
            "fn": layout.FN_LOCATION,
            "actions": [
                {"title": title, "combines": combines,
                 "items": [{"id": action, "label": label}
                           for action, label, _ in entries]}
                for title, combines, entries in keycodes.GROUPS],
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

    def apply_effect(self, spec):
        """Send an animation to the base layer."""
        try:
            effects.payload(spec)    # fails before the keyboard is touched
        except ValueError as error:
            return _failure(str(error))
        return self._send(self._effect, spec)

    def preview_effect(self, spec):
        """What to draw for an animation. Changes nothing."""
        try:
            return {"ok": True, **effects.preview(spec)}
        except ValueError as error:
            return _failure(str(error))

    def gradient(self, first, second, direction):
        """Colors blending first into second across the keys. Changes nothing."""
        try:
            colors = lighting.gradient_colors(
                lighting.parse_color(first), lighting.parse_color(second), direction)
            return {"ok": True, "colors": _wire(colors)}
        except (ValueError, TypeError, AttributeError) as error:
            return _failure(str(error))

    def save_effect(self, spec):
        try:
            effects.parse(spec)
            path = self._dialog("save-effect")
            if not path:
                return _failure("", cancelled=True)
            effects.save(path, spec)
            return {"ok": True}
        except Exception as error:
            return _failure(str(error))

    def open_effect(self):
        try:
            path = self._dialog("open-effect")
            if not path:
                return _failure("", cancelled=True)
            return {"ok": True, "effect": effects.load(path)}
        except Exception as error:
            return _failure(str(error))

    def apply_keys(self, layer, changes):
        """Replace the keys on layer 1, 2 or 3. An empty change list resets it."""
        if type(layer) is not int or layer not in keymap.LAYERS:
            return _failure("keys can only be changed on layers 1 to 3")
        try:
            remaps = keymap.parse_layer(changes)
        except ValueError as error:
            return _failure(str(error))
        return self._send(self._remap, layer, remaps)

    def save_keys(self, layers):
        try:
            parsed = keymap.parse_layers(layers)
            path = self._dialog("save-keys")
            if not path:
                return _failure("", cancelled=True)
            keymap.save(path, parsed)
            return {"ok": True}
        except Exception as error:
            return _failure(str(error))

    def open_keys(self):
        try:
            path = self._dialog("open-keys")
            if not path:
                return _failure("", cancelled=True)
            return {"ok": True, "layers": {
                str(n): keymap.wire_layer(r) for n, r in keymap.load(path).items()}}
        except Exception as error:
            return _failure(str(error))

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
