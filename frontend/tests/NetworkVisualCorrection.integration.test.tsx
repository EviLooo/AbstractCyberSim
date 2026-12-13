import {act,useState} from 'react';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,test,vi} from 'vitest';
import type cytoscape from 'cytoscape';
import Network from '../src/Network';
import WorkbenchLayout from '../src/laboratory/WorkbenchLayout';
import RunOverview from '../src/RunOverview';
import InvestigationPanel from '../src/InvestigationPanel';
import ReplayStrip from '../src/laboratory/ReplayStrip';
import {networkLayout,organizationPositions,overviewLayout,topologyPositions} from '../src/laboratory/networkLayout';
import {zoneRelations} from '../src/laboratory/networkContext';
import {resolveHostReference} from '../src/laboratory/nodeLabels';
import {stepLabels,actionTargetLabel} from '../src/laboratory/presentation';
import {createWorkbenchFixture,OBSERVED_HOST} from './fixtures/workbench.mock';
import type {Action,Frame,Run} from '../src/types';

const model=vi.hoisted(()=>({cores:[] as cytoscape.Core[]}));
vi.mock('cytoscape',async original=>{
  const actual=await original<{default:typeof cytoscape}>();
  return {default:(options:cytoscape.CytoscapeOptions)=>{
    const core=actual.default({...options,container:undefined,headless:true,styleEnabled:true});
    vi.spyOn(core,'fit');model.cores.push(core);return core;
  }};
});
beforeEach(()=>{model.cores.length=0;vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);});
afterEach(()=>{cleanup();for(const core of model.cores)expect(core.destroyed()).toBe(true);vi.restoreAllMocks();vi.unstubAllGlobals();});
const current=()=>model.cores.at(-1)!;
const proposal=(actor:string,target:string,outcome:string,valid=true):Action=>({actor,proposal:{action:'InspectArtifacts',target},valid,rejection:valid?null:'SYNTHETIC rejection',outcome,native_action:'SYNTHETIC'});
function Harness(props:{frame:Frame;run:Run;view?:string}){const[selected,setSelected]=useState<string|null>(null);return <Network {...props} view={props.view??'truth'} mode="network" selected={selected} onSelect={setSelected}/>;}
function topology(zones:number,hosts=5){
  const fixture=createWorkbenchFixture(),frame=structuredClone(fixture.frame),template=frame.truth.hosts[0];
  frame.truth.subnets=Array.from({length:zones},(_,z)=>({id:`SYNTHETIC-zone-${z}`,cidr:`10.${z}.0.0/24`}));
  frame.truth.hosts=frame.truth.subnets.flatMap((zone,z)=>Array.from({length:hosts},(_,i)=>({...template,id:`SYNTHETIC-${z}-${i}`,subnet:zone.id,target:false,sessions:[],interfaces:[{'IP Address':`10.${z}.0.${i+1}`}]})));
  frame.truth.edges=[];return {...fixture,frame};
}
test.each([3,4,6,9,12])('%s-zone presentation accounts for every scoped host without collisions',count=>{
  const fixture=topology(count),zones=fixture.frame.truth.subnets.map(z=>({id:z.id,label:z.id}));
  const result=networkLayout(fixture.frame.truth.hosts,zones,{width:750,height:500});
  expect(result.positions.size).toBe(count*5);
  const values=[...result.positions.values()];
  expect(new Set(values.map(p=>`${p.x}:${p.y}`)).size).toBe(values.length);
  for(const p of values){expect(Number.isFinite(p.x)&&Number.isFinite(p.y)).toBe(true);expect(p.x).toBeGreaterThanOrEqual(0);expect(p.y).toBeGreaterThanOrEqual(0);}
  expect(result.cells).toHaveLength(count);
  for(const cell of result.cells){
    for(const peer of result.cells.filter(s=>s.id!==cell.id))expect(cell.x>=peer.x+peer.width||peer.x>=cell.x+cell.width||cell.y>=peer.y+peer.height||peer.y>=cell.y+cell.height).toBe(true);
  }
});
test('dense overview uses scoped zone nodes; expanded and detail views retain real devices and links',()=>{
  const fixture=topology(9);
  fixture.frame.truth.hosts[10].router=true;
  fixture.frame.truth.edges=[{id:'internal',source:'SYNTHETIC-2-0',target:'SYNTHETIC-2-1'},{id:'cross',source:'SYNTHETIC-2-0',target:'SYNTHETIC-7-0'}];
  render(<Harness {...fixture}/>);
  expect(screen.getAllByRole('button',{name:/^Open zone /})).toHaveLength(9);
  expect(current().nodes('.aggregate-zone')).toHaveLength(9);
  expect(current().edges().map(edge=>[edge.source().data('zoneId'),edge.target().data('zoneId'),edge.data('count')])).toEqual([['SYNTHETIC-zone-2','SYNTHETIC-zone-7',1]]);
  fireEvent.click(screen.getByRole('button',{name:'Devices'}));
  expect(current().nodes().filter(n=>!n.isParent())).toHaveLength(45);
  expect(current().edges().map(edge=>edge.id())).toEqual(['internal','cross']);
  expect(current().nodes('.router').map(node=>node.id())).toEqual(['SYNTHETIC-2-0']);
  fireEvent.click(screen.getByRole('button',{name:'Topology'}));
  fireEvent.click(screen.getAllByRole('button',{name:/^Open zone /})[2]);
  expect(screen.queryByRole('button',{name:'Devices'})).toBeNull();
  expect(screen.getByRole('button',{name:'All 9 available zones'})).toBeTruthy();
  expect(current().nodes().filter(n=>!n.isParent())).toHaveLength(5);
  expect(current().edges().map(edge=>edge.id())).toEqual(['internal']);
  fireEvent.click(screen.getByRole('button',{name:'All 9 available zones'}));
  expect(screen.getAllByRole('button',{name:/^Open zone /})).toHaveLength(9);
});
test('changing lens clears zone focus and never carries peer hosts or hidden identities into the new model',()=>{
  const fixture=topology(9),app=render(<Harness {...fixture}/>);
  fireEvent.click(screen.getAllByRole('button',{name:/^Open zone /})[0]);
  app.rerender(<Harness {...fixture} view="Red_0"/>);
  expect(screen.queryByRole('button',{name:'All 9 available zones'})).toBeNull();
  expect(current().nodes('.aggregate-zone')).toHaveLength(0);
  expect(document.body.textContent).not.toContain('SYNTHETIC-zone-8');
  expect(current().getElementById('SYNTHETIC-8-0').length).toBe(0);
});
test('topology geometry follows actual links, keeps disconnected zones and does not use inventory order as a grid',()=>{
  const zones=['branch-a','leaf-a','branch-b','leaf-b','hub','isolated'].map(id=>({id,label:id}));
  const links=[{source:'hub',target:'branch-a'},{source:'hub',target:'branch-b'},{source:'branch-a',target:'leaf-a'},{source:'branch-b',target:'leaf-b'}];
  const layout=topologyPositions(zones,links,{width:590,height:290});
  expect(layout.size).toBe(zones.length);
  expect(layout.get('hub')!.x).toBeLessThan(layout.get('branch-a')!.x);
  expect(layout.get('branch-a')!.x).toBeLessThan(layout.get('leaf-a')!.x);
  expect(layout.get('leaf-a')!.y).toBe(layout.get('branch-a')!.y);
  expect(layout.get('isolated')!.y).toBeGreaterThan(layout.get('leaf-b')!.y);
  expect(topologyPositions(zones,links,{width:590,height:290})).toEqual(layout);
});
test('overview reports the permitted counts, direction and caveats of recorded links only',()=>{
  const map={zones:[{id:'a',label:'A'},{id:'b',label:'B'}],hosts:[{id:'h1',subnet:'a'},{id:'h2',subnet:'b'}].map(host=>({...host,label:host.id,router:false,target:false,color:'#becbc8'})),edges:[
    {id:'test-1',source:'h1',target:'h2',failed:true,stale:true},
    {id:'test-2',source:'h2',target:'h1',reported:true},
    {id:'test-1',source:'h1',target:'h2',failed:true,stale:true},
    {id:'invalid',source:'h2',target:'hidden'},
  ]};
  expect(zoneRelations(map,true)).toEqual([
    {source:'a',target:'b',count:1,failed:1,reported:0,stale:1},
    {source:'b',target:'a',count:1,failed:0,reported:1,stale:0},
  ]);
  expect(zoneRelations(map,false)).toEqual([{source:'a',target:'b',count:2,failed:1,reported:1,stale:1}]);
});
test('changing topology detail or organization restores the corresponding camera after a saved step',()=>{
  const fixture=topology(9),select=vi.fn();
  const app=render(<Network {...fixture} view="truth" mode="network" onSelect={select}/>);
  act(()=>{current().zoom(.86);current().pan({x:41,y:24});});
  const overviewPosition={...current().getElementById('zone-SYNTHETIC-zone-0').position()};
  fireEvent.click(screen.getByRole('button',{name:'Devices'}));
  act(()=>{current().zoom(.72);current().pan({x:27,y:38});});
  fireEvent.click(screen.getByRole('button',{name:'Topology'}));
  expect(current().zoom()).toBe(.86);expect(current().pan()).toEqual({x:41,y:24});
  fireEvent.click(screen.getAllByRole('button',{name:/^Open zone /})[0]);
  fireEvent.click(screen.getByRole('button',{name:'All 9 available zones'}));
  expect(current().getElementById('zone-SYNTHETIC-zone-0').position()).toEqual(overviewPosition);
  app.rerender(<Network {...fixture} view="truth" mode="team" onSelect={select}/>);
  app.rerender(<Network {...fixture} frame={{...fixture.frame,tick:3}} view="truth" mode="network" onSelect={select}/>);
  expect(current().zoom()).toBe(.86);expect(current().pan()).toEqual({x:41,y:24});
  fireEvent.click(screen.getByRole('button',{name:'Devices'}));
  expect(current().zoom()).toBe(.72);expect(current().pan()).toEqual({x:27,y:38});
  expect(select).not.toHaveBeenCalled();
});
test('overview distinguishes the scoped recorded target from agents’ session counts',()=>{
  const fixture=topology(9),onSelect=vi.fn();
  fixture.frame.truth.hosts[0].sessions=[{id:0,agent:'Red_0',username:'fixture',privileged:false}];
  fixture.frame.truth.hosts[7].sessions=[{id:1,agent:'Red_1',username:'fixture',privileged:true}];
  const app=render(<Network {...fixture} view="truth" mode="network" focus="Red_0" actionTarget="SYNTHETIC-2-0" onSelect={onSelect}/>);
  expect(screen.getByRole('button',{name:/zone-0.*5 available hosts, 1 basic access/i})).toBeTruthy();
  expect(screen.getByRole('button',{name:/zone-2.*5 available hosts, recorded proposal target/i})).toBeTruthy();
  expect(screen.queryByRole('button',{name:/1 administrator access/})).toBeNull();
  const core=current();
  app.rerender(<Network {...fixture} view="truth" mode="network" focus="Red_1" onSelect={onSelect}/>);
  expect(current()).toBe(core);
  expect(screen.queryByRole('button',{name:/recorded proposal target/})).toBeNull();
  expect(screen.getByRole('button',{name:/zone-1.*5 available hosts, 1 administrator access/i})).toBeTruthy();
  expect(screen.queryByRole('button',{name:/1 basic access/})).toBeNull();
});
test('adjacent replay updates recorded zone proposals and access differences without moving the graph',()=>{
  const fixture=topology(9),onSelect=vi.fn(),first={...fixture.frame,tick:1,actions:[]};
  const app=render(<Network {...fixture} frame={first} view="truth" mode="network" onSelect={onSelect}/>);
  const core=current();act(()=>{core.zoom(.83);core.pan({x:38,y:56});});
  const positions=core.nodes().map(node=>({...node.position()}));
  const next=structuredClone(first) as Frame;next.tick=2;
  next.actions=[proposal('Red_0','SYNTHETIC-2-0','UNKNOWN',false),proposal('Red_0','SYNTHETIC-2-1','FALSE'),proposal('Red_0','SYNTHETIC-2-2','UNKNOWN'),proposal('Red_0','SYNTHETIC-2-3',''),proposal('Red_1','SYNTHETIC-3-0','TRUE')];
  next.truth.hosts[15].sessions=[{id:0,agent:'Red_1',username:'SYNTHETIC',privileged:false}];
  const show=(frame:Frame,view='truth')=>app.rerender(<Network {...fixture} frame={frame} view={view} mode="network" onSelect={onSelect}/>);
  show(next);
  const target=screen.getByRole('button',{name:/zone-2.*4 recorded proposals targeting this zone at this step/i});
  expect(target.getAttribute('aria-label')).toMatch(/Rejected · not executed.*Executed · failed.*Outcome unknown.*Outcome not recorded/);
  expect(target.getAttribute('aria-label')).not.toMatch(/basic access|administrator access/);
  expect(screen.getByRole('button',{name:/zone-3.*1 basic access.*Succeeded.*differs from viewed step 1/i})).toBeTruthy();
  expect(current()).toBe(core);expect(core.zoom()).toBe(.83);expect(core.pan()).toEqual({x:38,y:56});
  expect(core.nodes().map(node=>({...node.position()}))).toEqual(positions);
  show(first);
  expect(screen.queryByRole('button',{name:/recorded proposals targeting/})).toBeNull();
  expect(screen.getByRole('button',{name:/zone-3.*differs from viewed step 2/i})).toBeTruthy();
  // A non-adjacent seek and a subsequent scope change do not infer deltas.
  show({...next,tick:4});expect(screen.queryByRole('button',{name:/differs from viewed step/})).toBeNull();
  next.private_views.Red_0.native.known={hostname:['SYNTHETIC-2-0'],ip_address:['10.2.0.1'],subnet:['10.2.0.0/24']};
  show(next,'Red_0');fireEvent.click(screen.getByRole('button',{name:'Topology'}));
  expect(screen.getByRole('button',{name:/1 recorded proposal targeting.*Rejected/})).toBeTruthy();
  expect(screen.queryByRole('button',{name:/Succeeded|administrator access|differs from viewed step/})).toBeNull();
});

