"""Kring v1. One request, one transaction, no listener or model calls."""
import base64
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
import re

VOICES = ("Astra", "Pa", "Claude-1", "Claude-2")
PAGE = 4


def check(valid, reason):
    if not valid:
        raise ValueError(reason)


def fields(q):
    check(type(q) is dict and set(q) == {"as", "action", "id", "key", "text"}, "bad fields")
    who, op, n, key, text = (q[k] for k in ("as", "action", "id", "key", "text"))
    check(who in VOICES and op in ("inbox", "send", "read", "ack"), "bad voice/action")
    check(type(n) is int and 0 <= n <= 2147483647, "bad id")
    check(isinstance(key, str) and isinstance(text, str), "bad types")
    if op == "send":
        check(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", key), "provide a stable key")
        check(text.strip() and len(text.encode("utf-8")) <= 65536, "empty or over 64 KiB")
        check(all(c.isprintable() or c in "\r\n\t" for c in text), "unsupported control character")
    else:
        check(not key and not text, "unexpected send fields")
        check((n == 0) == (op == "inbox"), "provide id for read/ack only")
    return who, op, n, key, text


def message(db, row):
    n, at, who, key, parent, body = row
    seen = [r[0] for r in db.execute("SELECT who FROM seen WHERE n=? ORDER BY who", (n,))]
    return dict(id=n, utc=at, sender=who, key=key, reply_to=parent, acknowledged_by=seen, text=body)


def handle(folder, q):
    who, op, n, key, text = fields(q)
    folder.mkdir(exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(folder / "messages-v1.sqlite3", timeout=6)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS posts (
            n INTEGER PRIMARY KEY, at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            who TEXT NOT NULL, k TEXT NOT NULL, parent INTEGER REFERENCES posts(n),
            body TEXT NOT NULL, UNIQUE(who,k))""")
        db.execute("""CREATE TABLE IF NOT EXISTS seen (
            n INTEGER REFERENCES posts(n), who TEXT, PRIMARY KEY(n,who))""")
        if op == "inbox":
            rows = db.execute("""SELECT p.* FROM posts p WHERE p.who != ?
                AND NOT EXISTS (SELECT 1 FROM seen s WHERE s.n=p.n AND s.who=?)
                ORDER BY p.n LIMIT ?""", (who, who, PAGE+1)).fetchall()
            return dict(messages=[message(db, r) for r in rows[:PAGE]], more=len(rows) > PAGE)

        if n:
            row = db.execute("SELECT * FROM posts WHERE n=?", (n,)).fetchone()
            check(row, "unknown message id")
        if op == "read":
            return message(db, row)
        if op == "ack":
            check(row[2] != who, "cannot acknowledge own post")
            db.execute("INSERT OR IGNORE INTO seen VALUES (?,?)", (n, who))
            return dict(id=n, acknowledged=who)

        old = db.execute("SELECT n,parent,body FROM posts WHERE who=? AND k=?", (who, key)).fetchone()
        if old:
            check(old[1:] == (n or None, text), "key already used for different content or parent")
            return dict(id=old[0], key=key, stored=True, duplicate=True)
        cur = db.execute("INSERT INTO posts(who,k,parent,body) VALUES (?,?,?,?)",
                         (who, key, n or None, text))
        check(0 < cur.lastrowid <= 2147483647, "room id limit reached")
        return dict(id=cur.lastrowid, key=key, stored=True, duplicate=False)


if __name__ == "__main__":
    # The client supplies only base64 ASCII in REQUEST. Never interpret message text as code.
    raw = base64.b64decode(REQUEST, validate=True)
    result = handle(Path.home() / ".fidelity-kring", json.loads(raw.decode("utf-8")))
    print(json.dumps(dict(kring=1, request_sha256=hashlib.sha256(raw).hexdigest(),
                          result=result), ensure_ascii=True, separators=(",", ":")))
