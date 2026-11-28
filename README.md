# DK61 Lighting

A Windows desktop app for setting the lighting on a Dierya DK61 keyboard, written
because I couldn't find software that supported mine. Built with Python, with an
interface made in HTML, CSS and JavaScript.

This is an unofficial hobby project. It is not affiliated with Dierya.

**[Download the latest release for Windows](https://github.com/saby8989/dierya-dk61/releases/latest)**

![The DK61 Lighting window: lighting modes, an on-screen keyboard and a color picker](docs/screenshot.png)

## Features

- Color every key the same, or give keys their own colors
- Breathing and rainbow animations that the keyboard runs by itself
- Save and open your color designs
- A searchable guide to the `Fn` key combinations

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

## Getting started

1. Download the `windows.zip` file from the
   [latest release](https://github.com/saby8989/dierya-dk61/releases/latest).
2. Extract the whole folder. The exe needs the files beside it.
3. Connect the keyboard with its USB cable.
4. Run `DK61 Lighting.exe`.

The app uses Microsoft's WebView2 component, which Windows 11 normally includes.
The exe is not signed, so Windows may warn you before opening it.

## Using it

Choose **Static** to select keys and color them, or **Breathing** or **Rainbow**
for an animation. In Static mode, click or drag to select keys, `Ctrl`+click to
add or remove one, and right-click a key to copy its color.

Click **Apply to keyboard**. The lights go off, so **press `Fn+]` once** to show
the result.

**Key guide** lists the `Fn` combinations. It is not the printed manual (none
could be found for this version), and each entry says where it comes from.

## Building from source

You need Windows and Python (developed with 3.14).

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The exe is created in `dist\DK61 Lighting`. To run the app without building:

```powershell
.\.venv\Scripts\python -m dk61.app
```

There is also a command line, which needs no extra packages:

```powershell
python -m dk61 info
```

```powershell
python -m dk61 color ff8000
```

A Mac version is not built. It would need new USB code, a build made on a Mac and
testing with the keyboard.

## What works

| Feature | Status |
|---|---|
| Reading the keyboard's IDs | Confirmed on the keyboard |
| One color on every key (base layer) | Confirmed on the keyboard |
| Different colors per key (base layer) | Confirmed on the keyboard with `W`, `A`, `S` and `D` |
| Lighting on layers 1-3 | A test on layer 3 showed nothing |
| Breathing animation | Confirmed on the keyboard in blue; other colors use the same format |
| Rainbow animation | Confirmed on the keyboard |
| Effect speed settings, custom animations, key remapping, macros | Not built |

## Safety

`dk61/protocol.py` only allows reading the IDs, switching layers, and clearing or
writing lighting. Everything else is blocked, including the commands for firmware
updates, restarting into the bootloader and changing the USB identity.

## Tests

The tests use a fake keyboard, so nothing is sent to real hardware. With the
project environment they include a test that opens the real window briefly:

```powershell
.\.venv\Scripts\python -m unittest -v
```

## Credits

The keyboard's protocol was worked out by others. This code was written with
their work as the reference:

- [GK6X](https://github.com/pixeltris/GK6X) by pixeltris
- [PerifMCP](https://github.com/Mucca03/PerifMCP) by Mucca03
- [GK64 USB protocol notes](https://gist.github.com/wgwoods/3b436da2097f17225cede02d7cfcb768) by wgwoods

Built with help from Claude Code.

## License

The code in this repo is released under the [MIT license](LICENSE).

The license does not cover third-party material. GK6X's license excludes its
keyboard data files, which it describes as another company's property. Those
files are not included here, but some details in this project were learned from
them: key positions, animation colors and settings, and some key guide entries.