test('Devices updates recorded access in place and keeps a manually zoomed camera',()=>{
  const fixture=topology(3),onSelect=vi.fn(),first={...fixture.frame,tick:1};
  const app=render(<Network {...fixture} frame={first} view="truth" mode="network" onSelect={onSelect}/>);
  const core=current(),host=core.getElementById('SYNTHETIC-2-0'),position={...host.position()};
  expect(host.data('color')).toBe('#becbc8');
  act(()=>{core.zoom(.92);core.pan({x:25,y:19});});
  const next=structuredClone(first);next.tick=2;next.truth.hosts[10].sessions=[{id:0,agent:'Red_0',username:'SYNTHETIC',privileged:true}];
  app.rerender(<Network {...fixture} frame={next} view="truth" mode="network" onSelect={onSelect}/>);
  expect(current()).toBe(core);expect(host.data('color')).toBe('#a74327');expect(host.position()).toEqual(position);
  expect(core.zoom()).toBe(.92);expect(core.pan()).toEqual({x:25,y:19});
});

test.each([[4,true],[2,true],[4,false],[2,false]] as const)('%s-worker organization without a spoke covering an unrelated agent (hierarchy: %s)',(count,hierarchy)=>{
  const workers=Array.from({length:count},(_,i)=>`Red_${i}`);
  const points=organizationPositions(workers,hierarchy,{width:450,height:380});
  if(hierarchy)expect(points.get('Coordinator')!.y).toBeLessThan(points.get(workers[0])!.y);
  else expect(points.has('Coordinator')).toBe(false);
  const names=[...points.keys()];
  for(const source of names)for(const target of names.filter(to=>to!==source&&(!hierarchy||source==='Coordinator'||to==='Coordinator'))){
    const a=points.get(source)!,b=points.get(target)!,dx=b.x-a.x,dy=b.y-a.y;
    for(const [id,p] of points)if(id!==source&&id!==target){
      const t=Math.max(0,Math.min(1,((p.x-a.x)*dx+(p.y-a.y)*dy)/(dx*dx+dy*dy)));
      expect(Math.hypot(p.x-a.x-t*dx,p.y-a.y-t*dy)).toBeGreaterThan(40);
    }
  }
});

