"""M1-10: provider abstraction, registry and usage logging. No network: a fake provider and a stub SDK client."""
import asyncio
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from services.llm import (AnthropicProvider, FakeProvider, LLMRefusal, cost_usd, model_for, prompt_version,
                          set_provider, track)


class Out(BaseModel):
    answer: str


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ registry
def test_roles_use_the_models_in_claude_md(monkeypatch):
    for env in ("SES_MODEL", "SES_BRIEF_MODEL", "SES_DESIGN_MODEL", "SES_REPORT_MODEL"):
        monkeypatch.delenv(env, raising=False)
    assert model_for("consumer") == "claude-haiku-5-5"
    assert {model_for(r) for r in ("brief", "study_design", "report")} == {"claude-opus-5-5"}
    monkeypatch.setenv("SES_MODEL", "claude-sonnet-5-5")
    assert model_for("consumer") == "claude-sonnet-5-5"
    with pytest.raises(ValueError):
        model_for("oracle")


def test_cost_from_the_price_table():
    assert cost_usd("claude-haiku-5-5", 50_000, 10_000) == pytest.approx(50_000 * 0.10 / 1e6 + 10_000 * 0.50 / 1e6)
    assert cost_usd("claude-opus-5-5", 2_000, 500) == pytest.approx((2_000 * 4 + 500 * 20) / 1e6)
    assert cost_usd("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)  # long-prompt tier: $0.50 / MTok


def test_unknown_price_is_none_not_a_guess():
    assert cost_usd("some-future-model", 10, 10) is None
    assert cost_usd("claude-haiku-5-5", 10, 10, cache_read_tokens=5) is None  # cache-read price not recorded


def test_prompt_version_tracks_the_text():
    a = prompt_version("brief_extract", "Extract a brief")
    assert a == prompt_version("brief_extract", "Extract a brief") and a.startswith("brief_extract@")
    assert a != prompt_version("brief_extract", "Extract a brief.")


# ------------------------------------------------------------------ usage tracking
def test_tracker_records_tokens_cost_and_failures(monkeypatch):
    monkeypatch.delenv("SES_MODEL", raising=False)
    calls = iter([{"answer": "a"}, RuntimeError("boom"), {"answer": "c"}])
    p = FakeProvider(lambda m, u, f: next(calls), tokens=(1_000, 200))

    async def go():
        out = []
        for _ in range(3):
            try:
                out.append(await p.parse(role="consumer", user="hi", output_format=Out, prompt_id="t"))
            except RuntimeError:
                pass
        return out

    with track() as usage:
        outs = run(go())
    assert [o.answer for o in outs] == ["a", "c"]
    meta = usage.cost_metadata()
    assert meta["llm_calls"] == 3 and meta["llm_fallbacks"] == 1
    assert meta["input_tokens"] == 2_000 and meta["output_tokens"] == 400
    assert meta["cost_usd"] == pytest.approx(2 * cost_usd("claude-haiku-5-5", 1_000, 200))
    assert meta["first_error"].startswith("RuntimeError: boom")
    rep = usage.report(personas=50, scenarios=2)
    assert rep["failure_rate"] == pytest.approx(1 / 3, abs=1e-3)
    assert rep["by_role"]["consumer"]["calls"] == 3
    assert rep["cost_usd_per_100_personas"] == pytest.approx(meta["cost_usd"] * 2)
    assert rep["cost_usd_per_scenario"] == pytest.approx(meta["cost_usd"] / 2)
    assert rep["cost_status"] == "derived" and "pricing" in rep["price_source"]
    assert len(rep["prompt_versions"]) == 1


def test_unknown_price_makes_the_total_unknown(monkeypatch):
    monkeypatch.setenv("SES_MODEL", "some-future-model")
    p = FakeProvider(lambda m, u, f: {"answer": "x"})
    with track() as usage:
        run(p.parse(role="consumer", user="hi", output_format=Out))
    assert usage.cost_metadata()["cost_usd"] is None
    assert usage.report()["cost_status"] == "missing"


def test_concurrent_tasks_share_one_tracker_and_runs_stay_separate():
    p = FakeProvider(lambda m, u, f: {"answer": u})

    async def batch(k):
        return await asyncio.gather(*[p.parse(role="consumer", user=str(i), output_format=Out) for i in range(k)])

    with track() as a:
        run(batch(5))
    with track() as b:
        run(batch(2))
    assert len(a.calls) == 5 and len(b.calls) == 2


def test_no_tracker_means_no_recording_and_no_error():
    p = FakeProvider(lambda m, u, f: {"answer": "x"})
    assert run(p.parse(role="consumer", user="hi", output_format=Out)).answer == "x"


# ------------------------------------------------------------------ Anthropic provider against a stub SDK client
class StubMessages:
    def __init__(self, response):
        self.response, self.kwargs = response, None

    async def parse(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def stub_client(response):
    plain, beta = StubMessages(response), StubMessages(response)
    return SimpleNamespace(messages=plain, beta=SimpleNamespace(messages=beta)), plain, beta


def response(model, stop="end_turn", parsed=Out(answer="ok")):
    return SimpleNamespace(model=model, stop_reason=stop, parsed_output=parsed, stop_details=None,
                           usage=SimpleNamespace(input_tokens=300, output_tokens=40,
                                                 cache_read_input_tokens=0, cache_creation_input_tokens=0))


def test_opus_roles_use_server_side_fallback_and_haiku_does_not(monkeypatch):
    for env in ("SES_MODEL", "SES_BRIEF_MODEL", "SES_LLM_FALLBACKS"):
        monkeypatch.delenv(env, raising=False)
    client, plain, beta = stub_client(response("claude-opus-5-5"))
    p = AnthropicProvider(client_factory=lambda: client)
    with track() as usage:
        assert run(p.parse(role="brief", user="x", output_format=Out, system="sys")).answer == "ok"
    assert beta.kwargs["fallbacks"] == "default" and beta.kwargs["betas"] == ["server-side-fallback-2026-07-01"]
    assert beta.kwargs["model"] == "claude-opus-5-5" and beta.kwargs["system"] == "sys"
    assert usage.calls[0].cost_usd == pytest.approx(cost_usd("claude-opus-5-5", 300, 40))

    client, plain, beta = stub_client(response("claude-haiku-5-5"))
    p = AnthropicProvider(client_factory=lambda: client)
    run(p.parse(role="consumer", user="x", output_format=Out))
    assert plain.kwargs["model"] == "claude-haiku-5-5" and beta.kwargs is None
    assert "fallbacks" not in plain.kwargs


def test_cost_uses_the_model_that_actually_answered(monkeypatch):
    monkeypatch.delenv("SES_BRIEF_MODEL", raising=False)
    client, _, _ = stub_client(response("claude-opus-4-8"))  # served by the fallback model
    with track() as usage:
        run(AnthropicProvider(client_factory=lambda: client).parse(role="brief", user="x", output_format=Out))
    rec = usage.calls[0]
    assert rec.requested_model == "claude-opus-5-5" and rec.model == "claude-opus-4-8"
    assert rec.cost_usd == pytest.approx(cost_usd("claude-opus-4-8", 300, 40))


def test_refusal_raises_and_is_counted():
    client, _, _ = stub_client(response("claude-haiku-5-5", stop="refusal", parsed=None))
    with track() as usage:
        with pytest.raises(LLMRefusal):
            run(AnthropicProvider(client_factory=lambda: client).parse(role="consumer", user="x", output_format=Out))
    assert usage.report()["refusals"] == 1 and usage.cost_metadata()["llm_fallbacks"] == 1


# ------------------------------------------------------------------ brief endpoint goes through the provider
def test_brief_endpoint_uses_the_provider_and_reports_usage(monkeypatch):
    from fastapi.testclient import TestClient
    from services.api.app import main

    monkeypatch.setattr(main, "llm_available", lambda: True)
    fake = FakeProvider(lambda m, u, f: {"product": "Pharmacy delivery", "category": "health", "governorate": "asyut",
                                         "area": "mix", "price_a": 20, "price_b": 10, "unit": "per_purchase",
                                         "purchases_per_month": 2, "channel": "delivery", "reference_price": None,
                                         "notes": ""})
    set_provider(fake)
    try:
        j = TestClient(main.app).post("/api/brief", json={"text": "توصيل أدوية في أسيوط بـ 20 جنيه"}).json()
    finally:
        set_provider(None)
    assert j["parsed_by"] == "llm" and j["governorate"] == "asyut"
    assert fake.calls[0]["model"] == model_for("brief")
    assert j["llm_usage"]["llm_calls"] == 1 and j["llm_usage"]["prompt_versions"][0].startswith("brief_extract@")
