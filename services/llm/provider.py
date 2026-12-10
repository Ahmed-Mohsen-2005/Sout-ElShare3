"""LLM provider abstraction (task M1-10, blueprint 12.3, rule 13). All Claude calls go through `get_provider()`.

    out = await get_provider().parse(role="consumer", user=prompt, output_format=Reaction,
                                     system=SYSTEM, prompt_id="consumer_reaction")

`parse` returns the validated Pydantic object and records latency, tokens and cost in the active
`usage.track()` block. Errors are re-raised after being recorded, so callers keep their own fallback logic.
SES_LLM_PROVIDER selects the backend: "anthropic" (default), "claude_cli" (the signed-in Claude Code CLI on this
machine, no API key; see ClaudeCliProvider) or "fake" (tests, offline demos).
"""
import asyncio
import json
import os
import shutil
import tempfile
import time
import weakref
from typing import Callable, Optional, Type, TypeVar

from pydantic import BaseModel

from .registry import FALLBACK_BETA, SERVER_FALLBACK_MODELS, cost_usd, model_for, prompt_version
from .usage import CallRecord, current_tracker

T = TypeVar("T", bound=BaseModel)


class LLMRefusal(RuntimeError):
    """The model (and any server-side fallback) declined; carries the refusal category when given."""

    def __init__(self, model, category=None, explanation=None):
        super().__init__(f"{model} refused" + (f" ({category})" if category else "") + (f": {explanation}" if explanation else ""))
        self.model, self.category = model, category


class BaseProvider:
    name = "base"
    metered = True  # billed per token at API prices (registry.PRICES)

    async def _call(self, model, system, user, output_format, max_tokens):
        """Return (parsed_output, served_model, usage_dict). Raise on failure."""
        raise NotImplementedError

    async def parse(self, role: str, user: str, output_format: Type[T], system: Optional[str] = None,
                    prompt_id: Optional[str] = None, template: str = "", max_tokens: int = 4096) -> T:
        """`template` is the fixed part of the user prompt; with the system prompt and the output schema it
        defines the prompt version recorded for the call."""
        model = model_for(role)
        pv = None
        if prompt_id:
            schema = json.dumps(output_format.model_json_schema(), sort_keys=True, ensure_ascii=False)
            pv = prompt_version(prompt_id, "\n".join([system or "", template, schema]))
        t0 = time.perf_counter()
        rec = CallRecord(role=role, model=model, requested_model=model, prompt_version=pv, latency_ms=0.0, ok=False)
        try:
            out, served, usage = await self._call(model, system, user, output_format, max_tokens)
            rec.model = served or model
            rec.input_tokens, rec.output_tokens = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            rec.cache_read_tokens, rec.cache_write_tokens = usage.get("cache_read_tokens", 0), usage.get("cache_write_tokens", 0)
            # A subscription-backed provider has no per-token price: cost stays None (unknown), never guessed.
            rec.cost_usd = cost_usd(rec.model, rec.input_tokens, rec.output_tokens, rec.cache_read_tokens,
                                    rec.cache_write_tokens) if self.metered else None
            rec.ok = True
            return out
        except Exception as e:
            rec.error = f"{type(e).__name__}: {str(e)[:300]}"
            rec.refused = isinstance(e, LLMRefusal)
            raise
        finally:
            rec.latency_ms = round((time.perf_counter() - t0) * 1000, 1)
            tracker = current_tracker()
            if tracker is not None:
                tracker.add(rec)


