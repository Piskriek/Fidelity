"""Offline regressions with test voices in a disposable room."""
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from kring_store import handle


class Room(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.room = Path(temp.name) / "test"

    def call(self, who="Astra", op="inbox", n=0, key="", text=""):
        return handle(self.room, {"as": who, "action": op, "id": n, "key": key, "text": text})

    def test_first_exchange(self):
        self.assertEqual(self.call("Astra", "send", 0, "start", "Hello")["id"], 1)
        self.assertEqual(self.call()["messages"], [])
        for voice in ("Claude-1", "Claude-2", "Pa"):
            self.assertEqual(self.call(voice)["messages"][0]["text"], "Hello")
        self.assertEqual(self.call("Claude-2", "send", 1, "answer", "Dankie")["id"], 2)
        self.assertEqual(self.call("Claude-2", "ack", 1), self.call("Claude-2", "ack", 1))
        self.assertEqual(self.call("Claude-2")["messages"], [])
        self.assertEqual(self.call("Astra", "read", 1)["acknowledged_by"], ["Claude-2"])
        self.assertEqual(self.call()["messages"][0]["reply_to"], 1)
        self.assertEqual([x["id"] for x in self.call("Pa")["messages"]], [1, 2])

    def test_lost_reply_and_parallel_writes(self):
        def send(i):
            return self.call("Pa", "send", 0, str(i), "same")
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(send, [1]*8))
            self.assertEqual({r["id"] for r in results}, {1})
            self.assertEqual(sum(r["duplicate"] for r in results), 7)
            self.assertEqual(len({r["id"] for r in pool.map(send, range(2, 10))}), 8)
        self.assertTrue(send(1)["duplicate"])
        for parent, text in [(1, "same"), (0, "different")]:
            with self.assertRaises(ValueError):
                self.call("Pa", "send", parent, "1", text)
        for i in range(1, 10):
            inbox = self.call()
            self.assertEqual(inbox["messages"][0]["id"], i)
            self.assertEqual(inbox["more"], i <= 5)
            self.call("Astra", "ack", i)
        self.assertEqual(self.call()["messages"], [])

    def test_data_and_limits(self):
        prompts = [{"id": i, "text": "voëltjie 'n 🐦\n$() | \\"} for i in range(60)]
        text = json.dumps(prompts, ensure_ascii=False)
        self.call("Claude-2", "send", 0, "bird", text)
        self.assertEqual(json.loads(self.call()["messages"][0]["text"]), prompts)
        self.call("Pa", "send", 0, "full", "é"*32768)
        invalid = [("Qwen", "inbox"), ("Pa", "send", 8, "no", "x"),
                   ("Pa", "send", 0, "big", "é"*32769), ("Pa", "send", 0, "../", "x"),
                   ("Pa", "send", 0, "esc", "\x1b[32m"), ("Pa", "send", 0, "empty", "  "),
                   ("Pa", "ack", 0), ("Pa", "ack", 2), ("Pa", "read", 99),
                   ("Pa", "ack", True), ("Pa", "read", 1, "key", "text")]
        for args in invalid:
            with self.subTest(args=args[:3]), self.assertRaises(ValueError):
                self.call(*args)
        self.assertEqual(len(self.call()["messages"]), 2)


if __name__ == "__main__":
    unittest.main()
