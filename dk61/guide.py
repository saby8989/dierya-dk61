"""The key guide shown in the app. Reference text only: nothing here talks to the
keyboard.

No manual for this version (power symbol on Tab) could be found, so every entry
says where it comes from. Do not add combinations from other DK61 versions.
"""

SOURCES = {
    "tried": "Tried on this keyboard",
    "both": "Keycap and model file",
    "keycap": "Keycap label",
    "model": "Model file",
    "faq": "Dierya FAQ",
    "unclear": "Not confirmed",
}

NOTE = ("This is not the printed manual. None could be found for this version of "
        "the DK61. Entries come from the labels on one DK61's keycaps, the list "
        "in GK6X's file for model 656801823, and Dierya's DK61 Bluetooth FAQ, "
        "which doesn't say which version it covers.")


def _rows(*entries):
    return [{"keys": keys, "action": action, "source": source}
            for keys, action, source in entries]


SECTIONS = [
    {"title": "Lighting", "rows": _rows(
        (["Fn", "]"], "Switch to the next lighting effect. Press once after Apply.", "tried"),
        (["Fn", "["], "Brightness up", "both"),
        (["Fn", "P"], "Brightness down", "both"),
        (["Fn", "'"], "Effect speed up", "model"),
        (["Fn", ";"], "Effect speed down", "model"),
        (["Fn", "\\"], "Has a lighting symbol. The model file writes \"Fn+]/|\", so it "
                       "may do the same as Fn+]. Not tried.", "unclear"),
        (["Fn", "Backspace"], "Has a lighting symbol. Exact action unknown.", "unclear"),
    )},
    {"title": "Layers", "rows": _rows(
        (["Fn", "Q"], "Driver layer or preset lighting layer", "both"),
        (["Fn", "W"], "Onboard layer 1 or preset lighting layer", "both"),
        (["Fn", "E"], "Onboard layer 2 or preset lighting layer", "both"),
        (["Fn", "R"], "Onboard layer 3 or preset lighting layer", "both"),
    )},
    {"title": "Power and Bluetooth", "rows": _rows(
        (["Fn", "Tab"], "Tab has a power symbol. How to use it, including how long "
                        "to hold it, is unknown.", "unclear"),
        (["Fn", "Z"], "Bluetooth device 1 (not in wired mode)", "faq"),
        (["Fn", "X"], "Bluetooth device 2 (not in wired mode)", "faq"),
        (["Fn", "C"], "Bluetooth device 3 (not in wired mode)", "faq"),
        (["Hold Fn", "Z, X or C"], "Hold for 6 seconds to start pairing. The light flashes.", "faq"),
    )},
    {"title": "Function keys", "rows": _rows(
        (["Fn", "1 to 9"], "F1 to F9", "keycap"),
        (["Fn", "0"], "F10", "keycap"),
        (["Fn", "-"], "F11", "keycap"),
        (["Fn", "="], "F12", "keycap"),
        (["Fn", "Esc"], "Probably ` and ~ (the label is very faint)", "unclear"),
    )},
    {"title": "Arrows and navigation", "rows": _rows(
        (["Fn", "/"], "Up arrow", "keycap"),
        (["Fn", "Right Alt"], "Left arrow", "keycap"),
        (["Fn", "Menu"], "Down arrow", "keycap"),
        (["Fn", "Right Ctrl"], "Right arrow", "keycap"),
        (["Fn", "U"], "Print Screen", "keycap"),
        (["Fn", "I"], "Scroll Lock", "keycap"),
        (["Fn", "O"], "Pause / Break", "keycap"),
        (["Fn", "J"], "Insert", "keycap"),
        (["Fn", "M"], "Delete", "keycap"),
        (["Fn", "K"], "Home", "keycap"),
        (["Fn", ","], "End", "keycap"),
        (["Fn", "L"], "Page Up", "keycap"),
        (["Fn", "."], "Page Down", "keycap"),
    )},
    {"title": "Media", "rows": _rows(
        (["Fn", "A"], "Play or pause", "keycap"),
        (["Fn", "S"], "Previous track", "keycap"),
        (["Fn", "D"], "Next track", "keycap"),
        (["Fn", "F"], "Speaker symbol, probably mute", "unclear"),
        (["Fn", "G"], "Speaker symbol, probably volume down", "unclear"),
        (["Fn", "H"], "Speaker symbol, probably volume up", "unclear"),
    )},
    {"title": "System", "rows": _rows(
        (["Fn", "Win"], "Win has a lock symbol, probably Windows key lock", "unclear"),
        (["Fn", "Esc", "Q"], "Warning: clears the settings on all layers. Not tested.", "model"),
    )},
]
