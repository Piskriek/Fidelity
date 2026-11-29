"""Phase 3: the Mercury router (mercury/router.py) — envelopes, the strict multi-file parser and the Ba adapters.

Hermetic: every Ollama call goes to a mocked opener (zero network); Earth runs against a throwaway ledger.
"""
from __future__ import annotations

import io
import json
import os
import unittest
import unittest.mock
import urllib.error
import urllib.request
from typing import Any

from earth.expand import Field, FravashiCheck, Ka, Ren, Spectrum, StagedOutput, expand
from mercury.router import (
    MAX_REPLY_BYTES, AdapterReply, AdapterUnavailable, FixtureAdapter, HandoffAdapter, HandoffBinding, HandoffDrift,
    MercuryError, MercuryParseError, MercuryRequest, OllamaAdapter, check_relpath, check_run_id, compose_worker_prompt,
    handoff_ka_from_json, ka_for_handoff, ka_json, make_ba, parse_file_blocks, read_reply_file, route, token_counter,
)
from pluto.archive import create_live
from schemas.primitives import sha256_hex
from schemas.saturn_cartridge import serialize_cartridge
from tests.janus2_support import JanusCase
from tests.janus_support import TempDirCase, make_cartridge

A, B = "src/a.ts", "docs/b.ts"
TWO = (A, B)
GOOD = (f"intro text is ignored\n=== FILE: {A} ===\nexport const A = 1;\n=== END FILE ===\n"
        f"=== FILE: {B} ===\n```ts\nexport const B = 2;\n```\n=== END FILE ===\ntrailing text\n")
WIDE = dict(max_tokens=100_000, context_window_tokens=100_000, max_output_tokens=1_000, max_cost=1.0, timeout_s=5.0)


def block(path: str, body: str = "x") -> str:
    return f"=== FILE: {path} ===\n{body}\n=== END FILE ===\n"


def request(run_id: str = "r1", allowed: tuple[str, ...] = TWO, max_out: int = 1_000) -> MercuryRequest:
    return MercuryRequest(run_id, '{"task":"t"}', allowed, max_out)


# ================================================================================================ path guard
class RelpathGuardTest(unittest.TestCase):
    def test_clean_relative_posix_paths_pass(self) -> None:
        for p in ("a.ts", "src/game/x.ts", "a-b_c.d/e.py", "x..y.ts"):
            self.assertEqual(check_relpath(p), p)

    def test_unsafe_paths_are_refused_with_the_reason(self) -> None:
        cases = {
            "../x.ts": "traversal", "src/../../x.ts": "traversal", "/etc/passwd": "absolute",
            "\\x.ts": "absolute", "C:/x.ts": "drive", "c:x.ts": "drive", "//host/share/x": "UNC",
            "\\\\host\\share": "UNC", "src\\x.ts": "backslash", "a.ts:evil": "':'", "src//x.ts": "empty",
            "./x.ts": "'.'", "src/x.ts.": "dot or space", "src/x ": "dot or space", "NUL.ts": "device",
            "src/con": "device", "a\x00b": "control", "": "non-empty",
        }
        for p, why in cases.items():
            with self.subTest(p=p), self.assertRaises(MercuryError) as cm:
                check_relpath(p)
            self.assertIn(why, str(cm.exception))
        with self.assertRaises(MercuryError):
            check_relpath(None)

    def test_run_id_reuses_the_phase2b_guard(self) -> None:
        self.assertEqual(check_run_id("gm27-run.1"), "gm27-run.1")
        for bad in ("..", ".", "a/b", "a b", "", "x" * 129, None, 7):
            with self.subTest(bad=bad), self.assertRaises(MercuryError):
                check_run_id(bad)


