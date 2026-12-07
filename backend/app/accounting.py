"""Reconcile complete local API receipts, preserving genuinely unknown outcomes."""
import json
from .costs import response_cost

VERSION = "receipts_v1"


def rejected_without_generation(record):
    if record.get('provider') != 'openai' or record.get('error_type') != 'HTTPStatusError':
        return False
    if record.get('http_status') != 429 and "429" not in record.get('error', ''):
        return False
    try:
        error = json.loads(record.get('error_detail', '')).get('error', {})
    except (ValueError, AttributeError):
        return False
    return isinstance(error, dict) and error.get('code') in {
        'credit_balance_exhausted', 'insufficient_quota', 'rate_limit_exceeded'}


def receipt_summary(path, expected_calls):
    """None means partial/malformed history; never erase inherited or missing usage."""
    if not path.exists():
        rows = []
    else:
        try:
            rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        except (ValueError, OSError):
            return None
    if len(rows) != expected_calls or any(not isinstance(r, dict) for r in rows):
        return None
    total = dict(calls=len(rows), charged_tokens=0, unknown_usage_calls=0,
                 provider_failures=0, provider_refusals=0, cost_usd_known=0.0,
                 unknown_cost_calls=0, per_actor_usage={}, accounting_version=VERSION)
    rejected = 0
    for row in rows:
        known_rejected = rejected_without_generation(row)
        amount = 0 if known_rejected else row.get('charged_tokens')
        if type(amount) is not int or amount < 0:
            return None
        unknown = not known_rejected and row.get('usage_status') == 'unknown_reserved'
        if known_rejected:
            cost = 0.0
            rejected += 1
        elif 'cost_usd' in row:
            cost = row['cost_usd']
        else:
            cost = response_cost(row.get('provider'), row.get('model_requested'), row.get('response'))
        if cost is not None and (not isinstance(cost, (int, float)) or cost < 0):
            return None
        actor = row.get('actor')
        if not isinstance(actor, str):
            return None
        usage = total['per_actor_usage'].setdefault(actor, dict(role=row.get('role'), calls=0,
            charged_tokens=0, repair_calls=0, cost_usd_known=0.0, unknown_cost_calls=0))
        total['charged_tokens'] += amount
        total['unknown_usage_calls'] += int(unknown)
        total['provider_failures'] += int(bool(row.get('error')))
        total['provider_refusals'] += int(row.get('error_type') == 'ProviderRefusal')
        total['cost_usd_known'] += cost or 0.0
        total['unknown_cost_calls'] += int(cost is None)
        usage['charged_tokens'] += amount
        usage['calls'] += 1
        usage['repair_calls'] += int('format_repair' in (row.get('input') or {}))
        usage['cost_usd_known'] += cost or 0.0
        usage['unknown_cost_calls'] += int(cost is None)
    total['cost_usd'] = None if total['unknown_cost_calls'] else total['cost_usd_known']
    for usage in total['per_actor_usage'].values():
        usage['cost_usd'] = None if usage['unknown_cost_calls'] else usage['cost_usd_known']
    total['rejected_unbilled_calls'] = rejected
    return total
