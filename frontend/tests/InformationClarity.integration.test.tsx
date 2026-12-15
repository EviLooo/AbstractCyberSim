import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import HierarchySettings from '../src/HierarchySettings';
import InvestigationPanel from '../src/InvestigationPanel';
import RunOverview from '../src/RunOverview';
import TimelineEvidence from '../src/TimelineEvidence';
import ReplayStrip from '../src/laboratory/ReplayStrip';
import type {Frame} from '../src/types';
import {createWorkbenchFixture,OBSERVED_HOST,OWN_HOST,PEER_HOST} from './fixtures/workbench.mock';

afterEach(cleanup);
function sampleFrame():Frame {
  const {frame}=createWorkbenchFixture();
  return {...frame,actions:[{actor:'Red_0',proposal:{action:'PrivilegeEscalate',session:0,rationale:'Synthetic saved proposal',target:'10.0.0.2'},native_action:'Synthetic record',valid:true,rejection:null,outcome:'FALSE'}]};
}

test('worker cards present target, outcome and goal without obscuring their original recorded fields',()=>{
  const frame=sampleFrame(),select=vi.fn();
  frame.objective_workers={Red_0:{objective_id:'goal-01',steps:2,status:'in_progress',note:'Saved progress note',objective:{goal:'gain_access',target:'10.0.0.2',scope:[OBSERVED_HOST],instructions:'Use the permitted target.',max_steps:5}}};
  render(<RunOverview frame={frame} rail supportsWorkerObjectives view="truth" onSelect={select}/>);
  const activity=screen.getByRole('button',{name:/^Agent 1 · Worker · Privilege Escalate/});
  expect(activity.textContent).toContain(`Target: ${OBSERVED_HOST}`);
  expect(activity.textContent).toContain('Executed · failed');
  expect(activity.textContent).not.toMatch(/Red_0|10\.0\.0\.2/);
  fireEvent.click(activity);
  expect(select).toHaveBeenCalledExactlyOnceWith('Red_0');
  const card=within(activity.closest('article')!);
  expect(activity.closest('article')?.querySelector('.r4-agent-goal-summary')?.textContent).toContain(`Gain access to ${OBSERVED_HOST}`);
  const details=card.getByText('Recorded details');
  expect(details.closest('details')?.open).toBe(false);
  fireEvent.click(details);
  expect(details.closest('details')?.open).toBe(true);
  expect(details.closest('details')?.querySelector('.r4-agent-goal-in-details')?.textContent).toContain(`Gain access to ${OBSERVED_HOST}`);
  for(const value of ['Red_0','10.0.0.2','gain_access','goal-01','Use the permitted target.','Saved objective status: in_progress'])
    expect(card.getAllByText(value).length).toBeGreaterThan(0);
});

test('a missing expected target remains distinct from Sleep, no action yet, and an unknown outcome',()=>{
  const frame=sampleFrame();
  frame.actions[0]={...frame.actions[0],outcome:'UNKNOWN',proposal:{...frame.actions[0].proposal,action:'Probe',target:null}};
  const {rerender}=render(<RunOverview frame={frame} rail view="truth" onSelect={vi.fn()}/>);
  const activity=screen.getByRole('button',{name:'Agent 1 · Worker · Probe · Outcome unknown · Target: Not recorded'});
  expect(activity.textContent).toContain('Outcome unknown');
  expect(activity.textContent).toContain('Target: Not recorded');
  const card=within(activity.closest('article')!);
  expect(card.queryByText(/Objective not recorded/)).toBeNull();
  expect(screen.queryByText('Agent goals · recorded objectives')).toBeNull();
  expect(card.getByText('Recorded details').closest('details')?.open).toBe(false);

  const noAction=screen.getByRole('button',{name:/^Agent 2 · Worker · Ready · No action yet/});
  expect(noAction.textContent).not.toContain('Target:');

  const sleep={...frame.actions[0],proposal:{action:'Sleep',target:null}};
  rerender(<RunOverview frame={{...frame,actions:[sleep]}} rail view="Red_0" onSelect={vi.fn()}/>);
  const sleeping=screen.getByRole('button',{name:'Agent 1 · Worker · Sleep · Outcome unknown'});
  expect(sleeping.textContent).not.toContain('Target:');
  expect(screen.getByText('Saved action:').textContent).toContain('Sleep');
});

