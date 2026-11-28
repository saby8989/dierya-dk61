# DK61 Lighting

A small Windows app for setting the lighting on a Dierya DK61 keyboard, written
because I couldn't find software that supported mine. Plain Python, with no extra
packages.

This is an unofficial hobby project. It is not affiliated with Dierya.

## Will it work with my keyboard?

It has only been tried on one keyboard:

| | |
|---|---|
| USB ID | `1EA7:0907` |
| Model ID | `656801823` ("DK61(Bluetooth5.1)" in GK6X's model list) |
| Firmware | v1.14 |

Other keyboards sold as "DK61" can use completely different hardware. The app
reads the model ID first and refuses to change anything if it doesn't match.

**Use at your own risk.** The keyboard's lighting can't be read back, so the app
can't back it up, and applying a design replaces the base layer's lighting.

## Using it

You need Windows, Python 3.9 or newer (including Tkinter, which the standard
installer includes) and the keyboard connected by USB cable.

Double-click `DK61 Lighting.pyw`, or run:

```powershell
python -m dk61.gui
```

Select keys, pick a colour, then click **Apply to keyboard**. The lights go off
after applying: press `Fn+]` once to show the new colours.

There is also a command line:

```powershell
python -m dk61 info
```

```powershell
python -m dk61 color ff8000
```

## What works

| Feature | Status |
|---|---|
| Reading the keyboard's IDs | Confirmed on the keyboard |
| One colour on every key (base layer) | Confirmed on the keyboard |
| Different colours per key | Built and tested in software, not yet confirmed on the keyboard |
| Lighting on layers 1-3 | A test on layer 3 showed nothing |
| Animated effects, key remapping, macros | Not built |

## Safety

`dk61/protocol.py` only allows reading the IDs, switching layers, and clearing or
writing lighting. Everything else is blocked, including the commands for firmware
updates, restarting into the bootloader and changing the USB identity.

## Tests

The tests use a fake keyboard, so nothing is sent to real hardware:

```powershell
python -m unittest -v
```

## Credits

The keyboard's protocol was worked out by others. This code was written with
their work as the reference:

- [GK6X](https://github.com/pixeltris/GK6X) by pixeltris
- [PerifMCP](https://github.com/Mucca03/PerifMCP) by Mucca03
- [GK64 USB protocol notes](https://gist.github.com/wgwoods/3b436da2097f17225cede02d7cfcb768) by wgwoods

Built with help from Claude Code.
