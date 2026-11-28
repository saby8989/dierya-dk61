"""Draw the app icon (a lit keycap) and write assets/dk61.ico.
Standard library only.  Run:  python tools/make_icon.py
"""
import struct
import zlib
from pathlib import Path

SIZES = (16, 24, 32, 48, 64, 128, 256)
SAMPLES = 4    # per pixel in each direction, for smooth edges
SPECTRUM = [(255, 60, 60), (255, 170, 0), (60, 220, 90), (0, 200, 255),
            (70, 90, 255), (200, 60, 255)]


def inside(x, y, left, top, right, bottom, radius):
    if not (left <= x <= right and top <= y <= bottom):
        return False
    dx = max(left + radius - x, 0, x - (right - radius))
    dy = max(top + radius - y, 0, y - (bottom - radius))
    return dx * dx + dy * dy <= radius * radius


def spectrum(f):
    f = min(max(f, 0), 0.999) * (len(SPECTRUM) - 1)
    a, b = SPECTRUM[int(f)], SPECTRUM[int(f) + 1]
    return tuple(a[i] + (b[i] - a[i]) * (f % 1) for i in range(3))


def color_at(x, y):
    """x and y run from 0 to 1. Returns (r, g, b, a)."""
    if inside(x, y, .22, .16, .78, .66, .09):          # keycap top
        return (236, 234, 230, 255)
    if inside(x, y, .12, .08, .88, .78, .13):          # keycap body
        return (58, 62, 68, 255)
    if inside(x, y, .10, .68, .90, .94, .12):          # light under the key
        return (*spectrum((x - .10) / .80), 255)
    return (0, 0, 0, 0)


def png(size):
    rows = bytearray()
    for py in range(size):
        rows.append(0)    # PNG filter: none
        for px in range(size):
            total = [0, 0, 0, 0]
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    r, g, b, a = color_at((px + (sx + .5) / SAMPLES) / size,
                                          (py + (sy + .5) / SAMPLES) / size)
                    for i, v in enumerate((r * a, g * a, b * a, a)):
                        total[i] += v
            alpha = total[3]
            rgb = [round(v / alpha) if alpha else 0 for v in total[:3]]
            rows += bytes((*rgb, round(alpha / SAMPLES ** 2)))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def main():
    images = [png(size) for size in SIZES]
    offset = 6 + 16 * len(images)
    directory = struct.pack("<HHH", 0, 1, len(images))
    for size, image in zip(SIZES, images):
        edge = size % 256    # 0 means 256
        directory += struct.pack("<BBBBHHII", edge, edge, 0, 0, 1, 32,
                                 len(image), offset)
        offset += len(image)
    target = Path(__file__).resolve().parent.parent / "assets" / "dk61.ico"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(directory + b"".join(images))
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
