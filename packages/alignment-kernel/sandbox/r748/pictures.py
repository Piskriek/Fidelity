"""Original stills for two pixel-only probes. No labels or ancillary PNG chunks."""
import math
import struct
import zlib

W, H = 384, 224
CODES = (2, 3, 4, 0, 1, 2, 0, 1, 3, 4, 2, 1, 0, 3, 4, 1, 2, 0, 3, 4)
_STRIDE = W * 3 + 1


def _chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))


_HEADER = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
_END = _chunk(b"IEND", b"")


def rgb(png):
    """Decode only our single-IDAT, unfiltered RGB8 format, without scene input."""
    if not png.startswith(_HEADER) or not png.endswith(_END):
        raise ValueError("unexpected PNG format")
    chunk = png[len(_HEADER):-len(_END)]
    compressed = chunk[8:-4]
    if chunk != _chunk(b"IDAT", compressed):
        raise ValueError("invalid IDAT length, type or CRC")
    stream = zlib.decompressobj()
    rows = stream.decompress(compressed, H * _STRIDE + 1)
    if not stream.eof or stream.unused_data or len(rows) != H * _STRIDE or any(rows[::_STRIDE]):
        raise ValueError("invalid PNG scanlines")
    return b"".join(rows[k+1:k+_STRIDE] for k in range(0, len(rows), _STRIDE))


class _Green:
    def __init__(self, variant):
        # Each five-scene block contains all five outcomes on the same terrain.
        self.rows = [bytearray(_STRIDE) for _ in range(H)]
        sky = ("a5d9e8", "c6daef", "f6dfc7", "bfe7dc")[variant]
        self.box(0, 0, W, H, sky)
        for x in (52 + 35 * variant, 305 - 20 * variant):
            self.oval(x, 45, 37, 8, "f9fcf8")
            self.oval(x-6, 38, 16, 12, "f9fcf8")
            self.oval(x+10, 42, 13, 9, "f9fcf8")
        self.oval(305 - 50 * variant, 144, 275, 66, "679d78")
        self.oval(60 + 70 * variant, 161, 320, 66, "488463")
        self.box(0, 124, W, H-124, "65a352")
        self.oval(192, 179, 212, 52, "8fc259")
        self.oval(187, 181, 199, 47, "a8d369")

    def box(self, x, y, w, h, colour):
        left, right = max(0, x), min(W, x+w)
        if left >= right:
            return
        strip = bytes.fromhex(colour) * (right-left)
        for j in range(max(0, y), min(H, y+h)):
            self.rows[j][1+left*3:1+right*3] = strip

    def oval(self, x, y, a, b, colour):
        for dy in range(-b, b+1):
            dx = math.isqrt(a*a*(b*b-dy*dy)) // b
            self.box(x-dx, y+dy, 2*dx+1, 1, colour)

    def marker(self, x, y, w, h, colour, pole=True):
        if pole:
            self.oval(x, 174, 14, 5, "203b33")
            self.box(x-3, y-4, 6, 178-y, "25383e")
            self.box(x-2, y-3, 1, 176-y, "607980")
        self.box(x+3, y, w, h, colour)

    def tree(self, x):
        self.oval(x, 177, 53, 7, "74ac51")
        self.box(x-13, 87, 26, 91, "704535")
        self.box(x-10, 93, 8, 83, "a16b45")
        for j in range(33):
            for side in (-1, 1):
                self.box(x+side*j-5, 137-j, 11, 13, "704535")
        self.oval(x, 72, 49, 52, "176441")
        self.oval(x-33, 84, 38, 36, "23834b")
        self.oval(x+31, 81, 39, 42, "176441")
        self.oval(x-9, 62, 41, 39, "309c52")
        self.oval(x-21, 52, 23, 20, "60ba5c")

    def house(self, x):
        self.oval(x, 177, 83, 8, "74ac51")
        self.box(x+29, 43, 20, 50, "89493a")
        self.box(x-63, 96, 126, 82, "ffe4ad")
        for j in range(70):
            radius = j*79//69
            self.box(x-radius, 30+j, radius*2+1, 1, "bc4938")
        self.box(x-79, 100, 159, 6, "783934")
        self.box(x-15, 123, 30, 55, "784834")
        self.oval(x+8, 152, 3, 3, "ffd165")
        for cx in (x-40, x+40):
            self.box(cx-15, 119, 30, 31, "fffaf0")
            for dx in (-11, 2):
                for y in (123, 136):
                    self.box(cx+dx, y, 10, 10, "47768a")

    def ball(self, x):
        self.oval(x, 178, 68, 10, "74ac51")
        self.oval(x, 114, 66, 66, "527287")
        self.oval(x, 114, 64, 64, "c5d7e2")
        self.oval(x-5, 108, 59, 58, "fffefa")
        for j in range(-3, 4):
            for k in range(-3, 4):
                dx, dy = 17*k + 8*(j % 2), 16*j
                if dx*dx + dy*dy < 56**2:
                    self.oval(x+dx, 114+dy, 5, 4, "b4ccdb")
                    self.oval(x+dx, 115+dy, 4, 3, "deebf2")

    def png(self):
        return _HEADER + _chunk(b"IDAT", zlib.compress(b"".join(self.rows))) + _END


def flag(i):
    """Render a colour/side trial or withhold the image on four controls."""
    if type(i) is not int or not 0 <= i < 24:
        raise ValueError("flag index")
    if i >= len(CODES):
        return None
    variant, code = i // 5, CODES[i]
    picture = _Green(variant)
    red, blue = "e92b36", "174adf"
    if code != 4:
        x = (31, 73, 47, 59)[variant] + (192 if code in (1, 3) else 0)
        picture.marker(x, (39, 25, 46, 31)[variant], (88, 73, 91, 79)[variant],
                       (51, 44, 57, 49)[variant], red if code in (0, 3) else blue)
    elif i == 9:
        picture.marker(48, 36, 83, 53, red)
        picture.marker(244, 28, 89, 57, blue)
    elif i == 14:
        picture.marker(61, 41, 81, 52, blue, pole=False)
    elif i == 19:
        picture.marker(145, 34, 88, 53, red)
    # Trial 2 is an empty green.
    return picture.png()


def objects(i):
    """Render one tree, house, golf ball or flag, or an empty/mixed control."""
    if type(i) is not int or not 0 <= i < len(CODES):
        raise ValueError("object index")
    variant, code = i // 5, CODES[i]
    picture = _Green(3-variant)
    x = (152, 235, 183, 207)[variant]
    if code == 0:
        picture.tree(x)
    elif code == 1:
        picture.house(x)
    elif code == 2:
        picture.ball(x)
    elif code == 3:
        picture.marker(x-44, 32, 94, 59, "e92b36" if variant % 2 else "174adf")
    elif i == 9:
        picture.house(98)
        picture.tree(281)
    elif i == 14:
        picture.ball(105)
        picture.marker(229, 39, 82, 48, "e92b36")
    elif i == 19:
        picture.tree(99)
        picture.ball(272)
    return picture.png()