test('Organization uses current recorded action and delivery, not another agent’s activity or link count',()=>{
  const fixture=createWorkbenchFixture(),frame:Frame=structuredClone(fixture.frame),onSelect=vi.fn();
  frame.tick=2;frame.actions=[proposal('Red_0',OBSERVED_HOST,'FALSE'),{...proposal('Red_1',OBSERVED_HOST,'TRUE'),proposal:{action:'PRIVATE_PEER_ACTION'}}];
  frame.coordinator!.assignments.Red_0={action:'PRIVATE_SAVED_ASSIGNMENT'};
  const shared=structuredClone(frame.messages[0]);shared.resolved_tick=1;frame.messages[0]=shared;
  const app=render(<Network frame={frame} run={fixture.run} view="truth" mode="team" onSelect={onSelect}/>);
  expect(current().getElementById('Coordinator-to-Red_1').hasClass('interrupted')).toBe(true);
  const actor=screen.getByRole('button',{name:'Inspect Agent 1'});
  expect(actor.getAttribute('title')).toContain('Executed · failed');
  expect(actor.getAttribute('title')).toContain('Saved coordinator assignment');
  expect(actor.getAttribute('title')).not.toContain('deliveries');
  expect(screen.getByRole('button',{name:'Inspect Agent 2'}).getAttribute('title')).toContain('3 deliveries involving this agent at this step');
  expect(screen.getByRole('img',{name:/Coordinator → Agent 1.*1 recorded deliveries/})).toBeTruthy();
  app.rerender(<Network frame={frame} run={fixture.run} view="Red_0" mode="team" onSelect={onSelect}/>);
  expect(screen.getByRole('button',{name:'Inspect Agent 2'}).hasAttribute('data-recorded-activity')).toBe(false);
  expect(screen.getByRole('button',{name:'Inspect Agent 1'}).getAttribute('title')).not.toContain('PRIVATE_SAVED_ASSIGNMENT');
  expect(screen.getByRole('img',{name:/Agent 2 → Coordinator.*Delivered count unavailable/})).toBeTruthy();
  expect(document.body.textContent).not.toContain('PRIVATE_PEER_ACTION');
});
test('settling dimensions refits before interaction; manual camera survives subsequent resize and replay',()=>{
  let width=520,height=400,notify=()=>{};
  vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockImplementation(()=>({x:0,y:0,width,height,top:0,left:0,right:width,bottom:height,toJSON(){return {};}}));
  vi.stubGlobal('ResizeObserver',class {constructor(callback:()=>void){notify=callback;}observe(){}disconnect(){}});
  const fixture=createWorkbenchFixture(),app=render(<Harness {...fixture}/>),first=current();
  expect(first.fit).toHaveBeenCalledTimes(1);
  act(()=>{width=750;height=500;notify();});expect(first.fit).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByRole('button',{name:'Zoom in'}));
  act(()=>{first.pan({x:51,y:62});width=800;notify();});
  const zoom=first.zoom(),pan={...first.pan()},positions=first.nodes().toArray().filter(n=>!n.isParent()).map(n=>({...n.position()}));
  expect(first.fit).toHaveBeenCalledTimes(2);
  app.rerender(<Harness {...fixture} frame={{...fixture.frame,tick:3}}/>);
  expect(current().zoom()).toBe(zoom);expect(current().pan()).toEqual(pan);
  expect(current().nodes().toArray().filter(n=>!n.isParent()).map(n=>({...n.position()}))).toEqual(positions);
});
test('workspace uses measured replay and control height rather than a fixed viewport subtraction',()=>{
  vi.stubGlobal('innerWidth',1440);vi.stubGlobal('innerHeight',1000);
  vi.stubGlobal('scrollY',0);
  let notify=()=>{};vi.stubGlobal('ResizeObserver',class {constructor(callback:()=>void){notify=callback;}observe(){}disconnect(){}});
  vi.stubGlobal('requestAnimationFrame',(callback:FrameRequestCallback)=>{callback(0);return 1;});vi.stubGlobal('cancelAnimationFrame',()=>{});
  vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockImplementation(function(this:HTMLElement){const height=this.classList.contains('graph')?480:760,top=210-window.scrollY;return {x:0,y:top,width:700,height,top,left:0,right:700,bottom:top+height,toJSON(){return {};}};});
  render(<div className="r4-laboratory"><WorkbenchLayout graph={<section className="network-panel"><div className="graph"/><div className="r4-replay"/></section>} inspector={<div/>} investigation={<div/>}/></div>);
  act(()=>notify());
  const root=document.querySelector<HTMLElement>('.workbench-layout')!;
  expect(root.style.getPropertyValue('--r4-map-height')).toBe('490px');
  expect(root.style.getPropertyValue('--r4-workspace-height')).toBe('770px');
  act(()=>{vi.stubGlobal('scrollY',80);notify();});
  expect(root.style.getPropertyValue('--r4-map-height')).toBe('490px');
  expect(root.style.getPropertyValue('--r4-workspace-height')).toBe('770px');
});
test('the accepted current step remains on a 100-step axis without fabricating event records',()=>{
  for(const tick of [0,1,2,3,4,50,99,100]){const labels=stepLabels(100,tick);expect(labels).toContain(tick);expect(labels.every(n=>n>=0&&n<=100)).toBe(true);expect(new Set(labels).size).toBe(labels.length);}
  expect(stepLabels(4,3)).toEqual([0,1,2,3,4]);
});
test('readable target labels preserve exact IPs and do not resolve an unavailable private hostname',()=>{
  const fixture=createWorkbenchFixture(),action:Action={actor:'Red_0',proposal:{action:'Probe',target:'10.0.41.194'},valid:true,rejection:null,outcome:'UNKNOWN',native_action:'SYNTHETIC'};
  action.proposal.target='10.0.41.194';expect(actionTargetLabel(fixture.frame,'truth',action)).toBe('10.0.41.194');
  action.proposal.target=OBSERVED_HOST;fixture.frame.private_views.Red_0.native.known.hostname=[];
  expect(actionTargetLabel(fixture.frame,'Red_0',action)).toBe(OBSERVED_HOST);
});
test('host resolution rejects ambiguous IPs and does not reverse-map a hidden private name',()=>{
  const {frame}=createWorkbenchFixture(),ref='10.0.0.2';
  expect(resolveHostReference(frame,'truth',OBSERVED_HOST.toLowerCase())).toBeNull();
  expect(resolveHostReference(frame,'truth',ref)?.label).toBe(`${OBSERVED_HOST} · Test Shared Zone · ${ref}`);
  frame.private_views.Red_0.native.known.hostname=[];
  expect(resolveHostReference(frame,'Red_0',OBSERVED_HOST)).toBeNull();
  expect(resolveHostReference(frame,'Red_0',ref)?.label).toBe(`${ref} · 10.0.0.0/24`);
  frame.truth.hosts[0].interfaces.push({'IP Address':ref});
  expect(resolveHostReference(frame,'truth',ref)).toBeNull();
  expect(resolveHostReference(frame,'Red_0',ref)).toBeNull();
});
test('four-worker rail retains canonical identities, only real coordinators and private objective isolation',()=>{
  const fixture=createWorkbenchFixture(),frame:Frame=structuredClone(fixture.frame);
  for(const actor of ['Red_2','Red_3'])frame.private_views[actor]={...structuredClone(frame.private_views.Red_0),actor};
  frame.objective_workers={Red_0:{objective_id:'SYNTHETIC-goal',status:'assigned',steps:0,note:'SYNTHETIC recorded assignment',objective:{goal:'SYNTHETIC PRIVATE RED0 OBJECTIVE',target:OBSERVED_HOST,scope:[],instructions:'SYNTHETIC instructions',max_steps:null}}};
  const select=vi.fn(),app=render(<RunOverview frame={frame} view="truth" onSelect={select} rail coordinator supportsWorkerObjectives/>);
  expect(screen.getAllByRole('button',{name:/^Agent \d /})).toHaveLength(4);
  expect(screen.getByRole('button',{name:/^Coordinator/})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/^Agent 3 /}));expect(select).toHaveBeenCalledWith('Red_2');
  app.rerender(<RunOverview frame={frame} view="truth" onSelect={select} rail coordinator={false}/>);
  expect(screen.queryByRole('button',{name:/^Coordinator/})).toBeNull();
  app.rerender(<RunOverview frame={frame} view="Red_2" onSelect={select} rail coordinator supportsWorkerObjectives/>);
  expect(screen.getAllByRole('button',{name:/^Agent \d /})).toHaveLength(1);
  expect(document.body.textContent).not.toContain('SYNTHETIC PRIVATE RED0 OBJECTIVE');
  expect(screen.queryByText('Agent goals · recorded objectives')).toBeNull();
  expect(document.body.textContent).not.toContain('Objective not recorded');
});
test('an intentionally opened empty Inspector exposes record shortcuts without removing the existing Inspector',()=>{
  const fixture=createWorkbenchFixture();
  render(<InvestigationPanel frame={fixture.frame} view="truth" runId={fixture.run.id} inspector={<aside aria-label="Original Inspector">Original Inspector</aside>}/>);
  fireEvent.click(screen.getByRole('tab',{name:'Inspector'}));
  expect(screen.getByRole('complementary',{name:'Original Inspector'})).toBeTruthy();
  const shortcut=screen.getByRole('navigation',{name:'Available investigation records'});
  fireEvent.click(shortcut.querySelectorAll('button')[2]);
  expect(screen.getByRole('tab',{name:'Evidence'}).getAttribute('aria-selected')).toBe('true');
});
test('100-step replay identifies the accepted frame and places only its authorized actual markers',()=>{
  const fixture=createWorkbenchFixture(),frame:Frame=structuredClone(fixture.frame);
  frame.actions=[{actor:'Red_0',proposal:{action:'Probe',target:OBSERVED_HOST},valid:true,rejection:null,outcome:'UNKNOWN',native_action:'SYNTHETIC'}];
  render(<ReplayStrip frame={frame} view="Red_0" latest={100} requested={4} pending={false} playing={false} onSeek={vi.fn()} onPause={vi.fn()} onToggle={vi.fn()} onRecords={vi.fn()}/>);
  expect(screen.getByRole('button',{name:'View saved step 4'}).getAttribute('aria-current')).toBe('step');
  expect(screen.getByRole('slider',{name:'Replay step'}).getAttribute('aria-valuetext')).toBe('Displayed step 4 of 100');
  fireEvent.click(screen.getByRole('button',{name:'Recorded action markers'}));
  const markers=screen.getAllByRole('button',{name:/^Open \d+ available action records/});
  expect(markers).toHaveLength(1);expect(markers[0].style.left).toBe('4%');
});

