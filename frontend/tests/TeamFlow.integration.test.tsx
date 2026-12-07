import {act} from 'react';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,beforeEach,expect,test,vi} from 'vitest';
import App from '../src/App';
import {createWorkbenchFixture,TEST_RUN_ID} from './fixtures/workbench.mock';
import type {Frame,Run} from '../src/types';
vi.mock('../src/Network',()=>({default:()=> <div aria-label="Test map boundary"/>}));
let fixture:Omit<ReturnType<typeof createWorkbenchFixture>,'frame'>&{frame:Frame},runs:Run[],posts:{path:string;body:unknown}[],deletes:string[],unexpected:string[];
let delayedRuns:((r:Response)=>void)[],holdRuns:boolean;
const B='b'.repeat(32);const reply=(data:unknown)=>new Response(JSON.stringify(data));
beforeEach(()=>{
 fixture=createWorkbenchFixture();runs=[{...fixture.run,name:'NORMAL',checkpoint_tick:3,status:'paused'}, {...fixture.run,id:B,name:'EXPERIMENT ONLY',batch_id:'batch-test'}];posts=[];deletes=[];unexpected=[];delayedRuns=[];holdRuns=false;
 vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
 Object.defineProperty(HTMLDialogElement.prototype,'showModal',{configurable:true,value:function(this:HTMLDialogElement){this.open=true;}});
 Object.defineProperty(HTMLDialogElement.prototype,'close',{configurable:true,value:function(this:HTMLDialogElement){this.open=false;this.dispatchEvent(new Event('close'));}});
 window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}`);
 vi.stubGlobal('fetch',vi.fn<typeof fetch>(async(input,init)=>{
  const u=new URL(String(input),window.location.origin),method=init?.method??'GET';
  if(method==='GET'&&u.pathname==='/api/runs')return holdRuns?new Promise<Response>(finish=>delayedRuns.push(finish)):reply(runs);
  if(method==='GET'&&u.pathname==='/api/capabilities')return reply(fixture.capabilities);
  if(method==='POST'&&u.pathname==='/api/configs/validate')return reply(JSON.parse(String(init?.body)));
  if(method==='GET'&&u.pathname.endsWith('/frame'))return reply({...fixture.frame,tick:Number(u.searchParams.get('tick')??4)});
  if(method==='POST'&&u.pathname===`/api/runs/${TEST_RUN_ID}/resume`){posts.push({path:u.pathname+u.search,body:undefined});const branch={...runs[0],id:'c'.repeat(32),name:'RESUMED',parent_run_id:TEST_RUN_ID,parent_tick:2,tick:2};runs=[branch,...runs];return reply(branch);}
  if(method==='POST'&&u.pathname===`/api/runs/${TEST_RUN_ID}/step`){posts.push({path:u.pathname,body:JSON.parse(String(init?.body))});runs=runs.map(r=>r.id===TEST_RUN_ID?{...r,tick:r.tick+1}:r);return reply(runs[0]);}
  if(method==='DELETE'&&u.pathname===`/api/runs/${TEST_RUN_ID}`){deletes.push(u.pathname);runs=runs.filter(r=>r.id!==TEST_RUN_ID);return reply({deleted:true});}
  unexpected.push(method+' '+u.pathname+u.search);throw Error('Unexpected test request; no engine/provider is available');
 }));
});
afterEach(async()=>{cleanup();await vi.runOnlyPendingTimersAsync();expect(unexpected).toEqual([]);vi.clearAllTimers();vi.useRealTimers();vi.unstubAllGlobals();vi.restoreAllMocks();window.history.replaceState(null,'','/');});
async function mount(){await act(async()=>{render(<App/>);await vi.advanceTimersByTimeAsync(250);});}
async function click(name:string|RegExp){await act(async()=>{fireEvent.click(screen.getByRole('button',{name}));});}

test('checkpoint resume remains a separate branch operation; replay never invokes execution',async()=>{
 await mount();expect((screen.getByRole('button',{name:'Resume from step 3'})as HTMLButtonElement).disabled).toBe(false);
 await act(async()=>fireEvent.change(screen.getByRole('slider',{name:'Replay tick'}),{target:{value:'1'}}));
 await act(async()=>fireEvent.change(screen.getByRole('slider',{name:'Replay tick'}),{target:{value:'4'}}));
 expect((screen.getByRole('button',{name:'Resume from step 4'})as HTMLButtonElement).disabled).toBe(true);
 await act(async()=>fireEvent.change(screen.getByRole('slider',{name:'Replay tick'}),{target:{value:'2'}}));expect(posts).toEqual([]);
 await click('Resume from step 2');expect(posts).toEqual([{path:`/api/runs/${TEST_RUN_ID}/resume?tick=2`,body:undefined}]);
 expect(window.location.search).toContain('run='+'c'.repeat(32));expect(screen.getByRole('heading',{level:1}).textContent).toBe('RESUMED');
});

test('normal history excludes experiment environments; export and local deletion retain stale-poll protection',async()=>{
 await mount();await click(/^Run history/);expect(screen.queryByText('EXPERIMENT ONLY')).toBeNull();
 fireEvent.click(screen.getByLabelText('More actions for NORMAL'));
 expect(screen.getByRole('link',{name:'Download full history'}).getAttribute('href')).toBe(`/api/runs/${TEST_RUN_ID}/export`);
 holdRuns=true;const oldRuns=structuredClone(runs);await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});const stale=delayedRuns.at(-1)!;
 await click(/Delete run/);await click('Delete environment');expect(deletes).toEqual([`/api/runs/${TEST_RUN_ID}`]);
 await act(async()=>{stale(reply(oldRuns));});expect(screen.queryByText('NORMAL')).toBeNull();expect(window.location.search).not.toContain('run=');
 expect(screen.getByRole('status').textContent).toContain('local trash');
});

test('research manual candidates keep pending/running gates and existing override payload',async()=>{
 runs[0]={...runs[0],purpose:'exploration'};
 const candidate={action:'Sleep',session:0,rationale:'SYNTHETIC manual candidate'};fixture.frame.private_views.Red_0.eligible_candidates=[candidate];
 fixture.frame.private_views.Red_0.native.pending_action={proposal:candidate,remaining_ticks:1,duration:2,started_tick:3};
 await mount();await click('Advanced details');expect((screen.getByRole('button',{name:'Apply & step'})as HTMLButtonElement).disabled).toBe(true);
 fireEvent.change(screen.getByRole('combobox',{name:'Simulated action candidate'}),{target:{value:JSON.stringify(candidate)}});
 expect((screen.getByRole('button',{name:'Apply & step'})as HTMLButtonElement).disabled).toBe(true);
 fixture.frame.private_views.Red_0.native.pending_action=null;await click('Latest');await click('Apply & step');
 expect(posts.at(-1)).toEqual({path:`/api/runs/${TEST_RUN_ID}/step`,body:{overrides:{Red_0:candidate}}});
});

test('legacy manual controls retain observed targets, source session zero and exact override payload',async()=>{
 runs[0]={...runs[0],purpose:'exploration'};fixture.frame.engine_profile='enterprise_legacy';
 await mount();await click('Advanced details');expect(screen.queryByRole('combobox',{name:'Simulated action candidate'})).toBeNull();
 fireEvent.change(screen.getByRole('combobox',{name:'Manual action'}),{target:{value:'Sleep'}});await click('Apply & step');
 expect(posts.at(-1)).toEqual({path:`/api/runs/${TEST_RUN_ID}/step`,body:{overrides:{Red_0:{action:'Sleep',session:0,target:null,rationale:'Researcher manual intervention'}}}});
});


test('a poll begun before an explicit step cannot rewind the accepted run/frame metadata',async()=>{
 await mount();holdRuns=true;const oldRuns=structuredClone(runs);
 await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});const stale=delayedRuns.at(-1)!;
 await click('Step');expect(screen.getByRole('region',{name:'Investigation context'}).textContent).toContain('Loaded tick t4');
 // Mock frame endpoint here is fixed at t4; the actual requested latest run tick is t5.
 expect((screen.getByRole('slider',{name:'Replay tick'})as HTMLInputElement).max).toBe('5');
 await act(async()=>{stale(reply(oldRuns));});expect((screen.getByRole('slider',{name:'Replay tick'})as HTMLInputElement).max).toBe('5');
 expect(posts).toHaveLength(1);
});


test('F-SA-01 a failed poll from before deletion cannot mark the current service disconnected',async()=>{
 await mount();await click(/^Run history/);fireEvent.click(screen.getByLabelText('More actions for NORMAL'));
 holdRuns=true;await act(async()=>{await vi.advanceTimersByTimeAsync(1000);});const obsolete=delayedRuns.at(-1)!;
 await click(/Delete run/);await click('Delete environment');
 await act(async()=>{obsolete(new Response(JSON.stringify({detail:'SYNTHETIC old revision failure'}),{status:500}));});
 expect(screen.queryByText('NORMAL')).toBeNull();expect(screen.getByText('Connected locally')).toBeTruthy();
 expect(screen.queryByText(/Service connection lost/)).toBeNull();expect(window.location.search).not.toContain('run=');
});
