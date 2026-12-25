"""One question to a model that is already open on the big PC. Sent over SSH on stdin, never written to disk there.

why= visit without moving anything.

It checks which model is open and whether the resident program is awake. It then asks once with the observed window.
Model residency can change between the check and the chat call.
One JSON request on stdin, one JSON reply on stdout. A dropped link ends the helper.
"""
import datetime, http.client, json, os, re, sqlite3, sys, threading, time
from pathlib import Path

PORT = 11434
STAY = '40s'          # short on purpose: the resident program expects the model to leave soon after use
ROOM = 2048           # the bounds below are per 2,048 tokens of window


class No(Exception):
    """A refusal. Only its short code travels back."""


def api(path, payload=None, timeout=60):
    c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=timeout)
    try:
        body = None if payload is None else json.dumps(payload).encode()
        c.request('GET' if body is None else 'POST', '/api/' + path, body, {'Content-Type': 'application/json'})
        r = c.getresponse()
        raw = r.read((1 << 20) + 1)
        if r.status != 200 or len(raw) > 1 << 20:
            raise No('bad-reply')
        return json.loads(raw)
    except TimeoutError:
        raise No('timeout')
    except (OSError, http.client.HTTPException):
        raise No('unreachable')
    except ValueError:
        raise No('bad-reply')
    finally:
        c.close()


def clock_file(name):
    p = Path(str(name))
    if not name or p.is_absolute() or p.drive or p.root or '..' in p.parts:
        raise No('not-set-up')
    return Path(os.environ['LOCALAPPDATA']) / p


def must_sleep(clock):
    """Return only when the resident program is surely asleep. Its clock and its guard are read, never anybody's words."""
    if not clock.is_file():
        raise No('uncertain')
    try:
        db = sqlite3.connect(clock.as_uri() + '?mode=ro', uri=True, timeout=2)
        try:
            row = db.execute('SELECT state,updated FROM river WHERE id=1').fetchone()
        finally:
            db.close()
        if not row or not isinstance(row[1], (int, float)):
            raise No('uncertain')
    except sqlite3.Error:
        raise No('uncertain')
    if row[0] not in ('end', 'closed', 'play', 'wait'):
        raise No('uncertain')
    if row[0] in ('play', 'wait') and time.time() - row[1] < 180:
        raise No('busy')
    try:
        with open(clock.with_name('session.guard'), 'rb') as f:      # opened by hand it writes no clock, but a held guard cannot be read
            f.read(1)
    except FileNotFoundError:
        pass
    except OSError:
        raise No('busy')


def open_model(digest):
    if not re.fullmatch('[0-9a-f]{64}', str(digest)):
        raise No('not-set-up')
    models = api('ps', timeout=10).get('models') or []
    if not models:
        raise No('asleep')                                            # loading it is not this visitor's choice
    m = models[0]
    if len(models) != 1 or m.get('digest') != digest or m.get('remote_model') or m.get('remote_host'):
        raise No('occupied')
    window = m.get('context_length')
    if not isinstance(window, int) or window < 1024 or not m.get('name'):
        raise No('uncertain')
    try:
        leaves = datetime.datetime.fromisoformat(re.sub(r'\.\d+', '', m['expires_at']).replace('Z', '+00:00')).timestamp()
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        raise No('uncertain')
    if leaves - time.time() < 5:                                      # about to leave: asking now could load it again
        raise No('asleep')
    return m['name'], window


def ask(q):
    clock = clock_file(q.get('clock'))
    must_sleep(clock)
    name, window = open_model(q.get('digest'))
    messages = [dict(role=m['role'], content=m['content']) for m in q['messages']]
    # Conservative Qwen budget: at most one token per byte, plus template headroom.
    available = window - 256 - sum(len(m['content'].encode('utf-8')) for m in messages)
    if available < 128:
        raise No('too-long')
    must_sleep(clock)                                                 # once more, right before asking
    a = api('chat', dict(model=name, messages=messages, stream=False, think=False, keep_alive=STAY,
                         options=dict(num_ctx=window, num_predict=min(available, 1400, 700 * window // ROOM), temperature=.7)))
    if a.get('done') is not True or a.get('done_reason') != 'stop' or a.get('prompt_eval_count', 0) + a.get('eval_count', 0) >= window - 4:
        raise No('cut-off')
    return dict(content=a['message']['content'])


def leave_with_the_link():
    while sys.stdin.readline():
        pass
    os._exit(3)


try:
    request = json.loads(sys.stdin.readline())
    threading.Thread(target=leave_with_the_link, daemon=True).start()
    reply = ask(request)
except No as e:
    reply = dict(error=str(e))
except Exception:
    reply = dict(error='bad-reply')                                   # no details: they could hold somebody's words or paths
print(json.dumps(reply), flush=True)
os._exit(0)
