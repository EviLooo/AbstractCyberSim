# Simpler operator interface — 15 October 2026

The previous run screen displayed investigation records, baseline diagnostics,
mission counters, defender tracks, route rules, evidence ages, action internals
and message payloads together. The user could not identify the actual goal,
current activity or result among these records.

The default screen now shows the goal, confirmed progress, one activity card per
visible agent, the map and replay controls. Labels explain recorded actions in
plain language. A completed run is not automatically a successful mission.
Private views show only that agent's access and activity; they cannot confirm
team success or reveal another worker's activity through the new summary.

One **Advanced details** disclosure retains the technical metrics and grouped,
individually collapsed investigation, decision, mission, defender, network,
history and action/message records. The detailed selected-item inspector and
exploration-only manual controls remain available there. Underlying data,
evaluation rules, organization logic and simulator semantics have not changed.

## Setup decisions

Fresh browser setup selects the investigative profile with one independent,
programmed agent. This changes only the new operator UI default, not saved runs,
backend defaults or predeclared experiment configurations. Its main controls
are challenge, organization, agent count/type and maximum steps. Selecting a
language-model agent exposes its installed model name. Advanced settings retains
all previous profile, policy, budget, evidence, transport, fixture, JSON and
import/export controls. Historical profiles are accessible only there; none of
their code or regression coverage was removed. The experiment planner's initial
base is now the research profile rather than the historical legacy profile.

The existing React/CSS stack, colors and navigation are retained. The local
UI/UX search did not find applicable progressive-disclosure guidance; the design
uses the skill's general form/accessibility guidance and the user's requested
goal/action/result structure, rather than claiming a matching database result.

## Implementation

- `frontend/src/App.tsx`: disclosures, simple setup/default, plain map selection,
  simplified toolbar/help and preserved research panels.
- `frontend/src/SimpleSetup.tsx`: basic form and recipe-dependent target,
  capability and defender settings.
- `frontend/src/overviewProjection.ts` and `RunOverview.tsx`: view-scoped plain
  progress/activity. Unknown, rejected and unfinished outcomes stay distinct.
- `frontend/src/Network.tsx`: refit on actual container-size changes and a
  visible Fit map control; ordinary tick updates still preserve the camera.
- `frontend/src/style.css`: legible primary controls, spacing, keyboard focus
  and responsive map/summary layout.

## Verification

The production build passes. All 18 frontend projection checks pass, including
three new cases for truthful outcomes and private-view boundaries. Browser
acceptance uses real HTTP endpoints and the actual native simulator; no mocked
provider replaces the engine. It validates all three main challenge presets,
creates a fresh paused world, advances exactly one native tick, and verifies
zero model calls. The software-check run is explicitly stopped afterward.

The user's existing successful tick-15 run is inspected without advancing it.
The default screen hides raw evidence/metrics; Advanced details and its nested
groups reveal the original panels, and the main control closes via keyboard.
Switching to the private view removes team-success claims. Screenshots cover
setup, the completed run, and private view. A 390px mobile check has no page
overflow; visual inspection caught and corrected an off-screen map after resize.
The final map is visible after resizing and its Fit map control works.

An initial browser check timed out because the nested select's accessible name
did not match its visible label exactly. Explicit matching accessible labels
were added; the original failed receipt is preserved locally. No acceptance
criterion was weakened. Portable results: `examples/clean-ui-20261015.json`.

## Limits and continuation

This is an operator-interface change, not new scientific evidence or completed
Qwen qualification. Existing saved runs and frozen exports remain historical;
the changed frontend source means future studies require a new source-bound
freeze. No scientific sweeps, live model calls, push or merge are part of this
UI task. UI changes are local until explicitly published.
