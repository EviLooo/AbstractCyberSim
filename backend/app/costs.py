"""Versioned USD estimates from API receipts; never substitute reserved tokens."""
from decimal import Decimal

PRICING_VERSION = "openai-standard-2026-12-07"
PRICING_SOURCE = "https://developers.openai.com/api/docs/pricing"
# USD per million tokens: input, cached input, 30m write, 12h write, output.
RATES = {"gpt-6-luna": ("0.10", "0.01", "0.125", "0.25", "0.50")}


def response_cost(provider, requested_model, response):
    if provider != "openai" or not isinstance(response, dict):
        return None
    model = response.get("model", requested_model)
    if not isinstance(model, str):
        return None
    model_key = next((key for key in RATES if model == key or model.startswith(key + "-20")), None)
    if model_key is None or response.get("service_tier", "default") not in ("default", "standard", "auto"):
        return None
    usage = response.get("usage") or {}
    if not isinstance(usage, dict):
        return None
    inp, out = usage.get("input_tokens"), usage.get("output_tokens")
    if type(inp) is not int or type(out) is not int or min(inp, out) < 0:
        return None
    details = usage.get("input_tokens_details") or {}
    if not isinstance(details, dict):
        return None
    cached = details.get("cached_tokens", 0)
    writes = details.get("cache_write_tokens", 0)
    ttl = details.get("cache_write_tokens_details") or {}
    if not isinstance(ttl, dict):
        return None
    w30, w12 = ttl.get("ttl_30m_tokens", 0), ttl.get("ttl_12h_tokens", 0)
    if any(type(v) is not int or v < 0 for v in (cached, writes, w30, w12)):
        return None
    if w30 + w12 != writes or cached + writes > inp:
        return None
    rates = [Decimal(r) for r in RATES[model_key]]
    if inp > 272000:
        rates = [r * 2 for r in rates[:4]] + [rates[4] * Decimal("1.5")]
    quantities = (inp - cached - writes, cached, w30, w12, out)
    return float(sum(Decimal(n) * r for n, r in zip(quantities, rates)) / 1000000)
