"""The window's animations: which settings each has, checking them, and turning
them into upload data and an on-screen preview. Nothing here talks to the
keyboard.

An effect is described by a dictionary such as
    {"name": "sweep", "speed": 7, "direction": "horizontal", "reverse": False,
     "width": 3, "paint": "one", "color": "ff5000"}
parse() accepts exactly the settings that effect uses. Speeds run from 1 (slow)
to 10 (fast); they are positions on a slider, not a unit of time.
"""
import json
from pathlib import Path

from . import layout, lighting, presets

# name -> (title, description, settings, default speed)
EFFECTS = {
    "breathing": ("Breathing", "One color fades in and out on every key.",
                  ("speed", "color"), 5),
    "rainbow": ("Rainbow mix", "Blocks of keys cycle through the colors.",
                ("speed",), 10),
    "wave": ("Wave", "A rainbow travels across the keyboard.",
             ("speed", "direction", "reverse", "size"), 4),
    "shift": ("Color shift", "All keys change color together, starting from yours.",
              ("speed", "color"), 4),
    "sweep": ("Sweep", "A band of your colors crosses the keyboard.",
              ("speed", "direction", "reverse", "width", "paint"), 7),
    "scanner": ("Scanner", "A band of your colors goes back and forth.",
                ("speed", "direction", "reverse", "width", "paint"), 7),
    "fill": ("Fill", "The keyboard fills with your colors, then clears.",
             ("speed", "direction", "reverse", "paint"), 7),
    "twinkle": ("Twinkle", "Random keys light up in your colors.",
                ("speed", "density", "paint"), 5),
    "glow": ("Breathe design", "Your Static design fades in and out.",
             ("speed", "design"), 5),
}

DEFAULTS = {"direction": "horizontal", "reverse": False, "size": 4, "width": 3,
            "density": 2, "paint": "one"}
# Whole-number settings and their limits.
NUMBERS = {"speed": (1, 10), "size": (1, 8), "width": (1, 6), "density": (1, 5)}
# "one" color, a "gradient" between two colors, or the Static "design".
PAINTS = {"one": ("color",), "gradient": ("color", "color2"),
          "design": ("design",)}
COLOR_FADE = ("breathing", "shift")    # effects that can't start from black
FILE_VERSION = 1


def _color(name, value):
    try:
        return lighting.parse_color(value)
    except (ValueError, TypeError, AttributeError):
        raise ValueError(f"{name} must be a color such as ff8000") from None


def _design(value):
    if not isinstance(value, dict) or len(value) != layout.KEY_COUNT:
        raise ValueError("the design must list every key")
    if set(value) != {str(i) for i in range(layout.KEY_COUNT)}:
        raise ValueError("the design must list every key once")
    return presets.parse({"keys": value})


def _expected(spec):
    """The names of the settings this effect needs."""
    if not isinstance(spec, dict) or not isinstance(spec.get("name"), str) \
            or spec["name"] not in EFFECTS:
        raise ValueError("unknown effect")
    settings = EFFECTS[spec["name"]][2]
    expected = {"name", *settings}
    if "paint" in settings:
        paint = spec.get("paint")
        if not isinstance(paint, str) or paint not in PAINTS:
            raise ValueError("unknown color choice")
        expected.update(PAINTS[paint])
    return expected


def parse(spec):
    """Check an effect description. Returns it with colors turned into tuples."""
    expected = _expected(spec)
    if set(spec) != expected:
        raise ValueError(f"wrong settings for {spec['name']}")
    parsed = {}
    for key, value in spec.items():
        if key in NUMBERS:
            low, high = NUMBERS[key]
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{key} must be a whole number from {low} to {high}")
        elif key == "direction":
            if not isinstance(value, str) or value not in lighting.WAVE_DIRECTIONS:
                raise ValueError("unknown direction")
        elif key == "reverse":
            if type(value) is not bool:
                raise ValueError("reverse must be on or off")
        elif key in ("color", "color2"):
            value = _color(key, value)
        elif key == "design":
            value = _design(value)
        parsed[key] = value
    if parsed["name"] in COLOR_FADE and not any(parsed["color"]):
        raise ValueError("pick a color other than black")
    return parsed


