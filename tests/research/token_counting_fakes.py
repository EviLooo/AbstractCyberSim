"""Explicit fake for existing mocked pilot tests, never native qualification."""
import json
from backend.app import providers


def mock_counter(monkeypatch):
    async def count(requests):
        # Keep the old overflow fixtures intentionally conservative. Native
        # exactness is independently tested against saved real token counts.
        return [{"counter_version": "MOCK_ONLY_NOT_NATIVE",
                 "required_tokens": sum(len(m["content"].encode()) for m in r["messages"])
                    + len(json.dumps(r["format"]).encode()) + 512 + 1024,
                 "output_headroom": 512, "template_headroom": 1024} for r in requests]
    monkeypatch.setattr(providers, "count_requests", count)
