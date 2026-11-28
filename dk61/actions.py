"""Operations shared by the command line and the window."""
from . import lighting, protocol as p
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
    payload = lighting.static_payload(colors)    # fail before touching hardware
    with keyboard_class() as keyboard:
        info = keyboard.identify()
        if not info["supported"]:
            raise IOError(f"unexpected model {info['model_id']}; nothing was changed")
        keyboard.send(p.CMD_CLEAR_LAYER_DATA, layer, data_type=p.DATA_LIGHTING)
        keyboard.send(p.CMD_WRITE_LIGHTING, layer, payload)
        keyboard.send(p.CMD_SET_LAYER, layer)
