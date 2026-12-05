"""Local cognition providers. Scripted mode is explicitly not an LLM."""
import hashlib
import asyncio
import json
import os
import time
import httpx
from pydantic import ValidationError
from packages.contracts.models import ActionProposal
from backend.app.settings import ROOT


_OPENAI_UNSUPPORTED_SCHEMA_KEYS = {
    "default",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
}


_OPENAI_FIELD_DESCRIPTIONS = {
    "session": "Non-negative integer owned session ID (>= 0).",
    "target": "Observed target host/IP/subnet; must be non-empty unless action is Sleep.",
    "rationale": "Concise rationale summary (max 1000 characters).",
    "method": "AttemptAccess-only method; must be null unless action is AttemptAccess.",
    "probe": "Probe-only kind; must be null unless action is Probe.",
    "port": "Probe-only port (22 or 80); must be null unless action is Probe (including AttemptAccess).",
    "token_ref": "AttemptAccess credential_login-only token reference; must be null otherwise.",
    "basis_evidence_ids": "At most 16 evidence_id strings (e.g. 'Red_0:2:2') or []; do NOT put note/token IDs ('note-...', 'tok-...') here.",
}


def _openai_strict_schema(schema):
    """Convert Pydantic/dict JSON schemas into OpenAI strict json_schema format."""
    if isinstance(schema, list):
        return [_openai_strict_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    node = {}
    for key, value in schema.items():
        if key in _OPENAI_UNSUPPORTED_SCHEMA_KEYS:
            continue
        if key in ("properties", "$defs", "definitions") and isinstance(value, dict):
            node[key] = {k: _openai_strict_schema(v) for k, v in value.items()}
        else:
            node[key] = _openai_strict_schema(value)
    if node.get("type") == "object" or "properties" in node:
        props = node.get("properties")
        if isinstance(props, dict):
            for prop_name, desc in _OPENAI_FIELD_DESCRIPTIONS.items():
                if prop_name in props and isinstance(props[prop_name], dict) and "$ref" not in props[prop_name]:
                    props[prop_name].setdefault("description", desc)
            node["required"] = list(props.keys())
        node["additionalProperties"] = False
    return node


def sanitize_proposal(raw, eligible_evidence_ids=None):
    """Deterministically fix cross-field violations before Pydantic validation.

    OpenAI strict JSON schema enforces types/enums but cannot enforce
    cross-field business logic (e.g. port must be null unless action==Probe).
    This function cleans those fields so we never waste a retry call.

    *eligible_evidence_ids*: optional set/list of valid evidence_id strings.
    If supplied, ``basis_evidence_ids`` is filtered to that set.
    """
    if not isinstance(raw, dict):
        return raw
    action = raw.get("action")

    # Probe-only fields
    if action != "Probe":
        raw["probe"] = None
        raw["port"] = None

    # AttemptAccess-only field
    if action != "AttemptAccess":
        raw["method"] = None

    # credential_login-only field
    if raw.get("method") != "credential_login":
        raw["token_ref"] = None

    # Filter basis_evidence_ids to known evidence (drop note-*/tok-*/garbage)
    if eligible_evidence_ids is not None and raw.get("basis_evidence_ids"):
        allowed = set(eligible_evidence_ids)
        raw["basis_evidence_ids"] = [eid for eid in raw["basis_evidence_ids"] if eid in allowed]

    return raw


def _extract_usage_tokens(provider, data):
    if provider == "openai":
        usage = data.get("usage") or {}
        if "input_tokens" in usage and "output_tokens" in usage:
            return int(usage["input_tokens"]) + int(usage["output_tokens"])
        if "total_tokens" in usage:
            return int(usage["total_tokens"])
        return None
    if "prompt_eval_count" in data and "eval_count" in data:
        return int(data["prompt_eval_count"]) + int(data["eval_count"])
    return None


class BudgetExceeded(RuntimeError):
    pass


class ProviderRefusal(RuntimeError):
    """Explicit structured refusal; never infer refusal from arbitrary prose."""
    pass


class InvalidDecision(ValueError):
    pass


class ContextExceeded(RuntimeError):
    pass


class Cognition:
    def __init__(self, config, transcript_path):
        self.config = config
        self.path = transcript_path
        self.used = 0
        self.calls = 0
        self.failures = 0
        self.unknown_usage = 0
        self.refusals = 0
        self.prompt_hashes = {}
        self.actor_usage = {}
        for role in ["worker", "coordinator"]:
            text = (ROOT / "prompts" / f"{role}.txt").read_text(encoding="utf-8")
            self.prompt_hashes[role] = hashlib.sha256(text.encode()).hexdigest()

    async def complete(self, role, actor, view, schema, fallback):
        if self.config.provider == "scripted":
            return fallback
        api_key = ""
        if self.config.provider == "openai":
            api_key = os.environ.get("OPENAI_API_KEY", "").strip()
            if not api_key:
                raise RuntimeError("OPENAI_API_KEY environment variable is required for the openai provider")
        request_schema = _openai_strict_schema(schema) if self.config.provider == "openai" else schema
        system = (ROOT / "prompts" / f"{role}.txt").read_text(encoding="utf-8")
        content = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
        # Do not truncate into invalid JSON or silently erase observations.
        # Context overflow is explicit and the episode records the error.
        if len(content.encode()) > self.config.max_context_bytes:
            raise ContextExceeded("Private context exceeds configured byte limit; increase the limit or implement an evidence-preserving summarizer")
        # One token per UTF-8 byte is a deliberately conservative reservation
        # for common byte/subword local models. Calls are serial so reservations
        # cannot race. Actual counts always settle the ledger.
        reserve = len((system + content).encode()) + len(json.dumps(request_schema).encode()) + self.config.max_output_tokens + 1024
        if self.used + reserve > self.config.max_team_tokens:
            raise BudgetExceeded("Insufficient remaining team budget to reserve this call")
        start = time.monotonic()
        record = {"role": role, "actor": actor, "provider": self.config.provider, "model_requested": self.config.model, "prompt_hash": self.prompt_hashes[role], "input": view, "schema": request_schema, "reserved_tokens": reserve}
        self.calls += 1
        try:
            async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                if self.config.provider == "openai":
                    url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/responses"
                    payload = {
                        "model": self.config.model,
                        "instructions": system,
                        "input": content,
                        "store": False,
                        "max_output_tokens": self.config.max_output_tokens,
                        "text": {
                            "format": {
                                "type": "json_schema",
                                "name": f"{role}_decision",
                                "strict": True,
                                "schema": request_schema,
                            }
                        },
                    }
                    if not self.config.model.startswith(("o1", "o3", "o4", "gpt-5")):
                        payload["temperature"] = self.config.temperature
                    response = await client.post(url, headers={"Authorization": f"Bearer {api_key}"}, json=payload)
                else:
                    response = await client.post(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/chat", json={"model": self.config.model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}], "format": request_schema, "stream": False, "options": {"temperature": self.config.temperature, "num_predict": self.config.max_output_tokens}})
                response.raise_for_status()
                data = response.json()
            # Log actual response/usage before attempting to parse the decision.
            record["response"] = data
            if isinstance(data, dict) and data.get("model"):
                record["model_returned"] = data["model"]
            amount = _extract_usage_tokens(self.config.provider, data)
            if amount is not None:
                self.used += amount
                record["charged_tokens"] = amount
            else:
                self.unknown_usage += 1
                self.used += reserve
                record.update(charged_tokens=reserve, usage_status="unknown_reserved")
            if self.config.provider == "openai":
                parts = [part for item in data.get("output", []) if item.get("type") == "message" for part in item.get("content", [])]
                refusal_part = next((part for part in parts if part.get("type") == "refusal"), None)
                if refusal_part:
                    self.refusals += 1
                    raise ProviderRefusal(refusal_part.get("refusal") or "Provider returned an explicit structured refusal")
                if data.get("status") != "completed":
                    reason = (data.get("incomplete_details") or {}).get("reason") or data.get("status") or "unknown"
                    raise RuntimeError(f"OpenAI response incomplete: {reason}")
                answer = "".join(part.get("text", "") for part in parts if part.get("type") == "output_text")
                return json.loads(answer)
            if data.get('message',{}).get('refusal'):
                self.refusals += 1
                raise ProviderRefusal('Provider returned an explicit structured refusal')
            return json.loads(data["message"]["content"])
        except asyncio.CancelledError:
            self.failures += 1
            self.unknown_usage += 1
            self.used += reserve
            record.update(error='cancelled_unknown_outcome', charged_tokens=reserve, usage_status='unknown_reserved')
            raise
        except Exception as exc:
            self.failures += 1
            record["error"] = str(exc)
            record["error_type"] = type(exc).__name__
            if getattr(exc, "response", None) is not None and getattr(exc.response, "text", None):
                record["error_detail"] = exc.response.text[:1000]
            if "charged_tokens" not in record:
                self.unknown_usage += 1
                self.used += reserve
                record.update(charged_tokens=reserve, usage_status="unknown_reserved")
            raise
        finally:
            usage = self.actor_usage.setdefault(actor, {'role': role, 'calls': 0, 'charged_tokens': 0, 'repair_calls': 0})
            usage['calls'] += 1
            usage['charged_tokens'] += record.get('charged_tokens', 0)
            usage['repair_calls'] += int('format_repair' in view)
            record["latency_seconds"] = time.monotonic() - start
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

    async def worker(self, actor, view, preferred):
        supplied = dict(view, suggested_action=preferred)
        # Collect eligible evidence_ids for post-processing sanitization.
        evidence_ids = None
        if "research_evidence" in view:
            evidence_ids = {r["evidence_id"] for r in view.get("research_evidence", [])}
            evidence_ids.update(view.get("evidence_ids", []))
        try:
            result = await self.complete("worker", actor, supplied, ActionProposal.model_json_schema(), preferred)
        except json.JSONDecodeError as exc:
            raise InvalidDecision(f"Provider returned unparseable JSON: {exc}") from exc
        result = sanitize_proposal(result, evidence_ids)
        try:
            return ActionProposal.model_validate(result).model_dump()
        except ValidationError as exc:
            raise InvalidDecision(f"Invalid worker decision after sanitization: {exc}") from exc

    async def coordinator(self, view, default):
        # The language model can choose task assignments; identity and sessions
        # remain bound by the runner and native gateway.
        schema = {"type": "object", "properties": {a: {"anyOf": [ActionProposal.model_json_schema(), {"type": "null"}]} for a in view["workers"]}, "additionalProperties": False}
        assignments = {a: v["proposal"] for a, v in default.items()}
        # Collect eligible evidence_ids from delivered reports for sanitization.
        reports = view["delivered_reports"]
        evidence_ids = set()
        for r in reports:
            evidence_ids.update(r.get("evidence_ids", []))
            for ev in r.get("research_evidence", []):
                evidence_ids.add(ev["evidence_id"]) if isinstance(ev, dict) else evidence_ids.add(ev)
        try:
            raw = await self.complete("coordinator", "Coordinator", view, schema, assignments)
        except json.JSONDecodeError as exc:
            raise InvalidDecision(f"Coordinator returned unparseable JSON: {exc}") from exc
        try:
            if not isinstance(raw, dict) or set(raw) - set(view["workers"]):
                raise InvalidDecision("Invalid coordinator worker bindings")
            result = {}
            for actor, proposal in raw.items():
                if proposal is None:
                    continue
                proposal = sanitize_proposal(proposal, evidence_ids)
                p = ActionProposal.model_validate(proposal).model_dump()
                # Forward only references actually delivered to the coordinator.
                evidence = list(dict.fromkeys(e for r in reports for e in r["evidence_ids"]))
                result[actor] = {"proposal": p, "evidence_ids": evidence}
            return result
        except (ValidationError, json.JSONDecodeError) as exc:
            raise InvalidDecision(f"Invalid coordinator decision after sanitization: {exc}") from exc

    def summary(self):
        return {"provider": self.config.provider, "scripted_policy": self.config.scripted_policy, "calls": self.calls, "charged_tokens": self.used, "unknown_usage_calls": self.unknown_usage, "provider_failures": self.failures, "provider_refusals": self.refusals, "prompt_hashes": self.prompt_hashes, "is_llm": self.config.provider != "scripted", "per_actor_usage": {a: dict(v) for a,v in self.actor_usage.items()}}
