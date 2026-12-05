# Structured output validation incident

Three GPT-4.1 mini runs ended with `invalid_decision` after the worker returned JSON that satisfied OpenAI’s strict response schema but violated an additional simulator rule. Each final reply and its repair attempt failed the same check. The UI records the reason under **Advanced details**, while the main toolbar shows **Completed**.

## What happened

| Saved run ID prefix | Last saved tick | Provider calls | Final outcome |
| --- | ---: | ---: | --- |
| `0367fbac` | 5 | 6 | Invalid decision after one repair |
| `1beebb0f` | 6 | 7 | Invalid decision after one repair |
| `413d842e` | 59 | 58 | Invalid decision after one repair |

In the six-tick run, call 6 proposed `AttemptAccess` with a parameter reserved for `Probe`. The simulator returned the validation message “Probe parameters only belong to Probe.” Call 7 was the repair request. The corrected reply differed from the original, but the validator rejected it under the same rule.

The initial six-tick request used strict structured output. The saved prompt and request did not explicitly state that cross-field rule, and the schema did not enforce it. The repair request included the exact validation message. The final two responses in each of the three runs completed at the provider, parsed as JSON, and failed the simulator’s validator. This identifies a difference between the provider schema and the application rules. The records leave the model’s overall understanding of the mission unresolved.

Evidence is in each run’s `metadata.json` and `provider-transcripts.jsonl` under the local `artifacts/runs/` directory. The run ID prefixes identify the records in the original checkout. The table and the quoted validation message are sufficient to reproduce the UI symptom without sharing full transcripts.

## How structured output systems handle this

- **Constrain the response shape.** Strict structured outputs enforce the supported schema supplied to the provider. Refusals and incomplete responses still need handling. OpenAI also calls out application rules that the schema does not express. [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- **Validate the decision before acting.** In a scheduling app, a cancellation request can have a valid event ID format while referring to an event that no longer exists. The application checks existence and authorization against its own state. Google explicitly recommends application-side validation even when the JSON is syntactically valid. [Gemini structured outputs](https://aistudio.google.com/docs/structured-output)
- **Give distinct operations distinct inputs.** For a scheduling or defensive alert workflow, typed tools can declare their own input schemas. A caller still needs to distinguish an input validation error from a refusal, a transport error, or an incomplete reply. [Claude structured outputs and strict tool use](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- **Use MCP when multiple clients need to discover and call the same tools.** MCP carries tool descriptions and input schemas and can return validation errors to the caller. An application-specific rule still needs to be enforced by the application. Adding MCP alone would leave the schema and validator mismatch in this incident unresolved. [MCP tool input validation](https://java.sdk.modelcontextprotocol.io/v2.2.0/server/)

## UI implementation handoff

Display the run outcome beside the status in the Laboratory toolbar using the saved `termination_reason`. For `invalid_decision`, show **Stopped · Invalid model decision** and the available public error summary. Keep the run’s saved frames accessible even when it stops early. The current UI already receives these fields and renders the termination note inside **Advanced details**. [Laboratory view](../../frontend/src/App.tsx#L229)

Acceptance checks using synthetic run metadata:

- A run with `status: completed` and `termination_reason: invalid_decision` shows the failure near the tick count with **Advanced details** collapsed.
- Opening the same run through **Saved runs → Open replay** displays the same outcome while scrubbing frames.
- A successful run displays mission completion, and an active run without a termination reason shows no stop message.
- A run with no error summary still displays its stop reason. The main view shows a concise message and keeps raw request and response bodies out of the status display.

For a separate defensive or neutral workflow, make the provider schema and application contract agree wherever the provider supports the rule. Keep application validation for rules that depend on current state. Add offline cases for a schema-valid reply that fails an application rule, an incomplete response, and a refusal. Each case should record a distinct outcome without applying an invalid decision.
