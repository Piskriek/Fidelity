"""Pixel-to-point checks against the original renderer and altered images."""

from pathlib import Path
import sys
import unittest
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "r748")]
from eyes import observe
from stereo import _chunk, _panel, _png, stereo


class EyesTests(unittest.TestCase):
    def test_original_pairs_and_mono_controls(self):
        for i in range(16):
            with self.subTest(i=i):
                pair, mono, _, near = stereo(i)
                self.assertIsNone(observe(mono))
                points = observe(pair)
                self.assertEqual(set(points), {"red", "blue"})
                for name, (_, _, depth) in points.items():
                    self.assertEqual(depth, 1000 if name == near else 3000)

    def test_camera_axes_and_scale(self):
        # Equal depth, different rays. One centre lies on the left optical axis.
        left = _panel(200, 112, 290, 67)
        right = _panel(180, 112, 270, 67)
        self.assertEqual(observe(_png(left, right)),
                         {"red": (0, 0, 1800), "blue": (450, 225, 1800)})

    def test_reprojection_at_new_depths(self):
        left = _panel(128, 176, 300, 40)
        for disparity in range(8, 61):
            with self.subTest(disparity=disparity):
                right = _panel(128 - disparity, 176, 300 - 9, 40)
                points = observe(_png(left, right))
                self.assertEqual(points["blue"][2], 4000)
                x, y, z = points["red"]
                self.assertGreater(z, 0)
                self.assertAlmostEqual(200 + 360 * x / z, 128)
                self.assertAlmostEqual(200 + 360 * (x - 100) / z, 128 - disparity)
                self.assertAlmostEqual(112 - 360 * y / z, 176)

    def test_bad_correspondences(self):
        left = _panel(100, 70, 300, 130)
        for right in (left, _panel(101, 70, 290, 130), _panel(90, 70, 300, 130),
                      _panel(90, 71, 290, 130), _panel(90, 70, 290, 129),
                      _panel(90, 70, 100, 70)):
            self.assertIsNone(observe(_png(left, right)))

    def test_invalid_markers(self):
        left = _panel(100, 70, 300, 130)
        for replacement in (b"\xf7\xf8\xfa", b"\xe1\x22\x30", b"\x15\x59\xdb"):
            right = _panel(90, 70, 290, 130)
            for row in right:
                row[:] = row.replace(b"\xe1\x22\x31", replacement)
            self.assertIsNone(observe(_png(left, right)))

        right = _panel(90, 70, 290, 130)
        extra = _panel(200, 70, 290, 130)
        for dest, src in zip(right, extra):
            dest[540:660] = src[540:660]
        self.assertIsNone(observe(_png(left, right)))

    def test_complete_disk_at_image_edge(self):
        left = _panel(77, 17, 382, 206)
        right = _panel(17, 17, 374, 206)
        self.assertEqual(observe(_png(left, right))["red"][2], 600)
        right[17][0:3] = b"\x40\x49\x58"  # Single missing boundary pixel
        self.assertIsNone(observe(_png(left, right)))

    def test_png_bounds_and_integrity(self):
        pair = stereo(0)[0]
        header, data, end = pair[:33], pair[41:-16], pair[-12:]
        raw = zlib.decompress(data)
        corrupt = bytearray(pair)
        corrupt[-13] ^= 1  # IDAT CRC
        for invalid in (None, b"", pair[:40], pair[1:], pair + b"\0", bytes(corrupt),
                        header + _chunk(b"IDAT", bytes(600000)) + end):
            self.assertIsNone(observe(invalid))
        for encoded in (b"bad", data[:-1], data + data, zlib.compress(raw[:-1]),
                        zlib.compress(raw * 8), zlib.compress(b"\1" + raw[1:])):
            self.assertIsNone(observe(header + _chunk(b"IDAT", encoded) + end))


if __name__ == "__main__":
    unittest.main()
