"""Raw RGB checks. No codec, file output, or model required."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from movie import frame, observe


def dots(red=37, blue=23, rise=0, extra=False):
    """Place independent test markers in reversed colour order."""
    rgb = bytearray(768 * 224 * 3)
    for x, y, colour in [(240, 15, 'ff0000'), (384+240-red, 15+rise, 'ff0000'),
                         (100, 16, '0000ff'), (384+100-blue, 16, '0000ff'),
                         (310, 15, 'ff0000' if extra else '000000')]:
        for dx in range(-8, 9):
            for dy in range(-8, 9):
                if dx*dx + dy*dy <= 64:
                    k = 3 * (768 * (y + dy) + x + dx)
                    rgb[k:k+3] = bytes.fromhex(colour)
    return rgb


class MovieTests(unittest.TestCase):
    def test_all_frames(self):
        key = "rbbxrxxrbrxbbrxrrxbb"
        kinds = (2, 3, 4, 0, 1, 2, 0, 1, 3, 4, 2, 1, 0, 3, 4, 1, 2, 0, 3, 4)
        colours = tuple(map(bytes.fromhex, ("704535", "ffe4ad", "fffefa", "25383e")))
        times = []
        for n in range(480):
            i = n // 24
            rgb = frame(n)
            self.assertIsInstance(rgb, bytes)
            self.assertEqual(len(rgb), 768 * 224 * 3)
            start = time.perf_counter()
            measured = observe(rgb)
            times.append(1000 * (time.perf_counter() - start))
            self.assertEqual(measured, dict(r=(36, 12), b=(12, 36), x=(18, 18))[key[i]], n)
            # The first distinctive pixel lies on the same row in each eye.
            body = rgb[32 * 768 * 3:]
            for kind, colour in enumerate(colours):
                pos = body.find(colour)
                self.assertEqual(pos >= 0, kinds[i] == kind, n)
                if pos >= 0:
                    y, x = divmod(pos // 3, 768)
                    self.assertLess(x, 384)
                    right = body.find(colour, 3 * (y * 768 + 384))
                    self.assertEqual(right - pos, 3 * (384 - (12, 24, 18, 36, 15)[i % 5]), n)
        print(f"480 raw observations in ms, mean {sum(times)/480:.2f}, max {max(times):.2f}")

    def test_unseen_geometry_and_strip(self):
        rgb = dots()
        self.assertEqual(observe(rgb), (37, 23))
        rgb[32 * 768 * 3:] = bytes.fromhex("ff0000") * (768 * 192)
        self.assertEqual(observe(rgb), (37, 23))

    def test_rejections(self):
        for n in (-1, 480, True, 0.0, None):
            with self.assertRaises(ValueError):
                frame(n)
        missing = dots()
        for y in range(32):
            k = 3 * (768 * y + 220)
            missing[k:k+120] = bytes(120)
        for bad in (None, b"", missing, frame(0)[:-1], frame(0) + b"!",
                    dots(extra=True), dots(rise=3), dots(red=-5), dots(blue=0)):
            self.assertIsNone(observe(bad))


if __name__ == "__main__":
    unittest.main()
