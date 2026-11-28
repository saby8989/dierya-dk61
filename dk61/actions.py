"""Operations shared by the command line and the window."""
from . import effects, keymap, lighting, protocol as p
from .device import Keyboard


def check_connection(keyboard_class=Keyboard):
    """Read the keyboard's IDs. Changes nothing."""
    with keyboard_class() as keyboard:
        return keyboard.identify()


def apply_lighting(colors, layer=p.LAYER_BASE, keyboard_class=Keyboard):
    """Replace a layer's lighting with per-key colours, then select that layer.

    colors maps LocationCode to (r, g, b). On the base layer the lights stay off
    afterwards until Fn+] is pressed once.
    """
    # Building the payload first means bad input fails before touching hardware.
    _upload(lighting.static_payload(colors), layer, keyboard_class)


def apply_effect(spec, keyboard_class=Keyboard):
    """Replace the base layer with an animation the keyboard runs by itself.
    Like static colors, it appears after Fn+] is pressed once. See effects.py for
    what spec holds."""
    _upload(effects.payload(spec), p.LAYER_BASE, keyboard_class)


def apply_keys(layer, remaps, keyboard_class=Keyboard):
    """Replace the normal keys on layer 1, 2 or 3, then select that layer.

    remaps maps LocationCode to (action id, modifier names). Keys not listed go
    back to what is built into the keyboard, so anything set up on this layer by
    other software is lost. The Fn combinations are not touched.
    """
    if layer not in keymap.LAYERS:
        raise ValueError("keys can only be changed on layers 1 to 3")
    target = keymap.LAYERS[layer]
    keymap.table(remaps, p.KEY_SLOTS_MIN)    # bad input fails before any hardware
    with keyboard_class() as keyboard:
        info = keyboard.identify()
        if not info["supported"]:
            raise IOError(f"unexpected model {info['model_id']}; nothing was changed")
        payload = keymap.table(remaps, info["key_slots"])
        # Run the safety checks on the real table before anything is erased.
        p.build_reports(p.CMD_WRITE_KEYS, target, payload)
        keyboard.send(p.CMD_CLEAR_LAYER_DATA, target, data_type=p.DATA_KEYS)
        keyboard.send(p.CMD_WRITE_KEYS, target, payload)
        keyboard.send(p.CMD_SET_LAYER, target)


def reset_keys(layer, keyboard_class=Keyboard):
    """Put every normal key on a layer back to what is built into the keyboard."""
    apply_keys(layer, {}, keyboard_class=keyboard_class)


def _upload(payload, layer, keyboard_class):
    with keyboard_class() as keyboard:
        info = keyboard.identify()
        if not info["supported"]:
            raise IOError(f"unexpected model {info['model_id']}; nothing was changed")
        keyboard.send(p.CMD_CLEAR_LAYER_DATA, layer, data_type=p.DATA_LIGHTING)
        keyboard.send(p.CMD_WRITE_LIGHTING, layer, payload)
        keyboard.send(p.CMD_SET_LAYER, layer)
