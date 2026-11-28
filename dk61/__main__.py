"""Command line:  python -m dk61 info
               python -m dk61 color ff0000
"""
import argparse
import sys

from . import layout, lighting, protocol as p
from .actions import apply_lighting
from .device import Keyboard

LAYERS = {"base": p.LAYER_BASE, "1": p.LAYER_1, "2": p.LAYER_2, "3": p.LAYER_3}


def main():
    parser = argparse.ArgumentParser(prog="dk61")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("info", help="show the keyboard's IDs (changes nothing)")
    color = commands.add_parser(
        "color", help="set every key to one colour (replaces that layer's lighting)")
    color.add_argument("rgb", type=lighting.parse_color, help="RRGGBB, e.g. ff0000")
    color.add_argument("--layer", choices=LAYERS, default="base",
                       help="layer to overwrite (default: base)")
    args = parser.parse_args()

    if args.action == "info":
        with Keyboard() as keyboard:
            info = keyboard.identify()
        print(f"Model {info['model_id']}, firmware 0x{info['firmware_id']:08X} "
              f"v{info['version']}, "
              f"{'supported' if info['supported'] else 'NOT supported'}")
        return

    colors = {location: args.rgb for location in range(layout.KEY_COUNT)}
    apply_lighting(colors, LAYERS[args.layer])
    print(f"Sent to layer {args.layer}. Press Fn+] once to show it "
          "(confirmed on the base layer only).")


if __name__ == "__main__":
    try:
        main()
    except (OSError, p.BlockedCommand) as error:
        sys.exit(f"Error: {error}")
