import {act} from 'react';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import type cytoscape from 'cytoscape';
import App from '../src/App';
import ReplayStrip from '../src/laboratory/ReplayStrip';
import {actionOutcome,stepLabels,visibleActionTarget} from '../src/laboratory/presentation';
import {createWorkbenchFixture,TEST_RUN_ID,OBSERVED_HOST,PEER_HOST,PEER_EVIDENCE} from './fixtures/workbench.mock';
import type {Action,Frame} from '../src/types';

const renderer=vi.hoisted(()=>({cores:[] as cytoscape.Core[]}));
vi.mock('cytoscape',async importOriginal=>{const original=await importOriginal<{default:typeof cytoscape}>();return {default:(options:cytoscape.CytoscapeOptions)=>{const core=original.default({...options,container:undefined,headless:true,styleEnabled:true});renderer.cores.push(core);return core;}};});
afterEach(async()=>{cleanup();if(vi.isFakeTimers())await vi.runOnlyPendingTimersAsync();for(const core of renderer.cores)expect(core.destroyed()).toBe(true);renderer.cores=[];vi.useRealTimers();vi.restoreAllMocks();vi.unstubAllGlobals();window.history.replaceState(null,'','/');});

const proposal=(actor='Red_0',target=OBSERVED_HOST):Action=>({actor,proposal:{action:'Probe',target,basis_evidence_ids:['R4-EXACT','r4-exact'],rationale:'FULL SAVED R4 RATIONALE'},valid:true,rejection:null,outcome:'UNKNOWN',native_action:'R4 NATIVE'});
function fixture(){const source=createWorkbenchFixture();const frame:Frame=structuredClone(source.frame);const f={...source,frame};f.frame.actions=[proposal(),proposal('Red_1',PEER_HOST)];const record=f.frame.private_views.Red_0.research_evidence![0];f.frame.private_views.Red_0.research_evidence=[{...record,evidence_id:'R4-EXACT',kind:'connectivity'},{...record,evidence_id:'R4-EXACT',kind:'local_note',text:'SECOND R4 MATCH'}];return f;}
async function mount(view='truth',configure?:(f:ReturnType<typeof fixture>)=>void){
 const f=fixture();configure?.(f);const calls:{path:string;method:string}[]=[];
 vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);vi.spyOn(window,'scrollTo').mockImplementation(()=>{});window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}&view=${view}`);
 vi.stubGlobal('fetch',vi.fn<typeof fetch>(async(input,init)=>{const url=new URL(String(input),window.location.origin),method=init?.method??'GET';calls.push({path:url.pathname,method});
   if(url.pathname==='/api/runs')return new Response(JSON.stringify([f.run]));
   if(url.pathname==='/api/capabilities')return new Response(JSON.stringify(f.capabilities));
   if(url.pathname.endsWith('/frame'))return new Response(JSON.stringify({...f.frame,tick:url.searchParams.has('tick')?Number(url.searchParams.get('tick')):4}));
   if(url.pathname==='/api/configs/validate'&&method==='POST')return new Response(String(init?.body));
   throw Error('No execution permitted: '+method+' '+url.pathname);
 }));await act(async()=>{render(<App/>);await vi.advanceTimersByTimeAsync(250);});return {f,calls};
}

test('R4 uses one agent rail map Case File subtree and five tabs; Inspector navigation retains the graph',async()=>{
 await mount();expect(document.querySelectorAll('.workbench-agents')).toHaveLength(1);expect(document.querySelectorAll('.workbench-map')).toHaveLength(1);expect(document.querySelectorAll('.workbench-casefile')).toHaveLength(1);
 expect(screen.getAllByRole('tab')).toHaveLength(5);expect(screen.getByRole('tab',{name:'Actions & decisions'}).getAttribute('aria-selected')).toBe('true');
 const story=screen.getByRole('region',{name:'Simulation overview'});fireEvent.click(within(story).getByRole('button',{name:/^Agent 1 /}));
 expect(screen.getByRole('tab',{name:'Actions & decisions'}).getAttribute('aria-selected')).toBe('true');expect(screen.getByRole('region',{name:'Selected entity'}).textContent).toContain('Agent 1');
 const core=renderer.cores.at(-1)!,instances=renderer.cores.length;act(()=>{core.zoom(.6);core.pan({x:42,y:27});});
 fireEvent.click(screen.getByRole('button',{name:/^Open actions for Red_0/}));expect(renderer.cores.length).toBe(instances);expect(core.pan()).toEqual({x:42,y:27});
 fireEvent.click(screen.getByRole('button',{name:'Full Inspector details'}));expect(screen.getByRole('tab',{name:'Inspector'}).getAttribute('aria-selected')).toBe('true');expect(renderer.cores.length).toBe(instances);
});

test('explicit action target, exact duplicate citation and clear do not change entity URL mode or camera',async()=>{
 const {calls}=await mount();const core=renderer.cores.at(-1)!,instances=renderer.cores.length;act(()=>{core.zoom(.8);core.pan({x:31,y:44});});const url=window.location.search,color=core.getElementById(OBSERVED_HOST).data('color');
 fireEvent.click(screen.getByRole('button',{name:/^Select action for Agent 1/}));expect(screen.getByRole('region',{name:'Selected action'}).textContent).toContain('Outcome unknown');expect(screen.getByLabelText('Recorded action target; access state unchanged')).toBeTruthy();
 expect(core.getElementById(OBSERVED_HOST).data('color')).toBe(color);expect(core.nodes(':selected')).toHaveLength(0);
 const citation=within(document.querySelector('[data-record-key="action-frame-0"]') as HTMLElement).getByRole('button',{name:'Open evidence R4-EXACT (2 available records)'});
 expect(within(citation).getByText('Evidence')).toBeTruthy();expect(within(citation).getByText(/2 matching records/)).toBeTruthy();
 expect(within(citation).getByText('Citation ID:',{exact:false})).toBeTruthy();expect(within(citation).getByText('R4-EXACT')).toBeTruthy();fireEvent.click(citation);
 expect(screen.getByRole('tab',{name:'Evidence'}).getAttribute('aria-selected')).toBe('true');expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(2);expect(screen.getByText('SECOND R4 MATCH')).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Clear record highlight'}));expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(0);expect(screen.getByLabelText('Recorded action target; access state unchanged')).toBeTruthy();
 expect(window.location.search).toBe(url);expect(core.pan()).toEqual({x:31,y:44});expect(core.zoom()).toBe(.8);expect(renderer.cores.length).toBe(instances);expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');
 expect(calls.filter(c=>c.method==='POST'&&c.path!=='/api/configs/validate')).toEqual([]);
});

test.each(['Red_0','Red_1'])('R4 retains private %s objectives records and action-ring isolation during lens changes',async actor=>{
 await mount(actor);expect(document.body.textContent).not.toContain(actor==='Red_0'?PEER_EVIDENCE:'SECOND R4 MATCH');
 expect(screen.getByRole('region',{name:'Simulation overview'}).querySelectorAll('.r4-agent-card')).toHaveLength(1);
 fireEvent.click(screen.getByRole('button',{name:new RegExp('^Select action for '+(actor==='Red_0'?'Agent 1':'Agent 2'))}));expect(screen.getByRole('region',{name:'Selected action'}).textContent).toContain(actor==='Red_0'?'Agent 1':'Agent 2');
 fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:actor==='Red_0'?'Red_1':'Red_0'}});
 expect(screen.queryByRole('region',{name:'Selected action'})).toBeNull();expect(screen.queryByLabelText('Recorded action target; access state unchanged')).toBeNull();expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(0);
});

test('replay clears action context and ring while preserving live-control safety',async()=>{
 const {calls}=await mount();fireEvent.click(screen.getByRole('button',{name:/^Select action for Agent 1/}));
 await act(async()=>{fireEvent.change(screen.getByRole('slider',{name:'Replay step'}),{target:{value:'1'}});});
 expect(screen.queryByRole('region',{name:'Selected action'})).toBeNull();expect(screen.queryByLabelText('Recorded action target; access state unchanged')).toBeNull();expect(screen.getByRole('region',{name:'Saved replay'}).textContent).toContain('Viewing step 1 of 4');
 expect(calls.filter(c=>c.method==='POST'&&c.path!=='/api/configs/validate')).toEqual([]);
});

test('the explicit target resolver uses known names or known IPs and never joins a hidden native hostname',()=>{
 const f=createWorkbenchFixture(),a=proposal();f.frame.private_views.Red_0.native.known.hostname=[];
 expect(visibleActionTarget(f.frame,'Red_0',a)).toBeNull();expect(visibleActionTarget(f.frame,'Red_0',proposal('Red_0','10.0.0.2'))).toBe(OBSERVED_HOST);
 expect(visibleActionTarget(f.frame,'Red_1',a)).toBeNull();expect(visibleActionTarget(f.frame,'Red_0',proposal('Red_0',PEER_HOST))).toBeNull();
 expect(visibleActionTarget(null,'truth',a)).toBeNull();expect(visibleActionTarget(f.frame,'truth',proposal('Red_0','missing'))).toBeNull();
});

test('compact result labels retain rejection unknown in-progress and unrecorded semantics',()=>{
 expect(actionOutcome({...proposal(),valid:false,outcome:'FALSE'})).toBe('Rejected · not executed');
 expect(actionOutcome({...proposal(),outcome:'FALSE'})).toBe('Executed · failed');expect(actionOutcome(proposal())).toBe('Outcome unknown');
 expect(actionOutcome({...proposal(),outcome:'IN_PROGRESS'})).toBe('In progress');expect(actionOutcome({...proposal(),outcome:''})).toBe('Outcome not recorded');
});

test('replay marks only current-frame records; labels and markers share 0–4 logical coordinates',()=>{
 const f=fixture(),seek=vi.fn(),records=vi.fn();const props={frame:f.frame,view:'Red_0',latest:4,requested:null,pending:false,playing:false,onSeek:seek,onToggle:vi.fn(),onPause:vi.fn(),onRecords:records};const app=render(<ReplayStrip {...props}/>);
 expect(screen.queryByRole('button',{name:/^Open \d+ available action records/})).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Recorded action markers'}));
 expect(screen.getAllByRole('button',{name:/^Open \d+ available action records/})).toHaveLength(1);
 for(let tick=0;tick<=4;tick++){app.rerender(<ReplayStrip {...props} frame={{...f.frame,tick}} requested={tick}/>);const number=screen.getByRole('button',{name:'View saved step '+tick});expect(number.style.left).toBe(tick*25+'%');const marker=screen.getByRole('button',{name:new RegExp('at step '+tick+'$')});expect(marker.style.left).toBe(number.style.left);fireEvent.click(number);expect(seek).toHaveBeenLastCalledWith(tick);}
 expect(stepLabels(180)).toHaveLength(7);expect(stepLabels(180)[0]).toBe(0);expect(stepLabels(180).at(-1)).toBe(180);
});

test('loading replay never labels an unaccepted requested frame as loaded',()=>{
 const f=fixture();render(<ReplayStrip frame={null} view="Red_0" latest={4} requested={1} pending playing={false} onSeek={vi.fn()} onPause={vi.fn()} onToggle={vi.fn()} onRecords={vi.fn()}/>);
 expect(screen.getByRole('status').textContent).toBe('Loading saved step 1…');expect(document.querySelector('.r4-current-step')).toBeNull();expect(screen.getByRole('slider').getAttribute('aria-valuetext')).toContain('not loaded');expect(screen.queryByRole('button',{name:/^Open .* records/})).toBeNull();
});

test('five-tab keyboard navigation retains manual activation and existing record tab indexes',async()=>{
 await mount();const actions=screen.getByRole('tab',{name:'Actions & decisions'}),inspector=screen.getByRole('tab',{name:'Inspector'});
 actions.focus();fireEvent.keyDown(actions,{key:'ArrowLeft'});expect(document.activeElement).toBe(inspector);expect(actions.getAttribute('aria-selected')).toBe('true');fireEvent.keyDown(inspector,{key:'Enter'});expect(inspector.getAttribute('aria-selected')).toBe('true');
 fireEvent.keyDown(inspector,{key:'End'});expect(document.activeElement).toBe(screen.getByRole('tab',{name:'Timeline'}));
});

test('agent focus follows all Case File tabs, preserves host selection separately and clears without changing the lens',async()=>{
 await mount('truth',f=>{
   const sample=f.frame.messages[0];
   f.frame.messages.push({...sample,id:'peer-only',sender:'Red_1',recipient:'Red_2',payload:{text:'PEER MESSAGE CANARY'}});
   f.frame.private_views.Red_1.research_evidence!.push({...f.frame.private_views.Red_1.research_evidence![0],response:'PEER TIMELINE CANARY'});
   f.frame.private_views.Red_0.research_evidence!.push({...f.frame.private_views.Red_0.research_evidence![0],response:'OWN TIMELINE CANARY'});
 });
 const story=screen.getByRole('region',{name:'Simulation overview'});
 const focus=(agent:number)=>fireEvent.click(within(story).getByRole('button',{name:new RegExp('^Agent '+agent+' ')}));
 const open=(name:string)=>fireEvent.click(screen.getByRole('tab',{name}));
 const panel=()=>screen.getByRole('tabpanel');
 focus(1);
 expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');
 expect(within(panel()).getByRole('button',{name:/^Select action for Agent 1/})).toBeTruthy();
 expect(within(panel()).queryByRole('button',{name:/^Select action for Agent 2/})).toBeNull();
 open('Messages');expect(panel().textContent).not.toContain('PEER MESSAGE CANARY');
 open('Evidence');expect(panel().textContent).not.toContain(PEER_EVIDENCE);
 open('Timeline');expect(panel().textContent).toContain('OWN TIMELINE CANARY');expect(panel().textContent).not.toContain('PEER TIMELINE CANARY');
 focus(2);expect(panel().textContent).toContain('PEER TIMELINE CANARY');expect(panel().textContent).not.toContain('OWN TIMELINE CANARY');
 open('Messages');expect(panel().textContent).toContain('PEER MESSAGE CANARY');
 fireEvent.click(screen.getByRole('button',{name:new RegExp('^Select '+OBSERVED_HOST+'.* on network$')}));
 expect(window.location.search).toContain('focus=Red_1');expect(window.location.search).toContain('selection='+OBSERVED_HOST);
 expect(screen.getByRole('tabpanel').textContent).toContain('Focused agent’s recorded sessions');
 fireEvent.click(screen.getByRole('button',{name:'Clear agent focus'}));
 expect(window.location.search).not.toContain('focus=');expect(window.location.search).toContain('selection='+OBSERVED_HOST);
 expect((screen.getByRole('combobox',{name:'Knowledge view'}) as HTMLSelectElement).value).toBe('truth');
 open('Actions & decisions');expect(within(panel()).getAllByRole('button',{name:/^Select action for Agent/})).toHaveLength(2);
});

test('four exact citations survive focus, show only linked records outside focus, and resolve to two in a private lens',async()=>{
 await mount('truth',f=>{
   const records=f.frame.private_views.Red_0.research_evidence!;
   f.frame.private_views.Red_1.research_evidence!.push(...records.map(r=>({...r,text:'LINKED PEER COPY'})));
 });
 fireEvent.click(within(screen.getByRole('region',{name:'Simulation overview'})).getByRole('button',{name:/^Agent 1 /}));
 fireEvent.click(screen.getByRole('button',{name:'Open evidence R4-EXACT (4 available records)'}));
 expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(4);
 expect(screen.getByText(/Outside agent focus. This exact citation/)).toBeTruthy();
 expect(document.body.textContent).not.toContain(PEER_EVIDENCE);
 fireEvent.click(screen.getByRole('button',{name:'Back to action'}));
 expect(screen.getByRole('tab',{name:'Actions & decisions'}).getAttribute('aria-selected')).toBe('true');
 fireEvent.change(screen.getByRole('combobox',{name:'Knowledge view'}),{target:{value:'Red_0'}});
 fireEvent.click(screen.getByRole('button',{name:'Open evidence R4-EXACT (2 available records)'}));
 expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(2);
 expect(document.body.textContent).not.toContain('LINKED PEER COPY');
 fireEvent.click(screen.getByRole('button',{name:'Clear record highlight'}));
 expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(0);
});

test('focused access changes only the display, not the lens, graph instance or recorded team metrics',async()=>{
 await mount();
 const core=renderer.cores.at(-1)!,instances=renderer.cores.length;
 const button=within(screen.getByRole('region',{name:'Simulation overview'})).getByRole('button',{name:/^Agent 1 /});
 const summary=screen.getByRole('region',{name:'Saved step operational summary'}).textContent;
 expect(core.getElementById(OBSERVED_HOST).data('color')).toBe('#a74327');
 fireEvent.click(button);
 expect(renderer.cores).toHaveLength(instances);
 expect(core.getElementById(OBSERVED_HOST).data('color')).toBe('#becbc8');
 expect(screen.getByLabelText('Recorded action target; access state unchanged')).toBeTruthy();
 expect(screen.getByRole('region',{name:'Saved step operational summary'}).textContent).toBe(summary);
 fireEvent.click(screen.getByRole('button',{name:'Clear agent focus'}));
 expect(core.getElementById(OBSERVED_HOST).data('color')).toBe('#a74327');
});

test('message detail displays recorded fields before raw JSON and preserves the exact message across tab changes',async()=>{
 const {f}=await mount('truth',fixture=>{
   fixture.frame.messages=[{...fixture.frame.messages[0],id:'recorded-shape',kind:'status_report',bytes:0,payload:{text:'A saved research note',unknown_items:[{verified:false,count:0,missing:null}]}}];
 });
 fireEvent.click(screen.getByRole('tab',{name:'Messages'}));
 const opener=document.querySelector<HTMLDetailsElement>('details.r4-message-card')!;
 await act(async()=>{opener.open=true;fireEvent(opener,new Event('toggle'));});
 const panel=screen.getByRole('tabpanel');
 expect(within(panel).getByRole('heading',{name:'Recorded content'})).toBeTruthy();
 expect(within(panel).getByText('false',{exact:true})).toBeTruthy();
 const raw=within(panel).getByText('Raw JSON · original message record').parentElement!;
 expect(raw.hasAttribute('open')).toBe(false);
 expect(JSON.parse(raw.querySelector('pre')!.textContent!)).toEqual(f.frame.messages[0]);
 fireEvent.click(screen.getByRole('tab',{name:'Timeline'}));fireEvent.click(screen.getByRole('tab',{name:'Messages'}));
 expect(within(screen.getByRole('tabpanel')).getByRole('heading',{name:'Recorded content'})).toBeTruthy();
});
