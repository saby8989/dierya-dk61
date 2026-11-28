"""The desktop window.  Run:  .venv\\Scripts\\python -m dk61.app"""
from pathlib import Path

import webview

from .bridge import Bridge

# Also correct inside the .exe, where PyInstaller unpacks ui/ beside this module.
PAGE = Path(__file__).resolve().parent / "ui" / "index.html"
FILE_TYPES = ("DK61 file (*.json)",)


def create_window(bridge, **options):
    # A file:// address makes pywebview load the page directly, without starting
    # a local web server.
    options = {"width": 1200, "height": 800, "min_size": (980, 680),
               "background_color": "#1c1d1f", "text_select": False, **options}
    window = webview.create_window("DK61 Lighting", PAGE.as_uri(),
                                   js_api=bridge, **options)

    def dialog(kind):
        if kind.startswith("save"):
            names = {"save-keys": "my-keys.json", "save-effect": "my-effect.json"}
            name = names.get(kind, "my-design.json")
            result = window.create_file_dialog(
                webview.FileDialog.SAVE, save_filename=name, file_types=FILE_TYPES)
        else:
            result = window.create_file_dialog(
                webview.FileDialog.OPEN, file_types=FILE_TYPES)
        if not result:
            return None
        return result if isinstance(result, str) else result[0]

    bridge._dialog = dialog
    return window


def main():
    create_window(Bridge())
    webview.start()


if __name__ == "__main__":
    main()
