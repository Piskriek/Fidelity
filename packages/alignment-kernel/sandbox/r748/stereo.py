"""Rectified pinhole views of two points, drawn as fixed-size image markers."""

import struct
import zlib
from math import isqrt


_WIDTH, _HEIGHT = 400, 224
_FOCAL_PX, _BASELINE_MM = 360, 100
_NEAR_MM, _FAR_MM = 1000, 3000
_RED, _BLUE = b"\xe1\x22\x31", b"\x15\x59\xdb"

# Left red (x, y), left blue (x, y), initial red depth. Each layout is
# replayed with depths exchanged along the same left-camera rays. Mirrored
# rows also share one right view with opposite answers.
_LAYOUTS = (
    (140, 62, 314, 152, _NEAR_MM),
    (308, 174, 148, 72, _FAR_MM),
    (166, 154, 254, 48, _NEAR_MM),
    (270, 78, 162, 170, _NEAR_MM),
    (294, 78, 138, 170, _FAR_MM),
    (142, 154, 278, 48, _FAR_MM),
    (284, 174, 172, 72, _NEAR_MM),
    (164, 62, 290, 152, _FAR_MM),
)


def _panel(red_x, red_y, blue_x, blue_y):
    border = b"\x40\x49\x58"
    row = border * 3 + b"\xf7\xf8\xfa" * (_WIDTH - 6) + border * 3
    rows = [bytearray(row) for _ in range(_HEIGHT)]
    radius = 17
    for x, y, colour in ((red_x, red_y, _RED), (blue_x, blue_y, _BLUE)):
        for dy in range(-radius, radius + 1):
            dx = isqrt(radius**2 - dy**2)
            rows[y + dy][3 * (x - dx):3 * (x + dx + 1)] = colour * (2 * dx + 1)
    return rows


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _png(*panels):
    header = struct.pack(">IIBBBBB", _WIDTH * len(panels), _HEIGHT, 8, 2, 0, 0, 0)
    pixels = b"".join(b"\0" + b"".join(row) for row in zip(*panels))
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(pixels)) + _chunk(b"IEND", b""))


def _right_x(left_x, depth_mm):
    # Parallel optical axes, equal principal points. Both depths project exactly.
    disparity, remainder = divmod(_FOCAL_PX * _BASELINE_MM, depth_mm)
    if remainder:
        raise ValueError("Nonintegral stereo disparity")
    return left_x - disparity


def stereo(i: int) -> tuple[bytes, bytes, str, str]:
    """Return pair PNG, left PNG, panel-local x coordinates and nearer colour."""
    if type(i) is not int or not 0 <= i < 2 * len(_LAYOUTS):
        raise ValueError("Expected a stereo case index from 0 to 15")
    rx, ry, bx, by, red_z = _LAYOUTS[i // 2]
    blue_z = _FAR_MM if red_z == _NEAR_MM else _NEAR_MM
    if i % 2:
        red_z, blue_z = blue_z, red_z
    rr, br = _right_x(rx, red_z), _right_x(bx, blue_z)
    left = _panel(rx, ry, bx, by)
    right = _panel(rr, ry, br, by)
    numbers = (f"Horizontal centre positions in pixels within each camera view. "
               f"Red is at {rx} in the left view and {rr} in the right view. "
               f"Blue is at {bx} in the left view and {br} in the right view.")
    expected = "red" if red_z < blue_z else "blue"
    return _png(left, right), _png(left), numbers, expected
