import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import ContextBar from '../src/ContextBar';
afterEach(cleanup);
test('context distinguishes loaded state, requested loading and unavailable data without inventing zero', () => {
  const props={view:'truth',workers:['Red_0'],loadedTick:0,latestTick:4,requestedTick:0,pending:false,error:null,selectedLabel:null,hasSelection:false,notice:null,onScopeChange:vi.fn(),onClear:vi.fn(),onDismissNotice:vi.fn()};
  const app=render(<ContextBar {...props}/>);
  expect(screen.getByText('Viewing step 0 of 4 · Replay')).toBeTruthy();
  expect(screen.getByRole('combobox', {name:'Knowledge view'})).toBeTruthy();
  app.rerender(<ContextBar {...props} loadedTick={null} requestedTick={2} pending hasSelection/>);
  const context=screen.getByRole('region',{name:'Investigation context'});
  expect(context.getAttribute('aria-busy')).toBe('true');
  expect(within(context).getByText('No saved frame loaded')).toBeTruthy();
  expect(within(context).getByText('Loading requested step 2…')).toBeTruthy();
  expect(within(context).getByText('Selection awaiting saved frame')).toBeTruthy();
  app.rerender(<ContextBar {...props} loadedTick={null} error="Frame missing"/>);
  expect(screen.getByRole('alert').textContent).toContain('Frame missing');
  expect(screen.queryByText('Viewing step 0 of 4 · Replay')).toBeNull();
});
test('private notice offers return and dismissal; context has labelled keyboard-focusable controls', () => {
  const change=vi.fn(),clear=vi.fn(),dismiss=vi.fn();
  render(<ContextBar view="Red_0" workers={['Red_0']} loadedTick={4} latestTick={4} requestedTick={null} pending={false} error={null} selectedLabel="10.0.0.1" hasSelection notice="Red_0" onScopeChange={change} onClear={clear} onDismissNotice={dismiss}/>);
  expect(screen.getByText(/previous selection was cleared/)).toBeTruthy();
  const button=screen.getByRole('button',{name:'Clear selected entity'});button.focus();expect(document.activeElement).toBe(button);fireEvent.click(button);expect(clear).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'Back to Researcher truth'}));expect(change).toHaveBeenCalledWith('truth');
  fireEvent.click(screen.getByRole('button',{name:'Dismiss scope change notice'}));expect(dismiss).toHaveBeenCalledOnce();
});
