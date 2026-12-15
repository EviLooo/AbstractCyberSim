import { StrictMode, act } from 'react';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type cytoscape from 'cytoscape';
import App from '../src/App';
import type { Frame } from '../src/types';
import { createWorkbenchFixture, TEST_RUN_ID, OWN_HOST, OBSERVED_HOST, PEER_HOST, PEER_EVIDENCE, TRUTH_ONLY } from './fixtures/workbench.mock';
const renderer=vi.hoisted(()=>({cores:[] as cytoscape.Core[]}));
vi.mock('cytoscape',async importOriginal=>{
  const actual=await importOriginal<{default:typeof cytoscape}>();
  return {default:(options:cytoscape.CytoscapeOptions)=>{
    const core=actual.default({...options,container:undefined,headless:true,styleEnabled:true});renderer.cores.push(core);return core;
  }};
});
type Pending={id:string;tick:number;finish:(r:Response)=>void};
let fixture:Omit<ReturnType<typeof createWorkbenchFixture>, 'frame'> & {frame:Frame},runs:ReturnType<typeof createWorkbenchFixture>['run'][],pending:Pending[],defer:boolean,unexpected:string[],frameRequests:number;
let holdRunReads:boolean, runReads:((r:Response)=>void)[];
const B='b'.repeat(32);
const response=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status});
beforeEach(()=>{
  fixture=createWorkbenchFixture();fixture.frame.actions=[{actor:'Red_0',proposal:{action:'Sleep',session:0,rationale:'MOCK_ACTION'},native_action:'MOCK Sleep',valid:true,rejection:null,outcome:'UNKNOWN'}];runs=[{...fixture.run,name:'MOCK RUN A'},{...fixture.run,id:B,name:'MOCK RUN B'}];pending=[];defer=false;holdRunReads=false;runReads=[];unexpected=[];frameRequests=0;renderer.cores=[];
  vi.spyOn(window,'scrollTo').mockImplementation(()=>{});vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}`);
  vi.stubGlobal('fetch',vi.fn<typeof fetch>(async(input,init)=>{
    const url=new URL(typeof input==='string'?input:input instanceof URL?input.href:input.url,window.location.origin);const method=init?.method??'GET';
    if(url.origin===window.location.origin){
      if(method==='GET'&&url.pathname==='/api/runs')return holdRunReads ? new Promise<Response>(finish=>runReads.push(finish)) : response(runs);
      if(method==='GET'&&url.pathname==='/api/capabilities')return response(fixture.capabilities);
      if(method==='POST'&&url.pathname==='/api/configs/validate')return response(fixture.config);
      const match=url.pathname.match(/^\/api\/runs\/([ab]{32})\/frame$/);
      if(method==='GET'&&match){
        frameRequests++;const tick=url.searchParams.has('tick')?Number(url.searchParams.get('tick')):runs.find(r=>r.id===match[1])!.tick;
        if(defer)return new Promise<Response>(finish=>pending.push({id:match[1],tick,finish}));
        return response({...fixture.frame,tick});
      }
    }
    unexpected.push(method+' '+url.pathname+url.search);throw Error('Unexpected request - no execution authorized');
  }));
});
afterEach(async()=>{
  // Cytoscape headless disposal schedules its own final zero-delay notification.
  // Drain that once AFTER unmount; any surviving interval still fails the zero-timer check.
  try {cleanup();await vi.runOnlyPendingTimersAsync();expect(vi.getTimerCount()).toBe(0);expect(unexpected).toEqual([]);for(const core of renderer.cores)expect(core.destroyed()).toBe(true);}
  finally{vi.clearAllTimers();vi.useRealTimers();vi.unstubAllGlobals();vi.restoreAllMocks();window.history.replaceState(null,'','/');}
});
async function mount(){await act(async()=>{render(<StrictMode><App/></StrictMode>);});await act(async()=>{await vi.advanceTimersByTimeAsync(250);});}
const context=()=>screen.getByRole('region',{name:'Investigation context'});
async function tick(n:number){await act(async()=>{fireEvent.change(screen.getByRole('slider',{name:'Replay step'}),{target:{value:String(n)}});});return pending.at(-1)!;}
async function finish(p:Pending,tick=p.tick,canary='',status=200){
  const frame:Frame=structuredClone(fixture.frame);frame.tick=tick;if(canary)frame.actions[0].proposal.rationale=canary;
  await act(async()=>{p.finish(response(status===200?frame:{detail:canary},status));});
}
function chooseHost(host:string){const picker=screen.getByRole('combobox',{name:'Inspect node'});const option=Array.from(picker.querySelectorAll('option')).find(o=>o.textContent?.includes(host))!;fireEvent.change(picker,{target:{value:option.value}});}

test('single global scope selector clears selection and private data, notices dismiss/return, modes and URL remain consistent',async()=>{
  await mount();expect(screen.getAllByRole('combobox',{name:'Knowledge view'})).toHaveLength(1);chooseHost(PEER_HOST);
  expect(context().textContent).toContain(PEER_HOST);
  fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
  expect(context().textContent).toContain('No entity selected');expect(window.location.search).toContain('view=Red_0');expect(window.location.search).not.toContain('selection=');
  expect(document.body.textContent).not.toContain(PEER_EVIDENCE);expect(document.body.textContent).not.toContain(TRUTH_ONLY);
  expect(screen.getByRole('complementary',{name:'Scope change notice'}).textContent).toContain('previous selection was cleared');
  fireEvent.click(screen.getByRole('button',{name:/^Organization$/}));
  expect(screen.getByText('Active communication',{exact:true})).toBeTruthy();
  fireEvent.change(screen.getByRole('combobox',{name:'Inspect node'}),{target:{value:'0'}});
  expect(context().textContent).toContain('Selected Agent 1');
  fireEvent.click(screen.getByRole('button',{name:'Clear selected entity'}));expect(context().textContent).toContain('No entity selected');
  fireEvent.click(screen.getByRole('button',{name:'Dismiss scope change notice'}));expect(screen.queryByRole('complementary',{name:'Scope change notice'})).toBeNull();
  fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_1'}});
  fireEvent.click(screen.getByRole('button',{name:'Back to Researcher truth'}));expect((screen.getByRole('combobox',{name:'Knowledge view'})as HTMLSelectElement).value).toBe('truth');expect(window.location.search).not.toContain('view=');
});

test('private address-only context label never exposes the hidden hostname',async()=>{
  fixture.frame.private_views.Red_0.native.known.hostname=[];
  await mount();fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
  fireEvent.change(screen.getByRole('combobox',{name:'Inspect node'}),{target:{value:'0'}});
  expect(context().textContent).toContain('10.0.0.1');expect(context().textContent).not.toContain(OWN_HOST);
});

test('rapid tick responses cannot regress loaded context; keeps the committed snapshot visible and preserves canvas camera',async()=>{
  fixture.frame.actions[0].proposal.rationale='OLD_FRAME_ACTION_CANARY';await mount();chooseHost(OWN_HOST);fireEvent.click(screen.getByRole('tab',{name:'Actions & decisions'}));
  const core=renderer.cores.at(-1)!;act(()=>{core.zoom(.8);core.pan({x:42,y:19});});
  defer=true;const one=await tick(1);expect(context().textContent).toContain('Loading requested step 1');expect(context().textContent).toContain('Showing saved step 4');
  expect(screen.getByText('Recorded reason: OLD_FRAME_ACTION_CANARY')).toBeTruthy();expect(screen.getByRole('combobox',{name:'Inspect node'})).toBeTruthy();expect(core.destroyed()).toBe(false);
  const two=await tick(2);await finish(two,2,'LATEST_FRAME_CANARY');expect(context().textContent).toContain('Viewing step 2');
  expect(renderer.cores.at(-1)!.zoom()).toBeCloseTo(.8);expect(renderer.cores.at(-1)!.pan()).toEqual({x:42,y:19});
  await finish(one,1,'STALE_FRAME_CANARY');expect(context().textContent).toContain('Viewing step 2');expect(document.body.textContent).not.toContain('STALE_FRAME_CANARY');
  expect(window.location.search).toContain('tick=2');
});

test('scope changed during pending tick applies current projection to arriving data without restoring selection',async()=>{
  await mount();chooseHost(PEER_HOST);defer=true;const p=await tick(2);
  fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
  await finish(p);expect(context().textContent).toContain('Viewing step 2');expect(context().textContent).toContain('No entity selected');
  expect(document.body.textContent).not.toContain(PEER_EVIDENCE);expect(document.body.textContent).not.toContain(TRUTH_ONLY);
  expect(screen.queryByRole('option',{name:new RegExp(PEER_HOST)})).toBeNull();
});

test('rapid run changes and same-run reopen reject obsolete responses and preserve correct context',async()=>{
  await mount();defer=true;
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:/MOCK RUN B/}));});const requestB=pending.at(-1)!;expect(requestB.id).toBe(B);
  expect(context().textContent).toContain('No saved frame loaded');
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:/MOCK RUN A/}));});const requestA=pending.at(-1)!;expect(requestA.id).toBe(TEST_RUN_ID);
  await finish(requestA,4,'CURRENT_RUN_A');await finish(requestB,4,'STALE_RUN_B');expect(document.body.textContent).not.toContain('STALE_RUN_B');expect(context().textContent).toContain('Viewing step 4');
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:/MOCK RUN A/}));});const reopened=pending.at(-1)!;await finish(reopened);expect(context().textContent).toContain('Viewing step 4');
});

test('latest failure and mismatched tick show unavailable state; obsolete failure cannot erase newer success',async()=>{
  await mount();defer=true;const one=await tick(1);const two=await tick(2);await finish(two);await finish(one,1,'OLD_FAILURE',404);
  expect(screen.queryByRole('alert')).toBeNull();expect(context().textContent).toContain('Viewing step 2');
  const three=await tick(3);await finish(three,3,'Requested frame missing',404);expect(screen.getByRole('alert').textContent).toContain('Requested frame missing');expect(context().textContent).toContain('Showing saved step 2');
  const zero=await tick(0);await finish(zero,4);expect(screen.getByRole('alert').textContent).toContain('does not match');expect(context().textContent).not.toContain('Viewing step 4');
});

test('restored URL private actor is not replaced while loading; metadata polling does not invalidate historical frame',async()=>{
  runs=runs.map(r=>({...r,status:'running'}));
  window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}&tick=2&mode=team&view=Red_1&selection=Red_1`);defer=true;await mount();const p=pending.at(-1)!;
  expect((screen.getByRole('combobox',{name:'Knowledge view'})as HTMLSelectElement).value).toBe('Red_1');await finish(p);
  expect(context().textContent).toContain('Selected Agent 2');expect(screen.getByRole('button',{name:/^Organization$/}).getAttribute('aria-pressed')).toBe('true');
  const requests=frameRequests;runs=runs.map(r=>({...r,tick:8}));await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});expect(frameRequests).toBe(requests);expect(context().textContent).toContain('Viewing step 2');expect(window.location.search).toContain('selection=Red_1');
});