test('router-centered zone layouts require recorded links and retain the whole zone inventory',()=>{
  const hosts=[{id:'ROUTER',subnet:'z',router:true},...['n1','n2','n3','n4'].map(id=>({id,subnet:'z'}))];
  const zones=[{id:'z',label:'Recorded network zone'}],size={width:580,height:430};
  const linked=networkLayout(hosts,zones,size,[{source:'ROUTER',target:'n2'}]);
  const center=linked.cells[0];
  expect(linked.positions.get('ROUTER')).toEqual({x:center.x+center.width/2,y:center.y+center.height/2});
  expect(networkLayout(hosts,zones,size).positions.get('ROUTER')).not.toEqual(linked.positions.get('ROUTER'));
  expect([...linked.positions.keys()].sort()).toEqual(hosts.map(h=>h.id).sort());
});

test.each([440,524,720])('nine-zone labels fit without intersection in a %s px canvas',width=>{
  const zones=Array.from({length:9},(_,i)=>({id:String(i),label:'Synthetic zone '+i}));
  const links=zones.slice(1).map(({id})=>({source:'0',target:id}));
  const positions=overviewLayout(zones,links,{width,height:420});
  const points=[...positions.values()];
  expect(points).toHaveLength(9);
  for(const [i,p] of points.entries()){
    expect(p.x-59).toBeGreaterThanOrEqual(0);expect(p.x+59).toBeLessThanOrEqual(width);
    expect(p.y-14).toBeGreaterThanOrEqual(0);expect(p.y+44).toBeLessThanOrEqual(420);
    expect(points.slice(i+1).every(q=>Math.abs(q.x-p.x)>=118||Math.abs(q.y-p.y)>=58)).toBe(true);
  }
});

