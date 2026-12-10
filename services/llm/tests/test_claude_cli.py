"""ClaudeCliProvider (headless `claude -p`) with the CLI process replaced by a fake runner."""
import asyncio
import json

import pytest
from pydantic import BaseModel

from services.llm import ClaudeCliProvider, track
from services.llm import provider as prov


class Out(BaseModel):
    answer: str


def ok(payload, model="claude-haiku-5-5"):
    return json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": payload,
                       "usage": {"input_tokens": 120, "output_tokens": 30}, "modelUsage": {model: {}}})


def test_builds_a_headless_toolless_command_and_parses_structured_output(monkeypatch):
    monkeypatch.delenv("SES_CLI_MODEL", raising=False)
    seen = {}

    async def runner(cmd, stdin, timeout):
        seen.update(cmd=cmd, stdin=stdin)
        return 0, ok({"answer": "أهلا"}), ""

    p = ClaudeCliProvider(runner)
    with track() as usage:
        out = asyncio.run(p.parse(role="consumer", user="prompt text", output_format=Out, system="sys", prompt_id="t"))
    assert out.answer == "أهلا"
    cmd = seen["cmd"]
    assert cmd[1] == "-p" and cmd[cmd.index("--output-format") + 1] == "json"
    assert cmd[cmd.index("--tools") + 1] == "" and "--no-session-persistence" in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1])["required"] == ["answer"]
    assert cmd[cmd.index("--model") + 1] == "claude-haiku-5-5" and cmd[cmd.index("--system-prompt") + 1] == "sys"
    assert seen["stdin"] == "prompt text"  # the prompt goes through stdin, not the command line
    meta = usage.cost_metadata()
    assert meta["llm_calls"] == 1 and meta["input_tokens"] == 120
    assert usage.calls[0].cost_usd is None  # plan usage, not API billing: never priced


def test_cli_errors_raise_so_callers_fall_back(monkeypatch):
    async def runner(cmd, stdin, timeout):
        return 1, json.dumps({"is_error": True, "result": "Failed to authenticate"}), ""

    with pytest.raises(RuntimeError, match="authenticate"):
        asyncio.run(ClaudeCliProvider(runner).parse(role="consumer", user="x", output_format=Out))

    async def garbage(cmd, stdin, timeout):
        return 2, "not json", "boom"

    with pytest.raises(RuntimeError, match="without JSON"):
        asyncio.run(ClaudeCliProvider(garbage).parse(role="consumer", user="x", output_format=Out))


def test_model_override_and_concurrency_limit(monkeypatch):
    monkeypatch.setenv("SES_CLI_MODEL", "sonnet")
    monkeypatch.setenv("SES_CLI_CONCURRENCY", "2")
    live, peak, models = 0, 0, []

    async def runner(cmd, stdin, timeout):
        nonlocal live, peak
        live += 1
        peak = max(peak, live)
        models.append(cmd[cmd.index("--model") + 1])
        await asyncio.sleep(0.01)
        live -= 1
        return 0, ok({"answer": "x"}), ""

    p = ClaudeCliProvider(runner)

    async def go():
        await asyncio.gather(*[p.parse(role="consumer", user=str(i), output_format=Out) for i in range(6)])

    asyncio.run(go())
    assert peak == 2 and set(models) == {"sonnet"}


def test_env_selects_the_cli_provider(monkeypatch):
    monkeypatch.setenv("SES_LLM_PROVIDER", "claude_cli")
    prov.set_provider(None)
    try:
        assert isinstance(prov.get_provider(), ClaudeCliProvider)
    finally:
        prov.set_provider(None)