test('latest polling retains the last committed frame until accepted; absent private actor fallback waits for current frame',async()=>{
  runs=runs.map(r=>({...r,status:'running'}));
  await mount();fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_1'}});defer=true;runs=runs.map(r=>({...r,tick:5}));
  await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});expect(context().textContent).toContain('Showing saved step 4');expect((screen.getByRole('combobox',{name:'Knowledge view'})as HTMLSelectElement).value).toBe('Red_1');
  const p=pending.at(-1)!;delete fixture.frame.private_views.Red_1;await finish(p,5);expect(context().textContent).toContain('Viewing step 5');expect((screen.getByRole('combobox',{name:'Knowledge view'})as HTMLSelectElement).value).toBe('Red_0');expect(context().textContent).toContain('No entity selected');
});

test('pending request completion after unmount does not leave timers or revive the canvas',async()=>{
  await mount();defer=true;const p=await tick(1);cleanup();const n=renderer.cores.length;await finish(p);expect(renderer.cores.length).toBe(n);expect(document.body.textContent).toBe('');
});


test('Latest invalidates pending replay and displays actual loaded tick, not a fabricated replay state',async()=>{
  await mount();fireEvent.click(screen.getByRole('tab',{name:/^Messages/}));defer=true;const historical=await tick(1);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:/^Latest$/}));});
  const latest=pending.at(-1)!;expect(latest.tick).toBe(4);
  expect(context().textContent).toContain('Loading latest saved frame');
  expect(screen.getByRole('heading',{name:'Message transport'})).toBeTruthy();expect(context().textContent).toContain('Showing saved step 4');
  await finish(latest);await finish(historical,1,'OBSOLETE_REPLAY');
  expect(context().textContent).toContain('Viewing step 4');expect(context().textContent).toContain('Viewing step 4 of 4');
  expect(window.location.search).not.toContain('tick=');expect(document.body.textContent).not.toContain('OBSOLETE_REPLAY');
});


