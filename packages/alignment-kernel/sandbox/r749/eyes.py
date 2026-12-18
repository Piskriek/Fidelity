"""Triangulate fully visible markers in a rectified pair of synthetic views."""

from math import isqrt
import struct
import zlib
from typing import Optional


_WIDTH, _HEIGHT = 400, 224  # Per eye
_CX, _CY = 200, 112
_FOCAL_PX, _BASELINE_MM = 360, 100
_COLOURS = {"red": b"\xe1\x22\x31", "blue": b"\x15\x59\xdb"}
_RADIUS = 17
_HALF_WIDTHS = tuple(isqrt(_RADIUS**2 - y**2) for y in range(-_RADIUS, _RADIUS + 1))
_BORDER = b"\x40\x49\x58" * 3
_ROW = _BORDER + b"\xf7\xf8\xfa" * (_WIDTH - 6) + _BORDER
_BACKGROUND = _ROW * _HEIGHT
_STRIDE = 1 + 2 * len(_ROW)  # PNG filter byte, left RGB row, right RGB row
_RAW_SIZE = _STRIDE * _HEIGHT


def _chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


_HEADER = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(
    ">IIBBBBB", 2 * _WIDTH, _HEIGHT, 8, 2, 0, 0, 0))
_END = _chunk(b"IEND", b"")


def _decode(png):
    """Accept only the fixture's single-IDAT, unfiltered RGB8 encoding."""
    if (type(png) is not bytes or len(png) > _RAW_SIZE + 1024
            or not png.startswith(_HEADER) or not png.endswith(_END)):
        return None
    block = png[len(_HEADER):-len(_END)]
    data = block[8:-4]
    if block != _chunk(b"IDAT", data):
        return None
    decoder = zlib.decompressobj()
    try:
        raw = decoder.decompress(data, _RAW_SIZE + 1)
    except zlib.error:
        return None
    if (len(raw) != _RAW_SIZE or not decoder.eof or decoder.unused_data
            or any(raw[::_STRIDE])):
        return None
    return raw


def _centres(raw, offset):
    rows = range(1 + offset, len(raw), _STRIDE)
    panel = bytearray().join(raw[i:i + len(_ROW)] for i in rows)
    centres = {}
    for name, colour in _COLOURS.items():
        # The top scanline of an intact disk consists of one pixel.
        first = panel.find(colour)
        if first < 0 or first % 3:
            return None
        top, x = divmod(first // 3, _WIDTH)
        if not _RADIUS <= x < _WIDTH - _RADIUS or top + 2 * _RADIUS >= _HEIGHT:
            return None
        for y, half in enumerate(_HALF_WIDTHS, top):
            start = 3 * (y * _WIDTH + x - half)
            run = colour * (2 * half + 1)
            if not panel.startswith(run, start):
                return None
            end = start + len(run)
            panel[start:end] = _BACKGROUND[start:end]
        centres[name] = x, top + _RADIUS
    # Erasing both complete disks must leave no duplicates or stray pixels.
    return centres if panel == _BACKGROUND else None


def observe(png: bytes) -> Optional[dict[str, tuple[float, float, float]]]:
    """Return millimetres from the left camera (right, up, forward), or abstain."""
    raw = _decode(png)
    if raw is None:
        return None
    left, right = _centres(raw, 0), _centres(raw, len(_ROW))
    if left is None or right is None:
        return None
    points = {}
    for name, (x, y) in left.items():
        u, v = right[name]
        disparity = x - u
        if disparity <= 0 or y != v:
            return None
        points[name] = ((x - _CX) * _BASELINE_MM / disparity,
                        (_CY - y) * _BASELINE_MM / disparity,
                        _FOCAL_PX * _BASELINE_MM / disparity)
    return points