test('compact researcher targets distinguish matching host names and preserve exact recorded references',()=>{
  const frame=sampleFrame();
  const zones=['public_access_zone','restricted_zone_a','restricted_zone_b'];
  frame.truth.subnets=zones.map((id,i)=>({id:id+'_subnet',cidr:`10.${i+1}.0.0/24`}));
  frame.truth.hosts=frame.truth.subnets.map((zone,i)=>({
    ...frame.truth.hosts[0],id:zone.id+'_server_host_0',subnet:zone.id,interfaces:[{'IP Address':`10.${i+1}.0.2`}],
  }));
  frame.private_views.Red_2=structuredClone(frame.private_views.Red_1);
  frame.actions=frame.truth.hosts.map((host,i)=>({
    ...frame.actions[0],actor:`Red_${i}`,proposal:{...frame.actions[0].proposal,target:String(host.interfaces[0]['IP Address'])},
  }));
  const {container,rerender}=render(<RunOverview frame={frame} rail view="truth" onSelect={vi.fn()}/>);
  const compactTargets=()=>[...container.querySelectorAll('.r4-agent-target-compact')].map(el=>el.textContent);
  expect(compactTargets()).toEqual(['SERVER 0 · Public Access','SERVER 0 · Restricted A','SERVER 0 · Restricted B']);
  const publicCard=screen.getByRole('button',{name:/Target: SERVER 0 · Public Access Zone/}).closest('article')!;
  fireEvent.click(within(publicCard).getByText('Recorded details'));
  expect(within(publicCard).getByText('public_access_zone_subnet_server_host_0')).toBeTruthy();
  expect(within(publicCard).getByText('Target zone: Public Access Zone')).toBeTruthy();
  expect(within(publicCard).getByText('Action target reference:').textContent).toContain('10.1.0.2');

  // A custom zone with the compact name keeps the original zone label distinct.
  frame.truth.subnets.push({id:'public_access_subnet',cidr:'10.4.0.0/24'});
  frame.truth.hosts.push({...frame.truth.hosts[0],id:'public_access_subnet_server_host_0',subnet:'public_access_subnet',interfaces:[{'IP Address':'10.4.0.2'}]});
  rerender(<RunOverview frame={frame} rail view="truth" onSelect={vi.fn()}/>);
  expect(compactTargets()[0]).toBe('SERVER 0 · Public Access Zone');
});

test('a private compact target shows the complete known CIDR without borrowing the truth zone name',()=>{
  const frame=sampleFrame(),zone={id:'restricted_zone_a_subnet',cidr:'10.0.0.0/24'};
  frame.truth.subnets[0]=zone;
  frame.truth.hosts[1].subnet=zone.id;
  frame.private_views.Red_0.native.known.hostname=frame.private_views.Red_0.native.known.hostname.filter(host=>host!==OBSERVED_HOST);
  const {container}=render(<RunOverview frame={frame} rail view="Red_0" onSelect={vi.fn()}/>);
  expect(container.querySelector('.r4-agent-target-compact')?.textContent).toBe('10.0.0.2 · 10.0.0.0/24');
  fireEvent.click(screen.getByText('Recorded details'));
  expect(container.textContent).not.toMatch(/Restricted A|Restricted Zone A|TEST_OBSERVED_HOST|TEST_PEER_ONLY_HOST/);
  expect(screen.getByText('Action target reference:').textContent).toContain('10.0.0.2');
});

test('a supported method does not show a goal until this frame contains one; a missing recorded payload remains identifiable',()=>{
  const frame=sampleFrame();
  frame.objective_workers={Red_0:{objective_id:'missing-goal',steps:0,status:'active',note:''}};
  render(<RunOverview frame={frame} rail supportsWorkerObjectives view="Red_0" onSelect={vi.fn()}/>);
  const card=screen.getByRole('button',{name:/^Agent 1 · Worker/}).closest('article')!;
  expect(card.querySelector('.r4-agent-goal-summary')).toBeNull();
  expect(screen.queryByText('Agent goals · recorded objectives')).toBeNull();
  fireEvent.click(within(card).getByText('Recorded details'));
  expect(within(card).getByText('Objective not recorded')).toBeTruthy();
  expect(within(card).getByText('missing-goal')).toBeTruthy();
});