test('saved Replay advances and stops at its limit without reviving stale context or adding an end request',async()=>{
  runs=runs.map(r=>({...r,tick:1}));await mount();
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Restart replay from step 0'}));});
  expect(context().textContent).toContain('Viewing step 0');expect(screen.getByRole('button',{name:'Pause replay'})).toBeTruthy();
  await act(async()=>{await vi.advanceTimersByTimeAsync(500);});expect(context().textContent).toContain('Viewing step 1');
  const requests=frameRequests;await act(async()=>{await vi.advanceTimersByTimeAsync(500);});
  expect(screen.getByRole('button',{name:'Restart replay from step 0'})).toBeTruthy();expect(frameRequests).toBe(requests);
  expect(context().textContent).toContain('Viewing step 1');expect(window.location.search).toContain('tick=1');
});


test('out-of-order metadata polling cannot rewind loaded frame context after a newer refresh',async()=>{
  runs=runs.map(r=>({...r,status:'running'}));
  await mount();holdRunReads=true;const oldRuns=structuredClone(runs);
  await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});const oldRead=runReads.at(-1)!;
  await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});const newRead=runReads.at(-1)!;
  runs=runs.map(r=>({...r,tick:5}));await act(async()=>{newRead(response(runs));});
  expect(context().textContent).toContain('Viewing step 5');const requests=frameRequests;
  await act(async()=>{oldRead(response(oldRuns));});
  expect(context().textContent).toContain('Viewing step 5');expect(frameRequests).toBe(requests);
  expect((screen.getByRole('slider',{name:'Replay step'})as HTMLInputElement).max).toBe('5');
});