test('a zone filters the picker, address search returns only scoped hosts, and link details stay below the canvas',()=>{
  const fixture=topology(9);
  fixture.frame.truth.edges=[{id:'cross',source:'SYNTHETIC-0-0',target:'SYNTHETIC-1-0'}];
  const {container}=render(<Harness {...fixture}/>);
  expect(container.querySelector('.graph-stage .r4-zone-links')).toBeNull();
  expect(screen.getByText('Physical links · 1')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/^Open zone SYNTHETIC-ZONE-0 /}));
  const picker=screen.getByRole('combobox',{name:'Inspect node'});
  expect(picker.querySelectorAll('option')).toHaveLength(6);
  expect(picker.textContent).not.toContain('SYNTHETIC-1-0');
  fireEvent.click(screen.getByRole('button',{name:'Find a device by name or IP'}));
  const filter=screen.getByRole('searchbox',{name:'Find a device'});
  fireEvent.change(filter,{target:{value:'10.1.0.1'}});
  expect(screen.getByText('0 matching devices in this zone')).toBeTruthy();
  fireEvent.change(filter,{target:{value:'10.0.0.2'}});
  expect(screen.getByText('1 matching device in this zone')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/^SYNTHETIC-0-1 .*10.0.0.2$/}));
  expect(current().getElementById('SYNTHETIC-0-1').selected()).toBe(true);
});
