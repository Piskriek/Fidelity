"""Trusted simulation host. Expose a bound reader, never the shared table, to a policy."""
from hashlib import sha256
from struct import pack, unpack_from
from schemas.saturn_cartridge import create_cartridge, parse_cartridge_bytes, serialize_cartridge

WORLD = "golf-r768"
CHANNELS = ("sight", "warning", "turf", "swing", "slope", "effort")
PLAYERS = ("Gert", "Lerato")
WIDTHS = (4, 3, 3)
TICKS = 36
FREEZE = "6f925e81a8beb16f23aa54a0faf3fbfa30d1110c"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ledger(entries):
    """Each (round,tick) owns one immutable frame: pulse mask + two capture masks."""
    rows = {}
    for key, frame in entries:
        r, t = key
        require(type(r) is int and 0 <= r < 1024 and type(t) is int and 0 <= t < TICKS, "position")
        require(type(frame) is bytes and len(frame) == 3 and max(frame) < 64, "six-bit frame")
        require(rows.setdefault(key, frame) == frame, "conflicting frame")
    ordered = sorted(rows)
    require(ordered and len(rows) % TICKS == 0 and
            all(key == divmod(i, TICKS) for i, key in enumerate(ordered)), "incomplete world")
    return b"".join(rows[k] for k in ordered)


def reduce_world(raw):
    """Intern equal chunks, not equal event identities. Preserve every reference in order."""
    require(type(raw) is bytes and 0 < len(raw) <= 1024*108 and
            len(raw) % 108 == 0 and max(raw) < 64, "world bytes")
    stream = bytearray(pack("<4sH", b"EM68", len(raw)//108))
    stride = 3
    for width in WIDTHS:
        size = width*stride
        table = {}
        refs = bytearray()
        for start in range(0, len(raw), size):
            chunk = raw[start:start+size]
            refs.extend(pack("<H", table.setdefault(chunk, len(table))))
        stream.extend(pack("<H", len(table)))
        stream.extend(b"".join(table))
        raw, stride = bytes(refs), 2
    return bytes(stream) + raw


def identity(blob):
    """Bind identity, representation and whole-snapshot digest inside the Saturn core."""
    card = create_cartridge(
        ren=dict(cartridge_id=WORLD, domain="sandbox", schema_version="1.0", long_count=0),
        isnad=dict(origin_model="synthetic-r768", git_commit=FREEZE,
                   timestamp_utc="2026-12-19T06:40:33Z", test_run_id="r768",
                   verified_by="offline roundtrip check"),
        core_invariants=[WORLD, "ordered 36-tick rounds, no cross-player reads",
                         "missing is unknown", "snapshot sha256 "+sha256(blob).hexdigest()],
        state_vector=dict(flags_8bit=0, unknown_slots=[]), pointers=[], commentary_log=[])
    return serialize_cartridge(card)


class Witness:
    def __init__(self, blob, trusted_card):
        # The caller pins the complete card outside this stream. A checksum is not a signature.
        require(type(blob) is bytes and 12 <= len(blob) <= 256*1024, "snapshot size")
        parse_cartridge_bytes(trusted_card)
        require(identity(blob) == trusted_card, "snapshot mismatch")
        magic, n = unpack_from("<4sH", blob)
        require(magic == b"EM68" and 0 < n <= 1024, "snapshot header")
        levels = []
        offset, stride = 6, 3
        for width in WIDTHS:
            require(offset+2 <= len(blob), "short count")
            count, = unpack_from("<H", blob, offset)
            size = stride*width
            offset += 2
            end = offset+count*size
            require(count and end <= len(blob), "short table")
            level = tuple(blob[i:i+size] for i in range(offset, end, size))
            if not levels:
                require(all(max(chunk) < 64 for chunk in level), "invalid bits")
            else:
                require(all(ref < len(levels[-1]) for chunk in level
                            for ref in unpack_from("<3H", chunk)), "broken reference")
            levels.append(level)
            offset, stride = end, 2
        require(offset+2*n == len(blob), "root length")
        self.roots = unpack_from(f"<{n}H", blob, offset)
        require(max(self.roots) < len(levels[-1]), "broken root")
        self.levels = tuple(levels)

    def _frame(self, case, tick):
        require(type(case) is int and 0 <= case < len(self.roots)
                and type(tick) is int and 0 <= tick < TICKS, "frame address")
        block, within = divmod(tick, 12)
        group, i = divmod(within, 4)
        a, b, c = self.levels
        mid, = unpack_from("<H", c[self.roots[case]], 2*block)
        leaf, = unpack_from("<H", b[mid], 2*group)
        return a[leaf][3*i:3*i+3]

    def regrow(self):
        return b"".join(self._frame(i, t) for i in range(len(self.roots)) for t in range(TICKS))

    def reader(self, case, player, through):
        """A captured signal may be recalled. A concealed one is always unknown."""
        self._frame(case, through)
        mask = 1 + PLAYERS.index(player)

        def read(tick, channel):
            require(type(tick) is int and 0 <= tick <= through, "outside observer horizon")
            require(type(channel) is int and 0 <= channel < 6, "bad channel")
            frame = self._frame(case, tick)
            bit = 1 << channel
            return bool(frame[0] & bit) if frame[mask] & bit else None
        return read