// F-SA-01: a newer issued poll must not starve an older response that is
// newer than every response accepted so far.
test('F-SA-01 overlapping slow polls settle ticks 5 through 8 while a newer request is still pending',async()=>{
  runs=runs.map(r=>({...r,status:'running'}));
  await mount();holdRunReads=true;
  await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});let previous=runReads.at(-1)!;
  for(const value of [5,6,7,8]){
    await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});const newest=runReads.at(-1)!;
    runs=runs.map(r=>({...r,tick:value}));
    await act(async()=>{previous(response(runs));});
    expect(context().textContent).toContain(`Viewing step ${value}`);
    expect((screen.getByRole('slider',{name:'Replay step'})as HTMLInputElement).max).toBe(String(value));
    previous=newest;
  }
});

test('F-SA-01 newest settled errors and successes cannot be overwritten by older poll outcomes',async()=>{
  runs=runs.map(r=>({...r,status:'running'}));
  await mount();holdRunReads=true;
  async function issue(){await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});return runReads.at(-1)!;}
  const old=await issue(),newest=await issue();
  await act(async()=>{newest(response({detail:'SYNTHETIC latest poll failure'},500));});
  expect(screen.getByText('Reconnecting')).toBeTruthy();
  await act(async()=>{old(response(runs));});
  expect(screen.getByText('Reconnecting')).toBeTruthy();
  const recovery=await issue();runs=runs.map(r=>({...r,tick:6}));
  await act(async()=>{recovery(response(runs));});
  expect(screen.getByText('Connected locally')).toBeTruthy();expect(context().textContent).toContain('Viewing step 6');
  const olderFailure=await issue(),latestSuccess=await issue();runs=runs.map(r=>({...r,tick:7}));
  await act(async()=>{latestSuccess(response(runs));});
  await act(async()=>{olderFailure(response({detail:'SYNTHETIC obsolete failure'},500));});
  expect(screen.getByText('Connected locally')).toBeTruthy();expect(context().textContent).toContain('Viewing step 7');
  expect(screen.queryByText(/Service connection lost/)).toBeNull();
});

