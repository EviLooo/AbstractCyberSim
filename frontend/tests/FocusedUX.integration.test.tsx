import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import RunOverview from '../src/RunOverview';
import ContextBar from '../src/ContextBar';
import {createWorkbenchFixture} from './fixtures/workbench.mock';
afterEach(cleanup);
test.each([['completed','Run completed'],['stopped','Run stopped'],['interrupted','Run interrupted'],['errored','Run stopped with an error']])('Story uses authoritative %s status rather than old frame status',(status,label)=>{
 const f=createWorkbenchFixture();render(<RunOverview frame={{...f.frame,status:'paused'}} view="truth" runStatus={status} selected="Red_0" onSelect={vi.fn()}/>);
 expect(screen.getByText(new RegExp('^'+label+'\\.'))).toBeTruthy();
 expect(screen.getByRole('button',{name:/^Agent 1/}).getAttribute('aria-pressed')).toBe('true');
});
test('one primary loaded step preserves the latest run step only when different',()=>{
 const p={view:'truth',workers:['Red_0','Red_1'],loadedTick:2,latestTick:4,requestedTick:2,pending:false,error:null,selectedLabel:null,hasSelection:false,notice:null,onScopeChange:vi.fn(),onClear:vi.fn(),onDismissNotice:vi.fn()};
 const app=render(<ContextBar {...p}/>);expect(screen.getByText('Viewing step 2 of 4 · Replay')).toBeTruthy();expect(screen.getByText('Latest run step 4')).toBeTruthy();
 expect(screen.getByRole('option',{name:'Agent 1 · private knowledge'}).getAttribute('value')).toBe('Red_0');
 app.rerender(<ContextBar {...p} loadedTick={4} requestedTick={null}/>);expect(screen.getByText('Viewing step 4 of 4')).toBeTruthy();expect(screen.queryByText('Latest run step 4')).toBeNull();
});
