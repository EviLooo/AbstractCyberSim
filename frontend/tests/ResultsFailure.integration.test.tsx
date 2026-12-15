import {afterEach,expect,test,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import ResultsWorkspace from '../src/ui/ResultsWorkspace';

afterEach(()=>{cleanup();vi.unstubAllGlobals();});

test.each([[405,''],[502,'<html>Unavailable</html>'],[200,'invalid']] as const)(
  'unreadable HTTP %i response never claims that the saved collection is empty',
  async(status,body)=>{
    vi.stubGlobal('fetch',vi.fn()
      .mockResolvedValueOnce(new Response(body,{status}))
      .mockResolvedValue(new Response('[]')));
    render(<ResultsWorkspace onPlan={()=>{}}>{null}</ResultsWorkspace>);
    expect((await screen.findByRole('alert')).textContent).toContain('Could not load experiments');
    expect(screen.queryByText(/No saved experiment results yet|SyntaxError/)).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Retry'}));
    expect(await screen.findByText('No saved experiment results yet')).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
  }
);

test('a failed selected result is distinct from an empty list',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValueOnce(new Response('[{"id":"saved","name":"Saved","status":"completed"}]'))
    .mockResolvedValue(new Response('',{status:405})));
  render(<ResultsWorkspace onPlan={()=>{}}>{null}</ResultsWorkspace>);
  expect((await screen.findByRole('alert')).textContent).toContain('Could not load results');
  expect(screen.queryByText(/No saved experiment results yet/)).toBeNull();
});