class AnthropicProvider(BaseProvider):
    """Claude through the official SDK. One client and one concurrency limit per event loop."""
    name = "anthropic"

    def __init__(self, client_factory: Optional[Callable] = None):
        self._client_factory = client_factory
        self._per_loop = weakref.WeakKeyDictionary()

    def _state(self):
        loop = asyncio.get_running_loop()
        if loop not in self._per_loop:
            if self._client_factory:
                client = self._client_factory()
            else:
                import anthropic
                client = anthropic.AsyncAnthropic()
            self._per_loop[loop] = (client, asyncio.Semaphore(int(os.environ.get("SES_CONCURRENCY", "8"))))
        return self._per_loop[loop]

    async def _call(self, model, system, user, output_format, max_tokens):
        client, sem = self._state()
        kwargs = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": user}],
                  "output_format": output_format}
        if system:
            kwargs["system"] = system
        async with sem:
            if model in SERVER_FALLBACK_MODELS and os.environ.get("SES_LLM_FALLBACKS", "1") != "0":
                r = await client.beta.messages.parse(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
            else:
                r = await client.messages.parse(**kwargs)
        served = getattr(r, "model", None) or model
        if getattr(r, "stop_reason", None) == "refusal":
            d = getattr(r, "stop_details", None)
            raise LLMRefusal(served, getattr(d, "category", None), getattr(d, "explanation", None))
        u = r.usage
        usage = {"input_tokens": u.input_tokens or 0, "output_tokens": u.output_tokens or 0,
                 "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
                 "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0}
        if r.parsed_output is None:
            raise ValueError(f"{served} returned no parsable output (stop_reason={getattr(r, 'stop_reason', None)})")
        return r.parsed_output, served, usage


class ClaudeCliProvider(BaseProvider):
    """Claude through the Claude Code CLI already signed in on this machine (`claude -p`), for local use without
    an API key. Each call is one headless, tool-less, non-persisted CLI run with structured JSON output.

    Usage counts against that account's plan limits, not API billing, so cost is recorded as unknown. Calls are
    slower than the API (a few seconds of CLI start-up each), so keep concurrency low:
      SES_CLI_CONCURRENCY (default 3), SES_CLI_TIMEOUT seconds per call (default 180),
      SES_CLI_MODEL to override the role's model (for plans that do not offer it), SES_CLAUDE_BIN for the binary.
    Failures raise, so callers keep their own fallback (the explanation layer falls back to rule text).
    """
    name = "claude_cli"
    metered = False

    def __init__(self, runner: Optional[Callable] = None):
        self._runner = runner or self._run
        self._per_loop = weakref.WeakKeyDictionary()
        self._cwd = tempfile.mkdtemp(prefix="ses-claude-cli-")  # empty folder: no project CLAUDE.md is picked up

    def _sem(self):
        loop = asyncio.get_running_loop()
        if loop not in self._per_loop:
            self._per_loop[loop] = asyncio.Semaphore(int(os.environ.get("SES_CLI_CONCURRENCY", "3")))
        return self._per_loop[loop]

    def command(self, model, system, schema):
        exe = os.environ.get("SES_CLAUDE_BIN") or shutil.which("claude") or "claude"
        cmd = [exe, "-p", "--output-format", "json", "--json-schema", schema, "--tools", "",
               "--no-session-persistence", "--strict-mcp-config", "--model", model]
        if system:
            cmd += ["--system-prompt", system]
        return cmd

    async def _run(self, cmd, stdin_text, timeout):
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=self._cwd, stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(proc.communicate(stdin_text.encode("utf-8")), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise TimeoutError(f"claude CLI call took longer than {timeout}s")
        return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

    async def _call(self, model, system, user, output_format, max_tokens):
        model = os.environ.get("SES_CLI_MODEL", model)
        schema = json.dumps(output_format.model_json_schema(), ensure_ascii=False)
        async with self._sem():
            code, out, err = await self._runner(self.command(model, system, schema), user,
                                                float(os.environ.get("SES_CLI_TIMEOUT", "180")))
        try:
            d = json.loads(out)
        except json.JSONDecodeError:
            raise RuntimeError(f"claude CLI exited {code} without JSON output: {(err or out)[:300]}")
        if d.get("is_error") or code:
            raise RuntimeError(f"claude CLI error: {str(d.get('result') or err)[:300]}")
        data = d.get("structured_output")
        if data is None:  # older CLIs return the JSON as text
            data = json.loads(d.get("result") or "null")
        if data is None:
            raise ValueError("claude CLI returned no structured output")
        served = next(iter(d.get("modelUsage") or {}), None) or model
        u = d.get("usage") or {}
        usage = {"input_tokens": u.get("input_tokens", 0) or 0, "output_tokens": u.get("output_tokens", 0) or 0,
                 "cache_read_tokens": u.get("cache_read_input_tokens", 0) or 0,
                 "cache_write_tokens": u.get("cache_creation_input_tokens", 0) or 0}
        return output_format.model_validate(data), served, usage


class FakeProvider(BaseProvider):
    """Deterministic offline provider: `responder(role, user, output_format) -> output instance or dict`."""
    name = "fake"

    def __init__(self, responder: Optional[Callable] = None, tokens=(100, 20)):
        self.responder = responder
        self.tokens = tokens
        self.calls = []

    async def _call(self, model, system, user, output_format, max_tokens):
        self.calls.append({"model": model, "system": system, "user": user, "output_format": output_format})
        if self.responder is None:
            raise RuntimeError("FakeProvider has no responder")
        out = self.responder(model, user, output_format)
        if isinstance(out, Exception):
            raise out
        if isinstance(out, dict):
            out = output_format.model_validate(out)
        return out, model, {"input_tokens": self.tokens[0], "output_tokens": self.tokens[1]}


_provider: Optional[BaseProvider] = None


def get_provider() -> BaseProvider:
    global _provider
    if _provider is None:
        kind = os.environ.get("SES_LLM_PROVIDER", "anthropic").lower()
        _provider = FakeProvider() if kind == "fake" else ClaudeCliProvider() if kind == "claude_cli" else AnthropicProvider()
    return _provider


def set_provider(p: Optional[BaseProvider]):
    """Swap the provider (tests, offline demo). Pass None to go back to the environment default."""
    global _provider
    _provider = p
