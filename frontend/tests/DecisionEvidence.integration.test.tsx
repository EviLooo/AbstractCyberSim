import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import DecisionEvidence from '../src/DecisionEvidence';
import type { Frame } from '../src/types';
import { createWorkbenchFixture } from './fixtures/workbench.mock';

afterEach(cleanup);

function searchFrame(): Frame {
  const frame = createWorkbenchFixture().frame;
  const decision = frame.decisions!.Red_0;
  decision.policy = 'local_search';
  decision.selected = { action: 'Sleep', target: 'OWN_TARGET' };
  decision.alternatives = [{
    proposal: { action: 'Sleep', target: 'OWN_TARGET' },
    estimated_action_ticks: 0, estimated_remaining_ticks: 0,
    observed_goal: false, observed_failures: 0,
    reason: 'Saved fixture',
  }];
  return frame;
}

test('missing session and planning estimates are unavailable, not zero or deadline failure', () => {
  const frame = searchFrame();
  const original = structuredClone(frame);
  render(<DecisionEvidence frame={frame} view="Red_0"/>);
  expect(screen.getByText(/source Not recorded/)).toBeTruthy();
  expect(screen.getByRole('cell', { name: 'Not recorded' })).toBeTruthy();
  expect(screen.getByText(/Planning score: Not recorded/)).toBeTruthy();
  expect(screen.getByText(/Time budget estimate: Not recorded/)).toBeTruthy();
  expect(screen.queryByText(/Estimated deadline overrun/)).toBeNull();
  expect(screen.queryByText(/Fits estimated time budget/)).toBeNull();
  expect(frame).toEqual(original);
});

test.each([true, false])('recorded session zero, score zero and deadline feasibility %s remain explicit', feasible => {
  const frame = searchFrame();
  const decision = frame.decisions!.Red_0;
  decision.selected!.session = 0;
  Object.assign(decision.alternatives[0], { planning_score: 0, deadline_feasible: feasible });
  decision.alternatives[0].proposal.session = 0;
  render(<DecisionEvidence frame={frame} view="Red_0"/>);
  expect(screen.getByText(/source 0/)).toBeTruthy();
  expect(screen.getAllByRole('cell')[1].textContent).toBe('0');
  expect(screen.getByText(/Planning score: 0.0/)).toBeTruthy();
  expect(screen.getByText(feasible ? /Fits estimated time budget/ : /Estimated deadline overrun/)).toBeTruthy();
  expect(screen.queryByText(/Time budget estimate: Not recorded/)).toBeNull();
});

test('switching from researcher to private decisions removes peer and structure records', () => {
  const frame = searchFrame();
  frame.decisions!.Red_1.selected!.target = 'PEER_DECISION_SENTINEL';
  frame.diagnostics!.structure = { secret: 'STRUCTURE_SENTINEL' };
  const { container, rerender } = render(<DecisionEvidence frame={frame} view="truth"/>);
  expect(container.textContent).toContain('PEER_DECISION_SENTINEL');
  expect(container.textContent).toContain('STRUCTURE_SENTINEL');
  rerender(<DecisionEvidence frame={frame} view="Red_0"/>);
  expect(container.textContent).toContain('OWN_TARGET');
  expect(container.textContent).not.toContain('PEER_DECISION_SENTINEL');
  expect(container.textContent).not.toContain('STRUCTURE_SENTINEL');
  rerender(<DecisionEvidence frame={frame} view="Red_7"/>);
  expect(screen.getByText(/No saved baseline decision this tick/)).toBeTruthy();
  expect(container.textContent).not.toContain('OWN_TARGET');
});
