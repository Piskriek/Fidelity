#!/usr/bin/env python3
"""Append one evidence event; refuse to extend a broken hash chain.

The chain is a consistency aid, not authentication or an immutable filesystem.
Concurrent writers must all use this helper and share a functioning file lock.
"""
import argparse
import hashlib
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


@contextmanager
def exclusive_lock(fd):
    if os.name == 'nt':
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)


def append(journal, kind, status, summary, artifact_paths):
    path = Path(journal)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, 'O_BINARY', 0), 0o600)
    try:
        with exclusive_lock(fd):
            with os.fdopen(os.dup(fd), 'rb') as reader:
                reader.seek(0)
                previous, count = None, 0
                for raw in reader:
                    if not raw.endswith(b'\n'):
                        raise ValueError('Incomplete journal line; refusing to rewrite or append.')
                    row = json.loads(raw)
                    supplied = row.pop('event_sha256')
                    if (row.get('sequence') != count + 1 or row.get('previous_event_sha256') != previous
                            or digest(row) != supplied):
                        raise ValueError('Journal chain does not match; refusing to rewrite or append.')
                    previous, count = supplied, count + 1
            artifacts = []
            for name in artifact_paths:
                data = Path(name).read_bytes()
                artifacts.append({'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
            entry = {'sequence': count + 1, 'sandbox_clock_utc': datetime.now(timezone.utc).isoformat(),
                     'kind': kind, 'status': status, 'summary': summary,
                     'artifacts': artifacts, 'previous_event_sha256': previous}
            entry['event_sha256'] = digest(entry)
            data = canonical(entry) + b'\n'
            if len(data) > 8192:
                raise ValueError('Journal entry too large.')
            if os.write(fd, data) != len(data):
                raise OSError('Partial append; preserve the journal and investigate.')
            os.fsync(fd)
            return entry
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('journal')
    parser.add_argument('kind')
    parser.add_argument('status')
    parser.add_argument('summary')
    parser.add_argument('--artifact', action='append', default=[])
    args = parser.parse_args()
    entry = append(args.journal, args.kind, args.status, args.summary, args.artifact)
    print(f"Recorded event {entry['sequence']}: {entry['kind']} / {entry['status']}")


if __name__ == '__main__':
    main()