# ==================================================================================================== parser
class MultiFileParserTest(unittest.TestCase):
    def test_valid_multi_file_reply(self) -> None:
        files = parse_file_blocks(GOOD, TWO)
        self.assertEqual(files, {A: b"export const A = 1;\n", B: b"export const B = 2;\n"})

    def test_single_file_and_crlf_normalisation(self) -> None:
        files = parse_file_blocks(f"=== FILE: {A} ===\r\nline1\r\nline2\r\n=== END FILE ===\r\n", (A,))
        self.assertEqual(files, {A: b"line1\nline2\n"})

    def test_protocol_breaches_fail_closed(self) -> None:
        cases = {
            "traversal": (block("../evil.ts") + block(A) + block(B), "traversal"),
            "absolute": (block("/etc/evil.ts"), "absolute"),
            "drive": (block("C:/evil.ts"), "drive"),
            "unc": (block("//host/share/evil.ts"), "UNC"),
            "backslash": (block("src\\a.ts"), "backslash"),
            "ads": (block("src/a.ts:stream"), "':'"),
            "duplicate": (block(A) + block(A) + block(B), "duplicate"),
            "unallowed": (block(A) + block(B) + block("src/extra.ts"), "not one of the pre-registered"),
            "case_alias": (block("SRC/A.ts") + block(B), "not one of the pre-registered"),
            "missing": (block(A), "missing required output"),
            "nested": (f"=== FILE: {A} ===\nx\n=== FILE: {B} ===\ny\n=== END FILE ===\n", "inside the open block"),
            "unclosed": (block(A) + f"=== FILE: {B} ===\npartial\n", "never closed"),
            "stray_end": ("=== END FILE ===\n" + block(A) + block(B), "without an open block"),
            "malformed_header": ("=== FILE:src/a.ts ===\nx\n=== END FILE ===\n", "malformed FILE header"),
            "empty_block": (f"=== FILE: {A} ===\n\n=== END FILE ===\n" + block(B), "is empty"),
            "no_blocks": ("I could not do it.", "no '=== FILE"),
        }
        for name, (text, why) in cases.items():
            with self.subTest(name), self.assertRaises(MercuryParseError) as cm:
                parse_file_blocks(text, TWO)
            self.assertIn(why, str(cm.exception))

    def test_oversize_reply_and_non_text_are_refused(self) -> None:
        with self.assertRaises(MercuryParseError):
            parse_file_blocks("x" * (MAX_REPLY_BYTES + 1), TWO)
        with self.assertRaises(MercuryParseError):
            parse_file_blocks(b"bytes", TWO)  # type: ignore[arg-type]

    def test_allowed_paths_are_validated(self) -> None:
        for allowed in ((), ("../x.ts",), ("a.ts", "A.ts"), "a.ts", ("/abs.ts",)):
            with self.subTest(allowed=allowed), self.assertRaises(MercuryError):
                parse_file_blocks(block("a.ts"), allowed)  # type: ignore[arg-type]

    def test_bare_string_allowed_is_refused_not_split(self) -> None:
        # "a" and "ab" are made of valid one-letter relpaths, so only the str guard itself can refuse them; a
        # caller-side tuple() would split them into ('a',) / ('a', 'b') and the reply below would parse.
        calls = {
            "parse_file_blocks": lambda a: parse_file_blocks(block("a"), a),
            "compose_worker_prompt": lambda a: compose_worker_prompt("{}", a),
            "token_counter": lambda a: token_counter(a),
            "make_ba": lambda a: make_ba(FixtureAdapter(block("a")), a, {}),
            "MercuryRequest": lambda a: MercuryRequest("r1", '{"task":"t"}', a, 10),
        }
        for name, call in calls.items():
            for bare in ("a", "ab"):
                with self.subTest(name, bare=bare), self.assertRaises(MercuryError) as cm:
                    call(bare)
                self.assertIn("not a single string", str(cm.exception))
        self.assertEqual(parse_file_blocks(block("a"), ["a"]), {"a": b"x\n"})      # a real list still works


