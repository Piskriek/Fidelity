"""Independent flat fixtures for the R7.68 trusted host."""
import unittest
from struct import pack

from witness import Witness, identity, ledger, reduce_world


def reload_world(raw):
    blob = reduce_world(raw)
    return Witness(blob, identity(blob))


class WitnessTests(unittest.TestCase):
    def test_same_position_is_idempotent_but_conflicts_fail_in_either_order(self):
        rows = [((0, t), bytes((t, 63, 0))) for t in range(36)]
        self.assertEqual(ledger(rows[::-1] + [rows[4]]), b"".join(f for _, f in rows))
        for frame in (bytes((5, 63, 0)), bytes((4, 63, 1))):
            conflict = [((0, 4), frame)]
            for entries in (rows + conflict, conflict + rows):
                with self.assertRaisesRegex(ValueError, "conflicting frame"):
                    ledger(entries)
        with self.assertRaises(ValueError):
            ledger(rows[1:] + [rows[-1]])

    def test_repeated_chunks_preserve_each_occurrence_and_order(self):
        a, b = bytes((1, 63, 0)) * 4, bytes((32, 63, 0)) * 4
        x, y = a + b + a, b + a + b
        first, other = x + x + y, y + x + x
        raw = first + other + first
        world = reload_world(raw)
        self.assertEqual(tuple(map(len, world.levels)), (2, 2, 2))
        self.assertEqual(world.roots, (0, 1, 0))
        self.assertEqual(world.regrow(), raw)
        for case in (0, 2):
            read = world.reader(case, "Gert", 35)
            self.assertEqual([t for t in range(36) if read(t, 5)],
                             [4, 5, 6, 7, 16, 17, 18, 19, 24, 25, 26, 27, 32, 33, 34, 35])

    def test_independent_reload_and_pinned_identity(self):
        old = reduce_world(bytes((1, 1, 0)) * 36)
        new = reduce_world(bytes((0, 1, 0)) * 36)
        pin = identity(old)
        read = Witness(old, pin).reader(0, "Gert", 0)
        with self.assertRaisesRegex(ValueError, "snapshot mismatch"):
            Witness(new, pin)
        self.assertIs(Witness(new, identity(new)).reader(0, "Gert", 0)(0, 0), False)
        self.assertIs(read(0, 0), True)

    def test_concealed_changes_cannot_change_visible_readings(self):
        for player, peer, visible, hidden in (("Gert", "Lerato", 0, 5), ("Lerato", "Gert", 5, 0)):
            for pulse in (0, 1, 32, 33):
                world = reload_world(bytes((pulse, 1, 32)) * 36)
                read, other = world.reader(0, player, 35), world.reader(0, peer, 35)
                self.assertIs(read(35, visible), bool(pulse & (1 << visible)))
                self.assertIsNone(read(35, hidden))
                self.assertIs(other(35, hidden), bool(pulse & (1 << hidden)))

    def test_inclusive_horizon_and_invalid_addresses(self):
        world = reload_world(bytes((63, 63, 63)) * 36)
        for end in (0, 3, 4, 11, 12, 35):
            read = world.reader(0, "Gert", end)
            self.assertIs(read(0, 0), True)
            self.assertIs(read(end, 5), True)
            for tick, channel in ((-1, 0), (end + 1, 0), (0, -1), (0, 6), (False, 0), (0, True)):
                with self.assertRaises(ValueError):
                    read(tick, channel)
        for args in ((-1, "Gert", 0), (1, "Gert", 0), (0, "Gert", 36), (0, "guest", 0)):
            with self.assertRaises(ValueError):
                world.reader(*args)

    def test_truncation_and_dangling_references_even_with_matching_pin(self):
        # A single leaf, group and round, followed by one root index.
        blob = pack("<4sHH", b"EM68", 1, 1) + bytes(12) + pack("<4H", 1, 0, 0, 0) * 2 + bytes(2)
        self.assertEqual(Witness(blob, identity(blob)).regrow(), bytes(108))
        bad = [blob[:n] for n in range(len(blob))] + [blob + b"\0"]
        for offset in (22, 30, 36):
            bad.append(blob[:offset] + b"\1" + blob[offset + 1:])
        for index, malformed in enumerate(bad):
            with self.subTest(index=index), self.assertRaises(ValueError):
                Witness(malformed, identity(malformed))

    def test_maximum_rounds_with_wide_indices(self):
        raw = b"".join(bytes((i % 64, i // 64 % 64, i // 4096)) for i in range(1024 * 36))
        self.assertEqual(reload_world(raw).regrow(), raw)
        for bad in (b"", raw[:-1], raw + bytes(108), bytes([64]) + bytes(107)):
            with self.assertRaises(ValueError):
                reduce_world(bad)


if __name__ == "__main__":
    unittest.main()