// F-SA-02: selection is validated only against an accepted frame's
// authorized entity union, not against one canvas or a pending frame.
test('F-SA-02 t4 to t1 replay clears an undiscovered private host, URL and empty Inspector only after acceptance',async()=>{
  await mount();fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});chooseHost(OBSERVED_HOST);
  const core=renderer.cores.at(-1)!;act(()=>{core.zoom(.7);core.pan({x:17,y:29});});
  defer=true;const historical=await tick(1);
  expect(window.location.search).toContain(`selection=${OBSERVED_HOST}`);expect(context().textContent).toContain('Selected '+OBSERVED_HOST);
  expect(core.destroyed()).toBe(false);expect(core.zoom()).toBe(.7);expect(core.pan()).toEqual({x:17,y:29});
  fixture.frame.private_views.Red_0.native.known.hostname=fixture.frame.private_views.Red_0.native.known.hostname.filter(h=>h!==OBSERVED_HOST);
  fixture.frame.private_views.Red_0.native.known.ip_address=fixture.frame.private_views.Red_0.native.known.ip_address.filter(ip=>ip!=='10.0.0.2');
  fixture.frame.private_views.Red_0.research_evidence=fixture.frame.private_views.Red_0.research_evidence?.filter(e=>e.observed_tick<=1);
  await finish(historical);
  expect(context().textContent).toContain('Viewing step 1');expect(context().textContent).toContain('No entity selected');
  expect(window.location.search).not.toContain('selection=');expect(screen.queryByRole('button',{name:'Clear selected entity'})).toBeNull();
  const inspector=screen.getByRole('complementary',{name:'Case file Inspector'});
  expect(within(inspector).getByText('Investigate this step')).toBeTruthy();expect(inspector.querySelector('.inspector-body')?.textContent).not.toBe('');
  expect(screen.getByRole('combobox',{name:'Inspect node'}).textContent).not.toContain(OBSERVED_HOST);
  expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');
  expect(document.body.textContent).not.toContain(PEER_EVIDENCE);
});

test('F-SA-02 valid Story worker survives both graph modes, loading and frame refresh with the current camera',async()=>{
  await mount();fireEvent.click(within(screen.getByRole('region',{name:'Simulation overview'})).getByRole('button',{name:/^Agent 1 /}));
  for(const mode of ['Organization','Network']){
    fireEvent.click(screen.getByRole('button',{name:mode}));expect(context().textContent).toContain('Selected Agent 1');
    expect(window.location.search).toContain('selection=Red_0');expect(screen.getByRole('navigation',{name:'Available records for Red_0'})).toBeTruthy();
  }
  const core=renderer.cores.at(-1)!;act(()=>{core.zoom(.65);core.pan({x:39,y:23});});
  defer=true;const next=await tick(3);expect(window.location.search).toContain('selection=Red_0');expect(core.destroyed()).toBe(false);
  await finish(next);expect(context().textContent).toContain('Selected Agent 1');
  expect(renderer.cores.at(-1)!.zoom()).toBeCloseTo(.65);expect(renderer.cores.at(-1)!.pan()).toEqual({x:39,y:23});
  expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');
});

test('F-SA-02 valid host remains selected in Organization after a frame refresh without changing the team camera',async()=>{
  await mount();chooseHost(OBSERVED_HOST);fireEvent.click(screen.getByRole('button',{name:'Organization'}));
  expect(window.location.search).toContain(`selection=${OBSERVED_HOST}`);expect(context().textContent).toContain(OBSERVED_HOST);
  const core=renderer.cores.at(-1)!;act(()=>{core.zoom(.8);core.pan({x:21,y:32});});
  defer=true;const next=await tick(3);await finish(next);
  expect(window.location.search).toContain(`selection=${OBSERVED_HOST}`);expect(context().textContent).toContain(OBSERVED_HOST);
  expect(renderer.cores.at(-1)!.zoom()).toBeCloseTo(.8);expect(renderer.cores.at(-1)!.pan()).toEqual({x:21,y:32});
  expect(screen.getByRole('button',{name:'Organization'}).getAttribute('aria-pressed')).toBe('true');
});