test('the Coordinator is named once and retains its delivered report scope',()=>{
  const frame=sampleFrame(),select=vi.fn();
  const {rerender}=render(<RunOverview frame={frame} rail coordinator view="truth" onSelect={select}/>);
  const button=screen.getByRole('button',{name:/^Coordinator Assigns work and receives reports/});
  expect(within(button).getAllByText('Coordinator')).toHaveLength(1);
  expect(within(button).getByText('Assigns work and receives reports')).toBeTruthy();
  expect(within(button).getByText(/retained reports/)).toBeTruthy();
  fireEvent.click(button);
  expect(select).toHaveBeenCalledExactlyOnceWith('Coordinator');
  rerender(<RunOverview frame={frame} rail coordinator view="Red_0" onSelect={select}/>);
  expect(screen.queryByRole('button',{name:/^Coordinator/})).toBeNull();
});

test('only a repeated zone for the same known host is omitted from the card goal',()=>{
  const frame=sampleFrame(),select=vi.fn();
  const objective={goal:'gain_access',target:OBSERVED_HOST,scope:[OBSERVED_HOST],instructions:'',max_steps:4};
  frame.objective_workers={Red_0:{objective_id:'goal-01',steps:2,status:'active',note:'',objective}};
  const rail=(view:string)=><RunOverview frame={frame} rail supportsWorkerObjectives view={view} onSelect={select}/>;
  const {rerender}=render(rail('truth'));
  const card=()=>screen.getByRole('button',{name:/^Agent 1 · Worker/}).closest('article')!;
  const goal=()=>card().querySelector('.r4-agent-goal>p')!;
  expect(card().querySelector('.r4-agent-target')?.textContent).toContain('Test Shared Zone');
  expect(goal().textContent).toContain(OBSERVED_HOST);
  expect(goal().querySelector('.r4-goal-zone')).toBeNull();
  fireEvent.click(within(card()).getByText('Recorded details'));
  expect(within(card()).getByText(/Goal target reference/).textContent).toContain(OBSERVED_HOST);
  // The same zone alone is not grounds to omit it for a different device.
  objective.target=OWN_HOST;
  rerender(rail('truth'));
  expect(goal().querySelector('.r4-goal-zone')?.textContent).toBe('Test Shared Zone');
  // An address without a visible native name cannot drive the presentation shortcut.
  objective.target='10.0.0.2';
  frame.private_views.Red_0.native.known.hostname=[OWN_HOST];
  rerender(rail('Red_0'));
  expect(goal().querySelector('.r4-goal-zone')?.textContent).toBe('10.0.0.0/24');
  expect(card().textContent).not.toContain(OBSERVED_HOST);
});

test('address-only knowledge and ambiguous addresses do not reveal native identities in card or action details',()=>{
  const frame=sampleFrame();
  frame.private_views.Red_0.native.known.hostname=frame.private_views.Red_0.native.known.hostname.filter(h=>h!==OBSERVED_HOST);
  frame.objective_workers={Red_0:{objective_id:'own',steps:null,status:'active',note:'',objective:{goal:'gain_access',target:'10.0.0.2',scope:[],instructions:'',max_steps:4}},
    Red_1:{objective_id:'peer',steps:null,status:'active',note:'PRIVATE_OBJECTIVE',objective:{goal:'gain_access',target:PEER_HOST,scope:[],instructions:'',max_steps:2}}};
  const {container,rerender}=render(<><RunOverview frame={frame} rail supportsWorkerObjectives view="Red_0" onSelect={vi.fn()}/><InvestigationPanel frame={frame} view="Red_0" runId="local"/></>);
  fireEvent.click(screen.getByText('Recorded details'));
  fireEvent.click(screen.getByText('Action details'));
  expect(screen.getByRole('button',{name:/^Agent 1/}).textContent).toContain('Target: 10.0.0.2');
  expect(container.textContent).not.toMatch(new RegExp(`${OBSERVED_HOST}|${PEER_HOST}|PRIVATE_OBJECTIVE`));
  // An exact IP with two owners in the current map is still ambiguous.
  const peer=frame.truth.hosts.find(h=>h.id===PEER_HOST)!;
  peer.interfaces.push({'IP Address':'10.0.0.2'});
  rerender(<RunOverview frame={{...frame}} rail supportsWorkerObjectives view="truth" onSelect={vi.fn()}/>);
  expect(screen.getByRole('button',{name:/^Agent 1/}).textContent).toContain('Target: 10.0.0.2');
});