# ================================================================================================= envelopes
class EnvelopeTest(unittest.TestCase):
    def test_request_validation(self) -> None:
        self.assertEqual(request().allowed_paths, TWO)
        for kwargs in ({"run_id": "../x"}, {"max_out": True}, {"max_out": 0}, {"allowed": ("a.ts", "a.ts")}):
            with self.subTest(kwargs=kwargs), self.assertRaises(MercuryError):
                request(**kwargs)  # type: ignore[arg-type]
        with self.assertRaises(MercuryError):
            MercuryRequest("r1", "   ", TWO, 10)

    def test_worker_prompt_lists_every_output_and_embeds_the_task(self) -> None:
        prompt = request().worker_prompt()
        self.assertIn(f"  - {A}\n  - {B}\n", prompt)
        self.assertTrue(prompt.endswith('TASK (canonical JSON):\n{"task":"t"}\n'))
        self.assertEqual(request().prompt_sha256, sha256_hex(prompt.encode("utf-8")))
        self.assertEqual(token_counter(TWO)('{"task":"t"}'), -(-len(prompt.encode("utf-8")) // 3))

    def test_route_parses_strictly_and_labels_non_live_fixture(self) -> None:
        adapter = FixtureAdapter(GOOD)
        response = route(adapter, request())
        self.assertEqual(set(response.files), set(TWO))
        self.assertFalse(response.live)
        self.assertIn("NON-LIVE", response.adapter)
        self.assertFalse(response.tokens_measured)
        with self.assertRaises(MercuryParseError):
            route(FixtureAdapter(block(A)), request())

    def test_route_refuses_a_non_reply(self) -> None:
        class Bad:
            label, live = "bad", False

            def respond(self, req: MercuryRequest) -> Any:
                return "text"
        with self.assertRaises(MercuryError):
            route(Bad(), request())


# ======================================================================================= Earth integration
def output_set(staged: StagedOutput) -> tuple[bool, str]:
    return set(staged.files) == set(TWO), str(sorted(staged.files))


class MercuryEarthTest(JanusCase):
    """make_ba plugs Mercury into earth.expand: PASS writes both files into Mars; a breach is an HONEST_NULL."""

    def setUp(self) -> None:
        super().setUp()
        create_live(self.cart, serialize_cartridge(make_cartridge()), self.ledger, 0, {"stage": "test"})
        self.put("ctx/notes.md", "# context\n")
        self.spectrum = Spectrum(self.dir, ("ctx/notes.md",), "write two files")
        self.field = Field(checks=(FravashiCheck("output_set", output_set),), kill_criteria=("wrong set",))
        self.ka = Ka(**WIDE)

    def run_with(self, adapter: Any, run_id: str = "m1", promote: str | None = None) -> Any:
        record: dict[str, Any] = {}
        result = expand(Ren(run_id, "golf-manager-core"), self.cart, self.ka, make_ba(adapter, TWO, record),
                        self.spectrum, "typescript_code", self.field, ledger_path=self.ledger, promote_dir=promote,
                        token_counter=token_counter(TWO))
        return result, record

    def test_multi_file_pass_promotes_both_outputs(self) -> None:
        promote = self.path("out")
        os.mkdir(promote)
        result, record = self.run_with(FixtureAdapter(GOOD), promote=promote)
        self.assertEqual(result.status, "PASS", result.failures)
        self.assertEqual(set(result.artifacts), set(TWO))
        self.assertEqual(len(result.promoted_paths), 2)
        self.assertEqual(self.read(os.path.join(promote, "docs", "b.ts")), b"export const B = 2;\n")
        self.assertEqual(record["reply"]["sha256"], sha256_hex(GOOD.encode("utf-8")))
        self.assertEqual(self.events()[-1], "expand_passed")

    def test_protocol_breach_is_logged_honest_null_and_nothing_is_written(self) -> None:
        evil = block("../escape.ts") + block(A) + block(B)
        result, _ = self.run_with(FixtureAdapter(evil))
        self.assertEqual(result.status, "HONEST_NULL")
        self.assertEqual(result.stage, "worker")
        self.assertIn("traversal", result.failures[0])
        self.assertFalse(os.path.exists(self.path("escape.ts")))
        self.assertEqual(self.events()[-1], "honest_null")

    def test_handoff_adapter_rechecks_the_prompt_earth_renders(self) -> None:
        result, _ = self.run_with(HandoffAdapter(GOOD, "0" * 64))
        self.assertEqual(result.status, "HONEST_NULL")
        self.assertIn("prompt drift", result.failures[0])


# ================================================================================================== handoff
def binding(**overrides: Any) -> HandoffBinding:
    fields: dict[str, Any] = dict(cartridge_id="c1", cartridge_sha256="1" * 64, core_checksum="2" * 64,
                                  pointer_hashes=(("c1", "c0", "3" * 64),), field_fingerprint="4" * 64,
                                  texture="typescript_code", spectrum_sha256={"indra/c1.indra.json": "5" * 64})
    fields.update(overrides)
    return HandoffBinding(**fields)


class HandoffTest(TempDirCase):
    def export(self, req: MercuryRequest | None = None, ka: Ka | None = None) -> dict[str, Any]:
        return HandoffAdapter.export_bundle(self.path("bundles"), req or request(), ka=ka or ka_for_handoff(),
                                            binding=binding(), context={"planet_id": "p"}, kill_criteria=["k1"],
                                            consume_hint="python -m sol expand ...")

    def test_export_then_load_then_preflight_passes(self) -> None:
        req = request(max_out=65_536)
        out = self.export(req)
        manifest = HandoffAdapter.load_manifest(out["bundle_json"])
        self.assertEqual(manifest.run_id, "r1")
        self.assertEqual(manifest.prompt_sha256, req.prompt_sha256)
        self.assertEqual(manifest.binding.as_json(), binding().as_json())
        HandoffAdapter.preflight(manifest, run_id="r1", ka=ka_for_handoff(), request=req, binding=binding())
        with open(out["bundle_md"], encoding="utf-8") as fh:
            md = fh.read()
        self.assertIn(req.worker_prompt().rstrip("\n"), md)
        self.assertIn("SAST (UTC+2)", md)

    def test_preflight_refuses_every_kind_of_drift_before_earth_runs(self) -> None:
        req = request(max_out=65_536)
        manifest = HandoffAdapter.load_manifest(self.export(req)["bundle_json"])
        ka = ka_for_handoff()
        cases = {
            "run_id": dict(run_id="r2"),
            "ka": dict(ka=ka_for_handoff(500_000)),
            "allowed": dict(request=request(allowed=(A,), max_out=65_536)),
            "prompt": dict(request=MercuryRequest("r1", '{"task":"changed"}', TWO, 65_536)),
            "cartridge": dict(binding=binding(cartridge_sha256="9" * 64)),
            "pointer": dict(binding=binding(pointer_hashes=(("c1", "c0", "8" * 64),))),
            "core": dict(binding=binding(core_checksum="7" * 64)),
        }
        for name, change in cases.items():
            kwargs: dict[str, Any] = dict(run_id="r1", ka=ka, request=req, binding=binding())
            kwargs.update(change)
            with self.subTest(name), self.assertRaises(HandoffDrift):
                HandoffAdapter.preflight(manifest, **kwargs)

    def test_manifest_tampering_is_refused(self) -> None:
        path = self.export(request(max_out=65_536))["bundle_json"]
        with open(path, encoding="utf-8") as fh:
            original = json.load(fh)
        tampers = {
            "unknown_key": lambda o: o.update(extra=1),
            "missing_key": lambda o: o.pop("core_checksum"),
            "run_id": lambda o: o.update(run_id="../evil"),
            "ka_bool": lambda o: o["ka"].update(max_cost=True),
            "ka_extra": lambda o: o["ka"].update(cheap=1),
            "prompt_sha": lambda o: o.update(prompt_sha256="XYZ"),
            "allowed": lambda o: o.update(allowed_paths=["../x.ts"]),
            "schema": lambda o: o.update(schema="other"),
        }
        for name, tamper in tampers.items():
            obj = json.loads(json.dumps(original))
            tamper(obj)
            p = self.path(f"tampered-{name}.json")
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(obj, fh)
            with self.subTest(name), self.assertRaises(MercuryError):
                HandoffAdapter.load_manifest(p)

    def test_informational_manifest_keys_are_type_checked(self) -> None:
        path = self.export(request(max_out=65_536))["bundle_json"]
        with open(path, encoding="utf-8") as fh:
            original = json.load(fh)
        HandoffAdapter.load_manifest(path)                         # the untouched manifest loads
        tampers: dict[str, tuple[str, Any]] = {
            "prompt_bytes_bool": ("prompt_bytes", True), "prompt_bytes_str": ("prompt_bytes", "4564"),
            "prompt_bytes_zero": ("prompt_bytes", 0), "prompt_bytes_float": ("prompt_bytes", 4564.0),
            "tokens_negative": ("prompt_tokens_estimate", -1), "tokens_null": ("prompt_tokens_estimate", None),
            "ratio_str": ("free_headroom_ratio", "0.9"), "ratio_bool": ("free_headroom_ratio", True),
            "ratio_above_one": ("free_headroom_ratio", 1.5), "ratio_negative": ("free_headroom_ratio", -0.1),
            "context_list": ("context", ["planet_id"]), "context_int_value": ("context", {"planet_id": 1}),
            "context_nested": ("context", {"planet_id": {"x": "y"}}),
            "context_mixed_list": ("context", {"s": ["a", 2]}),
            "context_empty_key": ("context", {"": "x"}),
            "exported_str": ("exported", "2026-11-29T00:00:00Z"), "exported_missing": ("exported", {"utc": "x"}),
            "exported_extra": ("exported", {"utc": "x", "sast": "y", "tz": "z"}),
            "exported_int": ("exported", {"utc": 1, "sast": "y"}),
            "exported_empty": ("exported", {"utc": "", "sast": "y"}),
        }
        for name, (key, value) in tampers.items():
            obj = json.loads(json.dumps(original))
            obj[key] = value
            p = self.path(f"info-{name}.json")
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(obj, fh)
            with self.subTest(name), self.assertRaises(MercuryError) as cm:
                HandoffAdapter.load_manifest(p)
            self.assertIn(key, str(cm.exception))
        for bad in ({"k": 1}, {"k": [None]}, ["k"]):               # export writes only what consume accepts
            with self.subTest(context=bad), self.assertRaises(MercuryError):
                HandoffAdapter.export_bundle(self.path("bad-ctx"), request("r7", max_out=65_536), ka=ka_for_handoff(),
                                             binding=binding(), context=bad,  # type: ignore[arg-type]
                                             kill_criteria=["k1"], consume_hint="x")
        self.assertFalse(os.path.exists(self.path("bad-ctx", "r7.handoff.json")))

    def test_export_is_single_use_and_ma_guarded(self) -> None:
        self.export(request(max_out=65_536))
        with self.assertRaises(MercuryError):
            self.export(request(max_out=65_536))
        tiny = ka_for_handoff(context_window_tokens=1_000, max_output_tokens=600)
        with self.assertRaises(MercuryError) as cm:
            self.export(request("r9", max_out=600), ka=tiny)
        self.assertIn("Ma pre-flight", str(cm.exception))
        with self.assertRaises(MercuryError):                      # request/Ka max_output mismatch
            self.export(request("r8", max_out=10))

    def test_handoff_ka_is_type_exact(self) -> None:
        good = ka_json(ka_for_handoff())
        self.assertEqual(handoff_ka_from_json(good), ka_for_handoff())
        for bad in ({**good, "max_cost": 2.0}, {**good, "timeout_s": 60}, {**good, "max_tokens": True}, [1]):
            with self.subTest(bad=bad), self.assertRaises(MercuryError):
                handoff_ka_from_json(bad)

    def test_handoff_respond_checks_sha_and_reports_estimate(self) -> None:
        req = request()
        reply = HandoffAdapter(GOOD, req.prompt_sha256).respond(req)
        self.assertFalse(reply.tokens_measured)
        self.assertEqual(HandoffAdapter(GOOD, req.prompt_sha256, output_tokens=12).respond(req).output_tokens, 12)
        with self.assertRaises(HandoffDrift):
            HandoffAdapter(GOOD, "f" * 64).respond(req)
        with self.assertRaises(MercuryError):
            HandoffAdapter(GOOD, "f" * 64, output_tokens=True)  # type: ignore[arg-type]

    def test_read_reply_file_strips_bom_and_refuses_non_utf8(self) -> None:
        ok = self.write("ok.txt", b"\xef\xbb\xbf" + GOOD.encode("utf-8"))
        self.assertEqual(read_reply_file(ok), GOOD)
        bad = self.write("bad.txt", b"\xff\xfe")
        with self.assertRaises(MercuryError):
            read_reply_file(bad)


# =================================================================================================== ollama
class FakeResponse(io.BytesIO):
    def __init__(self, data: bytes = b"") -> None:
        super().__init__(data)
        self.read_sizes: list[int | None] = []

    def read(self, size: int | None = -1) -> bytes:  # type: ignore[override]
        self.read_sizes.append(size)
        return super().read(size)

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class FakeOpener:
    def __init__(self, body: Any = None, error: BaseException | None = None) -> None:
        self.body, self.error = body, error
        self.calls: list[tuple[urllib.request.Request, float]] = []
        self.responses: list[FakeResponse] = []

    def __call__(self, req: urllib.request.Request, timeout: float) -> FakeResponse:
        self.calls.append((req, timeout))
        if self.error is not None:
            raise self.error
        data = self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode("utf-8")
        self.responses.append(FakeResponse(data))
        return self.responses[-1]


def ollama_body(text: str = GOOD, prompt_count: int = 900, eval_count: int = 40, **extra: Any) -> dict[str, Any]:
    return {"model": "qwen2.5-coder:7b", "response": text, "done": True, "done_reason": "stop",
            "prompt_eval_count": prompt_count, "eval_count": eval_count, **extra}


class OllamaAdapterTest(unittest.TestCase):
    def adapter(self, opener: FakeOpener, **kw: Any) -> OllamaAdapter:
        return OllamaAdapter("qwen2.5-coder:7b", num_ctx=kw.pop("num_ctx", 16384), timeout_s=30.0, opener=opener, **kw)

    def test_real_token_counts_and_stateless_payload(self) -> None:
        opener = FakeOpener(ollama_body())
        reply = self.adapter(opener).respond(request())
        self.assertEqual((reply.output_tokens, reply.tokens_measured), (40, True))
        self.assertEqual(reply.meta["prompt_eval_count"], 900)
        req, timeout = opener.calls[0]
        self.assertEqual(timeout, 30.0)
        self.assertTrue(req.full_url.endswith("/api/generate"))
        payload = json.loads(req.data)  # type: ignore[arg-type]
        self.assertNotIn("context", payload)
        self.assertIs(payload["stream"], False)
        self.assertEqual(payload["options"]["num_predict"], 1_000)
        self.assertEqual(payload["prompt"], request().worker_prompt())

    def test_truncation_and_count_refusals(self) -> None:
        cases = {
            "length": ollama_body(done_reason="length"),
            "ctx_overflow": ollama_body(prompt_count=16_000, eval_count=900),
            "no_counts": {"response": GOOD, "done": True},
            "bool_count": ollama_body(eval_count=True),
            "not_done": ollama_body(done=False),
            "over_max_output": ollama_body(eval_count=1_001),
            "server_error": {"error": "model not found"},
        }
        for name, body in cases.items():
            with self.subTest(name), self.assertRaises(MercuryError):
                self.adapter(FakeOpener(body)).respond(request())

    def test_read_cap_and_unreachable(self) -> None:
        with self.assertRaises(MercuryError) as cm:
            self.adapter(FakeOpener(b"x" * 101), max_response_bytes=100).respond(request())
        self.assertIn("read cap", str(cm.exception))
        with self.assertRaises(AdapterUnavailable):
            self.adapter(FakeOpener(error=urllib.error.URLError("refused"))).respond(request())
        with self.assertRaises(AdapterUnavailable):
            self.adapter(FakeOpener(error=TimeoutError("slow"))).respond(request())

    def test_valid_json_body_over_max_response_bytes_is_refused(self) -> None:
        # A well-formed, otherwise-acceptable reply: only the byte cap can refuse it (not a JSON parse error).
        body = json.dumps(ollama_body()).encode("utf-8")
        over = FakeOpener(body)
        with self.assertRaises(MercuryError) as cm:
            self.adapter(over, max_response_bytes=len(body) - 1).respond(request())
        self.assertIn(f"larger than the {len(body) - 1}-byte read cap", str(cm.exception))
        self.assertEqual(over.responses[0].read_sizes, [len(body)])         # cap + 1: never an unbounded read()
        at_cap = FakeOpener(body)
        reply = self.adapter(at_cap, max_response_bytes=len(body)).respond(request())      # exactly at the cap
        self.assertEqual(reply.output_tokens, 40)
        self.assertEqual(at_cap.responses[0].read_sizes, [len(body) + 1])

    def test_default_opener_disables_proxies(self) -> None:
        # ProxyHandler({}) replaces urllib's env-reading default and registers no proxy_open at all, so even with
        # HTTP(S)_PROXY set the opener has no proxying handler (a stock opener would pick the env proxy up).
        env = {"HTTP_PROXY": "http://proxy.invalid:9", "HTTPS_PROXY": "http://proxy.invalid:9",
               "http_proxy": "http://proxy.invalid:9"}
        with unittest.mock.patch.dict(os.environ, env):
            ours = OllamaAdapter("m")._open().__self__.handlers  # type: ignore[attr-defined]
            stock = urllib.request.build_opener().handlers
        self.assertFalse([h for h in ours if isinstance(h, urllib.request.ProxyHandler)])
        self.assertTrue([h for h in stock if isinstance(h, urllib.request.ProxyHandler) and h.proxies])

    def test_constructor_guards(self) -> None:
        for kw in ({"host": "ftp://x"}, {"host": "http://x/path"}, {"num_ctx": True}, {"timeout_s": 0},
                   {"timeout_s": float("nan")}, {"max_response_bytes": 0}):
            with self.subTest(kw=kw), self.assertRaises(MercuryError):
                OllamaAdapter("m", **kw)
        with self.assertRaises(MercuryError):
            OllamaAdapter("  ")

    def test_adapter_reply_round_trips_through_route(self) -> None:
        response = route(self.adapter(FakeOpener(ollama_body())), request())
        self.assertTrue(response.live)
        self.assertEqual(set(response.files), set(TWO))
        self.assertIsInstance(AdapterReply("t", 1, True), AdapterReply)
        self.assertIn(f"=== FILE: {A} ===", compose_worker_prompt("{}", TWO))


if __name__ == "__main__":
    unittest.main()
