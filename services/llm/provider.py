"""LLM provider abstraction (task M1-10, blueprint 12.3, rule 13). All Claude calls go through `get_provider()`.

    out = await get_provider().parse(role="consumer", user=prompt, output_format=Reaction,
                                     system=SYSTEM, prompt_id="consumer_reaction")

`parse` returns the validated Pydantic object and records latency, tokens and cost in the active
`usage.track()` block. Errors are re-raised after being recorded, so callers keep their own fallback logic.
SES_LLM_PROVIDER selects the backend: "anthropic" (default) or "fake" (tests, offline demos).
"""
import asyncio
import json
import os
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
            rec.cost_usd = cost_usd(rec.model, rec.input_tokens, rec.output_tokens, rec.cache_read_tokens, rec.cache_write_tokens)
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
        _provider = FakeProvider() if kind == "fake" else AnthropicProvider()
    return _provider


def set_provider(p: Optional[BaseProvider]):
    """Swap the provider (tests, offline demo). Pass None to go back to the environment default."""
    global _provider
    _provider = p