test('Timeline titles retain distinct duplicate provenance, clock navigation, safe unknowns, and private scope',()=>{
  const {frame}=createWorkbenchFixture(),seek=vi.fn();
  const sample=frame.private_views.Red_0.research_evidence![1];
  frame.private_views.Red_0.research_evidence=[
    {...sample,response:'external_import_refused',evidence_id:'exact-1',observed_tick:1,received_tick:2},
    {...sample,response:'external_import_refused',evidence_id:'exact-2',observed_tick:1,received_tick:2},
    {...sample,response:'zz_unknown_probe_response',evidence_id:'unknown-id',observed_tick:3,received_tick:4},
  ];
  frame.private_views.Red_1.research_evidence=[{...sample,response:'timeout',evidence_id:'PEER_EVENT',origin:'Red_1'}];
  const {rerender}=render(<TimelineEvidence frame={frame} view="Red_0" latestSavedStep={4} onSeekStep={seek}/>);
  const rows=screen.getAllByText('Service refused external imports').map(el=>within(el.closest('li')!));
  expect(rows).toHaveLength(2);
  for(const [i,row] of rows.entries()){
    expect(row.getByText('Agent 1')).toBeTruthy();
    fireEvent.click(row.getByText('Recorded event details'));
    expect(row.getByText(`exact-${i+1}`)).toBeTruthy();
    expect(row.getByText('external_import_refused')).toBeTruthy();
    expect(row.getByText('self_observed')).toBeTruthy();
  }
  fireEvent.click(rows[0].getByRole('button',{name:'View observed step 1'}));
  fireEvent.click(rows[0].getByRole('button',{name:'View delivered step 2'}));
  expect(seek.mock.calls).toEqual([[1],[2]]);
  const unknown=within(screen.getByText('Recorded observation').closest('li')!);
  fireEvent.click(unknown.getByText('Recorded event details'));
  expect(unknown.getByText('zz_unknown_probe_response')).toBeTruthy();
  expect(document.body.textContent).not.toContain('PEER_EVENT');
  rerender(<TimelineEvidence frame={frame} view="Red_1"/>);
  expect(screen.getByText('Probe timed out')).toBeTruthy();
  expect(screen.queryByText('exact-1')).toBeNull();
});

test('an unlabelled Replay step can be requested while the last displayed state stays explicit',()=>{
  const {frame}=createWorkbenchFixture(),seek=vi.fn(),pause=vi.fn();
  const props={frame,view:'truth',latest:10,playing:false,onSeek:seek,onPause:pause,onToggle:vi.fn(),onRecords:vi.fn()};
  const {rerender}=render(<ReplayStrip {...props} requested={null} pending={false}/>);
  const slider=screen.getByRole('slider',{name:'Replay step'});
  expect(document.getElementById(slider.getAttribute('aria-describedby')!)?.textContent).toContain('Use the slider to view a saved step.');
  expect(screen.queryByRole('button',{name:'View saved step 6'})).toBeNull();
  fireEvent.change(slider,{target:{value:'6'}});
  expect(pause).toHaveBeenCalledOnce();
  expect(seek).toHaveBeenCalledExactlyOnceWith(6);
  rerender(<ReplayStrip {...props} requested={6} pending/>);
  expect(slider.getAttribute('aria-valuetext')).toBe('Viewing step 4, requested step 6 loading');
  rerender(<ReplayStrip {...props} requested={6} pending={false} unavailable/>);
  expect(slider.getAttribute('aria-valuetext')).toBe('Viewing step 4, requested step 6 unavailable');
  expect(screen.getByRole('button',{name:'Retry saved step 6'})).toBeTruthy();
});

test('a clearer method label still writes the existing objective-method configuration value',()=>{
  const {config}=createWorkbenchFixture(),change=vi.fn();
  render(<HierarchySettings team={config.team} onChange={change}/>);
  const select=screen.getByRole('combobox',{name:'Hierarchy implementation'});
  expect((within(select).getByRole('option',{name:'Verified worker goals'}) as HTMLOptionElement).value).toBe('objectives_v2');
  expect(within(select).getByRole('option',{name:/exact actions/})).toBeTruthy();
  expect(within(select).getByRole('option',{name:/flexible goals/})).toBeTruthy();
  fireEvent.change(select,{target:{value:'objectives_v2'}});
  expect(change).toHaveBeenCalledExactlyOnceWith({...config.team,hierarchy_mode:'objectives_v2'});
});
