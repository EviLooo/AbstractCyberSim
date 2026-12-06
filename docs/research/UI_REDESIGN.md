# Interface redesign

This is a separate presentation change after the verified plain-language commit.
Revert the redesign commit to restore the previous interface while retaining the
language corrections. No experiment contracts or engine behavior are changed by
the redesign. Existing saved plans, drafts, runs, and URLs remain usable.

## Design decisions

The workspace uses a bright slate canvas, white working surfaces, and one blue
interaction color. Text is dark slate with muted supporting text. System Segoe UI
Variable keeps the app self-contained on this Windows device. Numeric values use
tabular figures. Main text is larger than the previous interface, and technical
records are available behind named disclosures.

Global navigation describes four jobs: watch a simulation, build experiments,
revisit history, and compare saved evaluations. A contextual recent-run menu
replaces the narrow scrolling sidebar. The layout keeps labels visible on mobile.

The experiment editor follows a real sequence: environment, teams, repeats, then
review and run. The test list and run summary remain separate from each step’s
fields. Team diagrams explain coordinator-led, peer-led, and independent
structures. Diagrams show communication arrangements, not successful behavior.
The review lists differences in other settings that could affect the comparison.

Results show available sample counts beside values, preserve unsuccessful mission
counts, and explain metrics without requiring hover. No data or winner claims are
invented. History provides search and a status filter. Advanced analysis retains
its original machine-readable records behind a technical-details disclosure.

## Modules

- `frontend/src/ui/WorkbenchShell.tsx` owns navigation and workspace structure.
- `frontend/src/ui/workbench.css` owns global design tokens and presentation.
- `frontend/src/ui/SimulationWelcome.tsx` explains the single-run flow.
- `frontend/src/ui/RunHistory.tsx` owns searchable saved-run presentation.
- `frontend/src/ui/ComparisonSummary.tsx` presents matching-run analysis.
- `frontend/src/ui/ResultsWorkspace.tsx` opens saved experiment comparisons from the
  main Results page; individual-run analysis stays in an advanced disclosure.
- `frontend/src/experiments/useExperimentPlanner.ts` retains API and draft behavior.
- `frontend/src/experiments/flow.ts` defines setup stages and review checks.
- `frontend/src/experiments/TestEditor.tsx`, `TeamDiagram.tsx`, and `PlanReview.tsx`
  render the guided configuration flow using the existing settings components.
- `frontend/src/experiments/planner.css` owns planner layout and responsive rules.

The installed UI/UX, existing-project redesign, and frontend-design skills guided
the work. Their generic marketing-page recommendations were not applied to the
simulation workspace. No new UI library or external font service is required.

Validation included the production build, 117 backend checks, 21 frontend checks,
and a browser-driven four-run scripted experiment in an isolated data directory.
The browser review covered the guided steps, configuration validation, parallel
execution, metric help, reopening results, run-history search, saved replay, and
phone and landscape layouts. No live model calls were used for these checks.
