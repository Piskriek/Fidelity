from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from trial import (CHANNELS, PLAYERS, UNKNOWN, ABSENT, Witness, archive, generate,
                   identity, ledger, observer, player, pressure, reduce_world, sampled, script)


class Evidence(unittest.TestCase):
    def test_frozen_scenarios(self):
        from trial import run
        from mixed import control
        result = run()
        self.assertEqual(result["cells_sha256"],
                         "96c8ef68a0afcdcca07cb233a7ef57bc7abb824a23894528e7b54972f84f7dce")
        self.assertAlmostEqual(result["decision"]["delta"], -0.02330246913580247)
        self.assertEqual(result["decision"]["one_tick_delta"], 0)
        self.assertFalse(result["decision"]["passed"])
        for hits in (0,10,20,30):
            rates = control(hits)
            for p in PLAYERS:
                delta = rates[p+"_directed"]-rates[p+"_neutral"]
                self.assertEqual((delta>0)-(delta<0), (hits>10)-(hits<10))

    def test_after_reload_only_the_authorised_view_is_restored(self):
        raw = ledger(generate())
        blob = reduce_world(raw)
        with TemporaryDirectory() as folder:
            b, c = Path(folder)/'stream', Path(folder)/'world.saturn.json'
            b.write_bytes(blob)
            c.write_bytes(identity(blob))
            host = Witness(b.read_bytes(), c.read_bytes())
            self.assertEqual(host.regrow(), raw)
            # Hole 13 seed 0. A physical effort pulse remains private to the player.
            cue, channel = script(13, 0)
            self.assertEqual(channel, 5)
            for name, value in zip(PLAYERS, (True, None)):
                read = host.reader(36, name, cue)
                self.assertIs(read(cue-2,channel), value)

    def test_lossy_summary_cannot_recover_order_or_gaps(self):
        events = {0,8}
        sampled_times = {0,4,8}
        def look(t):
            return t in events if t in sampled_times else None
        self.assertEqual(sum(look(t) is True for t in range(12)), 2)
        self.assertEqual(len({bool(look(t)) for t in range(12) if look(t)}), 1)
        self.assertIsNone(look(5))
        self.assertIs(look(4), False)
        self.assertEqual(player([None]+[False]*5), UNKNOWN)
        self.assertEqual(player([False]*6), ABSENT)

    def test_counterfactual_missing_signal_cannot_change_observer_query(self):
        # Replace a real pulse with silence at tick 13. Both produce exactly the same
        # 4-tick poll, so a separate decision cannot use the unobserved truth.
        world, _ = archive(ledger(generate()))
        other, _ = archive(ledger((key, bytes([0])+data[1:] if key==(0,13) else data)
                                  for key,data in generate()))
        a,b = (w.reader(0,PLAYERS[0],15) for w in (world,other))
        self.assertTrue(a(13,0))
        self.assertFalse(b(13,0))
        for rate in (4,12):
            before = sampled(15,rate,"poll",a)
            replaced = sampled(15,rate,"poll",b)
            self.assertEqual(before,replaced)
            self.assertEqual(player(before),UNKNOWN)
            for policy in ("neutral","gap","directed"):
                for old in (*CHANNELS,None):
                    self.assertEqual(bytes(observer(before,policy,old)),
                                     bytes(observer(replaced,policy,old)))
            self.assertEqual(player(sampled(15,rate,"buffer",a)),0)
            self.assertEqual(player(sampled(15,rate,"buffer",b)),ABSENT)

    def test_dropped_does_not_mean_recovered(self):
        self.assertEqual(pressure(4,3)["dropped"],0)
        self.assertEqual(pressure(4,6),dict(interval=4,load=6,kept=108,dropped=108,backlog=0))
        self.assertEqual(pressure(12,2)["dropped"],36)