test('F-SA-02 failed frame loading retains selection until a successful frame can validate it',async()=>{
  await mount();chooseHost(OWN_HOST);defer=true;const missing=await tick(1);
  await finish(missing,1,'SYNTHETIC missing frame',404);
  expect(window.location.search).toContain(`selection=${OWN_HOST}`);expect(screen.getByRole('alert').textContent).toContain('SYNTHETIC missing frame');
  const recovery=await tick(2);await finish(recovery);
  expect(context().textContent).toContain('Viewing step 2');expect(context().textContent).toContain(OWN_HOST);
  expect(window.location.search).toContain(`selection=${OWN_HOST}`);
});

test('F-SA-02 restored coordinator selection waits for run metadata before validating architecture',async()=>{
  window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}&mode=team&selection=Coordinator`);holdRunReads=true;
  await mount();expect(window.location.search).toContain('selection=Coordinator');
  const metadata=runReads.at(-1)!;await act(async()=>{metadata(response(runs));});
  expect(context().textContent).toContain('Selected Coordinator');expect(window.location.search).toContain('selection=Coordinator');
  expect(screen.getByRole('button',{name:'Organization'}).getAttribute('aria-pressed')).toBe('true');
});

test('slow playback waits for each committed frame; failed steps keep the accepted view and can be retried',async()=>{
  await mount();
  defer=true;
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Restart replay from step 0'}));});
  const zero=pending.at(-1)!;
  expect(zero.tick).toBe(0);
  const count=frameRequests;
  await act(async()=>{await vi.advanceTimersByTimeAsync(1250);});
  expect(frameRequests).toBe(count);
  expect(context().textContent).toContain('Showing saved step 4');
  await finish(zero);
  await act(async()=>{await vi.advanceTimersByTimeAsync(500);});
  const one=pending.at(-1)!;expect(one.tick).toBe(1);
  await finish(one,1,'Saved replay frame unavailable',404);
  expect(screen.getByRole('button',{name:'Play replay'})).toBeTruthy();
  expect(context().textContent).toContain('Showing saved step 0');
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Retry saved step 1'}));});
  expect(pending.at(-1)).not.toBe(one);await finish(pending.at(-1)!);
  expect(context().textContent).toContain('Viewing step 1');
  expect(document.querySelector('.workbench-map .graph')).toBeTruthy();
});


test('pause and resume keep the committed step and cancel the pending timer',async()=>{
  await mount();
  await tick(1);
  const replay=screen.getByRole('region',{name:'Saved replay'});
  const press=async(name:string)=>await act(async()=>{fireEvent.click(within(replay).getByRole('button',{name}));});
  await press('Play replay');
  await act(async()=>{await vi.advanceTimersByTimeAsync(500);});
  expect(context().textContent).toContain('Viewing step 2 of 4');
  await press('Pause replay');
  const count=frameRequests;
  await act(async()=>{await vi.advanceTimersByTimeAsync(1500);});
  expect(frameRequests).toBe(count);
  await press('Play replay');
  await press('Pause replay');
  await press('Play replay');
  expect(context().textContent).toContain('Viewing step 2 of 4');
  await act(async()=>{await vi.advanceTimersByTimeAsync(500);});
  expect(context().textContent).toContain('Viewing step 3 of 4');
  expect(frameRequests).toBe(count+1);
});

test('seeking backward during playback pauses, then Play continues from the chosen frame',async()=>{
  await mount();
  await tick(3);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Play replay'}));});
  await tick(1);
  expect(screen.getByRole('button',{name:'Play replay'})).toBeTruthy();
  const requests=frameRequests;
  await act(async()=>{await vi.advanceTimersByTimeAsync(600);});
  expect(frameRequests).toBe(requests);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Play replay'}));});
  await act(async()=>{await vi.advanceTimersByTimeAsync(500);});
  expect(context().textContent).toContain('Viewing step 2 of 4');
  expect(frameRequests).toBe(requests+1);
});

test('a Timeline jump from delivery back to observation keeps the lens and valid host, preserving the frame on failure',async()=>{
  await mount();
  fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
  chooseHost(OWN_HOST);
  fireEvent.click(screen.getByRole('tab',{name:'Timeline'}));
  const records=screen.getByRole('region',{name:'Investigation records'});
  const observed=within(records).getByRole('button',{name:'View observed step 3'});
  defer=true;
  await act(async()=>{fireEvent.click(observed);});
  const jump=pending.at(-1)!;
  expect(jump.tick).toBe(3);
  expect(within(records).getByText('Recorded tracks for step 4')).toBeTruthy();
  await finish(jump,3,'Missing synthetic historical frame',404);
  expect(within(records).getByText('Recorded tracks for step 4')).toBeTruthy();
  expect(screen.getByRole('alert').textContent).toContain('Missing synthetic historical frame');
  await act(async()=>{fireEvent.click(within(records).getByRole('button',{name:'View observed step 3'}));});
  await finish(pending.at(-1)!);
  expect(within(records).getByText('Recorded tracks for step 3')).toBeTruthy();
  expect(context().textContent).toContain('Viewing step 3 of 4');
  expect(window.location.search).toContain('view=Red_0');
  expect(window.location.search).toContain('selection='+OWN_HOST);
});

test('short desktop moves the one replay strip above the persistent map and preserves open Usage accounting',async()=>{
  vi.stubGlobal('innerWidth',1440);vi.stubGlobal('innerHeight',1000);
  fixture.frame.cognition={is_llm:true,provider:'openai',calls:7,charged_tokens:900,per_actor_usage:{Red_0:{charged_tokens:120},Red_1:{charged_tokens:330}}};
  await mount();
  const replay=screen.getByRole('region',{name:'Saved replay'}),map=screen.getByLabelText('CybORG network graph');
  const usage=screen.getByRole('region',{name:'Usage accounting'}),summary=within(usage).getByText('Usage accounting');
  const events=within(replay).getByRole('button',{name:'Recorded action markers'});
  fireEvent.click(events);events.focus();fireEvent.click(summary);
  expect(map.compareDocumentPosition(replay)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  for(const [width,height] of [[1010,761],[1280,720],[1180,1000],[768,1000],[1440,1000]]){
    await act(async()=>{vi.stubGlobal('innerWidth',width);vi.stubGlobal('innerHeight',height);window.dispatchEvent(new Event('resize'));});
    expect(screen.getAllByRole('region',{name:'Saved replay'})).toEqual([replay]);
    expect(screen.getByLabelText('CybORG network graph')).toBe(map);
    expect(Boolean(replay.compareDocumentPosition(map)&Node.DOCUMENT_POSITION_FOLLOWING)).toBe(width>900&&height<=800);
    expect(events.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(events);
    expect(summary.closest('details')!.open).toBe(true);
    expect(within(usage).getByText('TEAM ACCOUNTED TOKENS')).toBeTruthy();
    expect(within(usage).getByText('900')).toBeTruthy();
  }
  fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
  expect(within(usage).getByText('OWN ACCOUNTED TOKENS')).toBeTruthy();
  expect(within(usage).getByText('120')).toBeTruthy();
  expect(within(usage).queryByText('900')).toBeNull();
  expect(within(usage).queryByText('330')).toBeNull();
});

test('a cold saved link downloads one frame and does not poll every idle second',async()=>{
  await mount();
  expect(frameRequests).toBe(1);
  const reads=()=>vi.mocked(fetch).mock.calls.filter(([url])=>String(url).startsWith('/api/runs?')).length;
  const initial=reads();
  await act(async()=>{await vi.advanceTimersByTimeAsync(5000);});
  expect(reads()).toBe(initial);
  expect(frameRequests).toBe(1);
  await act(async()=>{window.dispatchEvent(new Event('focus'));});
  expect(reads()).toBe(initial+1);
});
