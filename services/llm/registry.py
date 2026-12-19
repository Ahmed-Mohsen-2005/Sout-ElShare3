"""Which model each agent role uses, what each model costs, and prompt-template versions (task M1-10).

Roles follow CLAUDE.md: consumer agents on Claude Haiku 5.5; brief, study design and report on Claude Opus 5.5.
Change a model with an environment variable, never in calling code.
"""
import hashlib
import os

ROLE_MODELS = {  # role -> (env var, default model)
    "consumer": ("SES_MODEL", "claude-haiku-5-5"),
    "brief": ("SES_BRIEF_MODEL", "claude-opus-5-5"),
    "study_design": ("SES_DESIGN_MODEL", "claude-opus-5-5"),
    "report": ("SES_REPORT_MODEL", "claude-opus-5-5"),
    "safety": ("SES_SAFETY_MODEL", "claude-opus-5-5"),  # responsible-use screen of briefs (M1-17)
    "council": ("SES_COUNCIL_MODEL", "claude-opus-5-5"),  # Adversarial Consumer Council wording (M1-14)
}

# Models that accept the server-side refusal fallback (`fallbacks`). Claude Haiku 5.5 has none.
SERVER_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# USD per million tokens, Anthropic first-party API. A fallback can be served by another model, so cost is
# looked up by the model that actually answered. None = price not recorded here: cost is then reported as
# unknown, never guessed.
PRICES_SOURCE = "Anthropic API pricing, https://platform.claude.com/docs/en/about-claude/pricing (as of 2026-11-03)"
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": None, "cache_write": None,
                         "long_prompt_tokens": 100_000, "long_input": 0.50, "long_output": 2.50},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": None},
    "claude-sonnet-5": {"input": 2.00, "output": 10.00, "cache_read": None, "cache_write": None},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": None},
    "claude-opus-5": {"input": 5.00, "output": 25.00, "cache_read": None, "cache_write": None},
    "claude-opus-4-8": {"input": 5.00, "output": 25.00, "cache_read": None, "cache_write": None},
    "claude-fable-5-2": {"input": 8.00, "output": 40.00, "cache_read": 0.20, "cache_write": 10.00},
}


def model_for(role: str) -> str:
    if role not in ROLE_MODELS:
        raise ValueError(f"Unknown LLM role '{role}'; known: {sorted(ROLE_MODELS)}")
    env, default = ROLE_MODELS[role]
    return os.environ.get(env, default)


def cost_usd(model, input_tokens, output_tokens, cache_read_tokens=0, cache_write_tokens=0):
    """Cost of one call, or None when any billed token type has no recorded price."""
    p = PRICES.get(model)
    if p is None:
        return None
    long = "long_prompt_tokens" in p and input_tokens + cache_read_tokens + cache_write_tokens > p["long_prompt_tokens"]
    parts = [(input_tokens, p["long_input"] if long else p["input"]),
             (output_tokens, p["long_output"] if long else p["output"]),
             (cache_read_tokens, p["cache_read"]), (cache_write_tokens, p["cache_write"])]
    if any(n and price is None for n, price in parts):
        return None
    return sum(n * price for n, price in parts if n) / 1_000_000


def prompt_version(name: str, text: str) -> str:
    """Version id of a prompt template: changes whenever its text changes, so every run records the exact prompt."""
    return f"{name}@{hashlib.sha256(text.encode('utf-8')).hexdigest()[:10]}"


def template_version(prompt_id: str, system: str | None, template: str, output_format) -> str:
    """The version a provider records for a call: system prompt, fixed template and output schema together."""
    import json
    schema = json.dumps(output_format.model_json_schema(), sort_keys=True, ensure_ascii=False)
    return prompt_version(prompt_id, "\n".join([system or "", template, schema]))