def _paint(effect):
    """The color each key has while it is lit."""
    if effect["paint"] == "design":
        return effect["design"]
    if effect["paint"] == "gradient":
        direction = effect.get("direction", "horizontal")
        # The blend follows the keyboard, so reversing the motion keeps it still.
        return lighting.gradient_colors(effect["color"], effect["color2"], direction)
    return {location: effect["color"] for location in range(layout.KEY_COUNT)}


def _plan(effect):
    """(frames, params) for a checked effect."""
    name, speed = effect["name"], effect["speed"]
    # How each kind of effect turns the slider into its own numbers. The values
    # at the default speeds are the ones tried or taken from GK6X's files.
    fade = 100 // speed            # speed 5 -> Count 20
    step = speed + 2               # degrees per tick: 3 to 12
    hold = 11 - speed              # ticks per frame: speed 7 -> 4
    if name == "breathing":
        return lighting.breathing_plan(effect["color"], count=fade)
    if name == "glow":
        return lighting.design_breathing_plan(effect["design"], count=fade)
    if name == "rainbow":
        return lighting.gradient_plan(count=360 // step)
    if name == "shift":
        return lighting.shift_plan(effect["color"], step=step)
    if name == "wave":
        return lighting.wave_plan(effect["direction"], step=step,
                                  spread=effect["size"] / 4, reverse=effect["reverse"])
    if name == "twinkle":
        return lighting.twinkle_plan(_paint(effect), hold=hold,
                                     density=effect["density"])
    motion = {"direction": effect["direction"], "reverse": effect["reverse"],
              "hold": hold}
    if name == "fill":
        return lighting.fill_plan(_paint(effect), **motion)
    build = lighting.sweep_plan if name == "sweep" else lighting.scanner_plan
    return build(_paint(effect), width=effect["width"], **motion)


def payload(spec):
    """The upload data for an effect. Raises ValueError if it can't be sent."""
    return lighting.dynamic_payload(*_plan(parse(spec)))


def preview(spec):
    """What the window draws, worked out from the same plan that is sent."""
    frames, params = _plan(parse(spec))
    lighting.dynamic_payload(frames, params)    # same limits as sending
    colors, kinds, steps = {}, set(), {}
    for kind, keys, rgb, count, _ in params:
        kinds.add(kind)
        for key in keys:
            if key < layout.KEY_COUNT:
                colors[str(key)] = presets.to_hex(tuple(rgb))
                total = 100 if kind == lighting.PARAM_BREATHING else 360
                steps[str(key)] = total // count if count else 0
    shown = {"colors": colors, "step": max(steps.values(), default=0)}
    if lighting.PARAM_RGB in kinds:
        return {"kind": "cycle", **shown}
    if lighting.PARAM_BREATHING in kinds:
        return {"kind": "breathe", **shown}
    return {"kind": "frames", **shown,
            "frames": [{"ticks": repeat,
                        "keys": [k for k in keys if k < layout.KEY_COUNT]}
                       for repeat, keys in frames]}


def catalog():
    """The effect list and settings, for the window to build its controls."""
    return [{"id": name, "title": title, "about": about, "settings": list(settings),
             "defaults": {**{k: v for k, v in DEFAULTS.items() if k in settings},
                          "speed": speed}}
            for name, (title, about, settings, speed) in EFFECTS.items()]


def save(path, spec):
    parse(spec)
    data = {"dk61_effect": FILE_VERSION, "effect": spec}
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def load(path):
    """The saved effect description, after checking it."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("dk61_effect") != FILE_VERSION:
        raise ValueError("not a DK61 effect file")
    parse(data.get("effect"))
    return data["effect"]
