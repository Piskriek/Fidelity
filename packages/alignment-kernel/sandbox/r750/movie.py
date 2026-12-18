"""A side-by-side RGB24 movie and a pixel-only calibration observer."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from r748.pictures import CODES, H, W as PANEL, _Green
finally:
    sys.path.pop(0)

W = 2 * PANEL
FPS = 24
FRAMES = FPS * len(CODES)
KEY = "rbbxrxxrbrxbbrxrrxbbrxxb"[:20]
_STRIP = 32


def _panel(variant, code, x, down, red_x, blue_x):
    view = _Green(variant)
    if code == 0:
        view.tree(x)
    elif code == 1:
        view.house(x)
    elif code == 2:
        view.ball(x)
    elif code == 3:
        view.marker(x - 44, 32, 94, 59, "e92b36" if variant % 2 else "174adf")
    # Pan vertically before drawing the beacons. Even the tree starts at
    # y >= 20 + 16, and the lowest shadow ends at y <= 188 + 24.
    view.rows = [view.rows[0].copy() for _ in range(down)] + view.rows[:-down]
    view.oval(red_x, 18, 8, 8, "e12231")
    view.oval(blue_x, 18, 8, 8, "1559db")
    return view.rows


def frame(n):
    """Render one zero-based frame, with the left eye first on every row."""
    if type(n) is not int or not 0 <= n < FRAMES:
        raise ValueError("frame index")
    i = n // FPS
    phase = math.pi * (n + 0.5) / FPS
    d = (12, 24, 18, 36, 15)[i % 5]
    x = 192 + d // 2 - round(58 * math.cos(phase))
    down = 20 + round(4 * math.sin(phase))
    sway = round(9 * math.sin(phase))
    red, blue = 90 + sway, 285 + sway
    dr, db = {"r": (36, 12), "b": (12, 36), "x": (18, 18)}[KEY[i]]
    left = _panel(i // 5, CODES[i], x, down, red, blue)
    right = _panel(i // 5, CODES[i], x - d, down, red - dr, blue - db)
    # _Green stores a PNG filter byte before each scanline.
    return b"".join(a[1:] + b[1:] for a, b in zip(left, right))


def _centre(points):
    """Require one connected, compact spot."""
    if not 135 <= len(points) <= 245:
        return None
    xs, ys = zip(*points)
    if not (13 <= max(xs) - min(xs) <= 18 and 13 <= max(ys) - min(ys) <= 18):
        return None
    todo = [points.pop()]
    while todo:
        x, y = todo.pop()
        for p in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
            if p in points:
                points.remove(p)
                todo.append(p)
    if points:
        return None
    return sum(xs) / len(xs), sum(ys) / len(ys)


def observe(rgb):
    """Measure red and blue disparities from the top strip, or abstain."""
    if not isinstance(rgb, (bytes, bytearray)) or len(rgb) != W * H * 3:
        return None
    stop = W * _STRIP * 3
    red, blue = (set(), set()), (set(), set())
    for k, (r, g, b) in enumerate(zip(rgb[:stop:3], rgb[1:stop:3], rgb[2:stop:3])):
        if r > g + 80 and r > b + 90:
            spots = red
        elif b > g + 65 and b > r + 90:
            spots = blue
        else:
            continue
        y, u = divmod(k, W)
        eye, x = divmod(u, PANEL)
        spots[eye].add((x, y))
    disparities = []
    for eyes in (red, blue):
        a, b = map(_centre, eyes)
        if a is None or b is None or abs(a[1] - b[1]) > 1:
            return None
        d = round(a[0] - b[0])
        if d <= 0:
            return None
        disparities.append(d)
    return tuple(disparities)
