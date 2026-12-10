import { StrictMode, act } from 'react';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type cytoscape from 'cytoscape';
import App from '../src/App';
import type { Frame } from '../src/types';
import { createWorkbenchFixture, TEST_RUN_ID, OWN_HOST, PEER_HOST, PEER_EVIDENCE, TRUTH_ONLY } from './fixtures/workbench.mock';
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
async function tick(n:number){await act(async()=>{fireEvent.change(screen.getByRole('slider',{name:'Replay tick'}),{target:{value:String(n)}});});return pending.at(-1)!;}
async function finish(p:Pending,tick=p.tick,canary='',status=200){
  const frame:Frame=structuredClone(fixture.frame);frame.tick=tick;if(canary)frame.actions[0].proposal.rationale=canary;
  await act(async()=>{p.finish(response(status===200?frame:{detail:canary},status));});
}
function chooseHost(host:string){const picker=screen.getByRole('combobox',{name:'Inspect node'});const option=Array.from(picker.querySelectorAll('option')).find(o=>o.textContent?.includes(host))!;fireEvent.change(picker,{target:{value:option.value}});}


test('Inspector worker navigation and citations preserve Organization camera, graph selection, Context Bar and URL',async()=>{
  await mount();fireEvent.click(screen.getByRole('button',{name:/^Organization$/}));
  chooseHost('Agent 1');
  const core=renderer.cores.at(-1)!;act(()=>{core.zoom(.7);core.pan({x:19,y:27});});const instances=renderer.cores.length;
  const before=window.location.search;
  fireEvent.click(screen.getByRole('button',{name:/^Open actions for Red_0/}));
  expect(renderer.cores.length).toBe(instances);expect(core.zoom()).toBeCloseTo(.7);expect(core.pan()).toEqual({x:19,y:27});expect(window.location.search).toBe(before);expect(context().textContent).toContain('Agent 1');
  expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(1);
  fireEvent.click(screen.getByRole('button',{name:/^Open available evidence for Red_0/}));expect(screen.getByRole('tab',{name:'Evidence'}).getAttribute('aria-selected')).toBe('true');expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(2);
  expect(core.pan()).toEqual({x:19,y:27});expect(renderer.cores.length).toBe(instances);
  fireEvent.click(screen.getByRole('button',{name:'Clear selected entity'}));expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(0);
});

test('host selection never gets record links; scope/tick requests clear navigation and delayed old frames cannot restore it',async()=>{
  await mount();chooseHost(OWN_HOST);
  expect(screen.getByText(/Selection does not infer a link to an action, actor or evidence record/)).toBeTruthy();expect(screen.queryByRole('navigation',{name:/Available records for/})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:/^Organization$/}));chooseHost('Agent 1');
  fireEvent.click(screen.getByRole('button',{name:/^Open actions for Red_0/}));
  fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
  expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(0);expect(screen.queryByRole('navigation',{name:/Available records for/})).toBeNull();
  chooseHost('Agent 1');fireEvent.click(screen.getByRole('button',{name:/^Open available evidence for Red_0/}));
  defer=true;const old=await tick(1);const latest=await tick(2);expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(0);expect(screen.getByRole('button',{name:/^Open available evidence/})).toBeTruthy();
  await finish(latest);await finish(old,1,'OBSOLETE_NAVIGATION');expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(0);expect(context().textContent).toContain('Viewing step 2');expect(document.body.textContent).not.toContain('OBSOLETE_NAVIGATION');expect(document.body.textContent).not.toContain(PEER_EVIDENCE);
});


test('Story focus stays in Network and record navigation preserves the camera and explicit mode',async()=>{
  await mount();
  const story=screen.getByRole('region',{name:'Simulation overview'});
  fireEvent.click(within(story).getByRole('button',{name:/^Agent 1 /}));
  expect(context().textContent).toContain('Selected Agent 1');
  expect(screen.getByRole('navigation',{name:'Available records for Red_0'})).toBeTruthy();
  const graph=renderer.cores.at(-1)!,instances=renderer.cores.length;
  expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');expect(graph.getElementById(OWN_HOST).length).toBe(1);
  act(()=>{graph.zoom(.7);graph.pan({x:30,y:40});});
  fireEvent.click(screen.getByRole('button',{name:/^Open actions for Red_0/}));
  expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(1);
  expect(renderer.cores.length).toBe(instances);expect(graph.destroyed()).toBe(false);expect(graph.zoom()).toBeCloseTo(.7);expect(graph.pan()).toEqual({x:30,y:40});
  fireEvent.click(screen.getByRole('button',{name:'Organization'}));
  expect(renderer.cores.at(-1)!.getElementById('Red_0').selected()).toBe(true);
  fireEvent.click(screen.getByRole('button',{name:'Network'}));
  expect(context().textContent).toContain('Selected Agent 1');
  expect(document.querySelectorAll('[data-record-highlight="true"]')).toHaveLength(0);
});
