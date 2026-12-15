import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import InvestigationPanel from '../src/InvestigationPanel';
import type { Frame } from '../src/types';
import { createWorkbenchFixture, PEER_EVIDENCE, OWN_EVIDENCE, TRUTH_ONLY } from './fixtures/workbench.mock';
afterEach(cleanup);
const tab=(name:string)=>screen.getByRole('tab',{name:new RegExp('^'+name)});
const open=(name:string)=>fireEvent.click(tab(name));
const count=(name:string)=>tab(name).querySelector('.investigation-count')?.textContent;
function fixture():Frame {return structuredClone(createWorkbenchFixture().frame);}
function mount(frame:Frame|null,view='truth') {return render(<InvestigationPanel frame={frame} view={view} runId={'a'.repeat(32)}/>);}

test('four associated tabs expose only the active panel; keyboard focus and manual activation are distinct',()=>{
  mount(fixture());const tabs=screen.getAllByRole('tab');expect(tabs).toHaveLength(4);expect(screen.getAllByRole('tabpanel')).toHaveLength(1);
  for(const t of tabs){const p=document.getElementById(t.getAttribute('aria-controls')!)!;expect(p).toBeTruthy();expect(p.getAttribute('aria-labelledby')).toBe(t.id);}
  tabs[0].focus();fireEvent.keyDown(tabs[0],{key:'ArrowRight'});expect(document.activeElement).toBe(tabs[1]);expect(tabs[0].getAttribute('aria-selected')).toBe('true');
  fireEvent.keyDown(tabs[1],{key:'Enter'});expect(tabs[1].getAttribute('aria-selected')).toBe('true');expect(screen.getByRole('heading',{name:'Message transport'})).toBeTruthy();
  fireEvent.keyDown(tabs[1],{key:'End'});expect(document.activeElement).toBe(tabs[3]);fireEvent.keyDown(tabs[3],{key:' '});expect(tabs[3].getAttribute('aria-selected')).toBe('true');
  fireEvent.keyDown(tabs[3],{key:'ArrowRight'});expect(document.activeElement).toBe(tabs[0]);fireEvent.keyDown(tabs[0],{key:'ArrowLeft'});expect(document.activeElement).toBe(tabs[3]);fireEvent.keyDown(tabs[3],{key:'Home'});expect(document.activeElement).toBe(tabs[0]);
  open('Evidence');expect(screen.getByRole('navigation',{name:'Evidence section index'})).toBeTruthy();expect(screen.queryByRole('heading',{name:'Message transport'})).toBeNull();
  open('Actions & decisions');expect(screen.getByRole('heading',{name:/Actions at step/})).toBeTruthy();
  const inactive=screen.getAllByRole('tabpanel',{hidden:true}).filter(p=>p.hidden);for(const p of inactive)expect(p.textContent).toBe('');
});

test('counts distinguish global all-status messages, private delivered inbox, known zero and unavailable fields',()=>{
  const f=fixture();const app=mount(f);expect(count('Actions & decisions')).toBe('2');expect(count('Messages')).toBe(String(f.messages.length));
  app.rerender(<InvestigationPanel frame={f} view="Red_0" runId="run"/>);expect(count('Actions & decisions')).toBe('1');expect(count('Messages')).toBe('1');
  app.rerender(<InvestigationPanel frame={f} view="Red_1" runId="run"/>);expect(count('Messages')).toBe('0');
  const missing=fixture();Reflect.deleteProperty(missing,'actions');Reflect.deleteProperty(missing,'decisions');Reflect.deleteProperty(missing,'messages');
  app.rerender(<InvestigationPanel frame={missing} view="truth" runId="run"/>);expect(count('Actions & decisions')).toBe('Not recorded');expect(count('Messages')).toBe('Not recorded');open('Messages');expect(screen.getByText('Message records not recorded in this view.')).toBeTruthy();
  const zero=fixture();zero.actions=[];zero.decisions={};zero.messages=[];app.rerender(<InvestigationPanel frame={zero} view="truth" runId="run"/>);expect(count('Actions & decisions')).toBe('0');expect(count('Messages')).toBe('0');expect(screen.getByText('No available message records in this view at this step.')).toBeTruthy();
});

test('all available messages remain inspectable beyond the 12-row window without changing status or history meaning',()=>{
  const f=fixture();const template=f.messages[0];f.messages=Array.from({length:20},(_,i)=>({...template,id:`m${i}`,status:i===0?'pending':'delivered',payload:{text:i===0?'OLDEST_MESSAGE':'ROW_'+i}}));
  mount(f);open('Messages');expect(count('Messages')).toBe('20');expect(document.querySelectorAll('.message-row')).toHaveLength(12);
  const summary=screen.getByText('All available message records (20)');expect(summary.parentElement?.querySelector('pre')?.textContent).toContain('OLDEST_MESSAGE');
  expect(summary.parentElement?.querySelector('pre')?.textContent).toContain('"pending"');expect(screen.getByText(/including messages from earlier steps/)).toBeTruthy();
});

test('private inbox count marks delivered entries while preserving every available inbox record in raw inspection',()=>{
  const f=fixture();f.private_views.Red_0.inbox.push({...f.messages[0],id:'legacy-entry',status:'pending',payload:{text:'RECORDED_LEGACY_ENTRY'}});
  mount(f,'Red_0');open('Messages');expect(count('Messages')).toBe('1');expect(screen.getByText(/2 available inbox entries; 1 marked delivered/)).toBeTruthy();expect(document.body.textContent).toContain('RECORDED_LEGACY_ENTRY');
});

test('Evidence index reaches all existing section families, preserves caveats and full research records without record links',()=>{
  const f=fixture();f.private_views.Red_0.native.pivot_enabled=false;f.private_views.Red_1.native.pivot_enabled=false;
  const template=f.private_views.Red_0.research_evidence![0];f.private_views.Red_0.research_evidence=Array.from({length:22},(_,i)=>({...template,evidence_id:`test-${i}`,text:i===0?'OLDEST_RESEARCH':'NEW_'+i}));
  mount(f);open('Evidence');const links=within(screen.getByRole('navigation',{name:'Evidence section index'})).getAllByRole('link');expect(links).toHaveLength(5);
  for(const a of links)expect(document.getElementById(a.getAttribute('href')!.slice(1))).toBeTruthy();
  expect(screen.getByText(/A note may be wrong/)).toBeTruthy();expect(screen.getByText('All available research evidence (22)').parentElement?.querySelector('pre')?.textContent).toContain('OLDEST_RESEARCH');
  expect(screen.getByText('Not shown · pivots are disabled in this scope.')).toBeTruthy();expect(screen.queryByRole('heading',{name:'Observed worker symptoms'})).toBeNull();
  // Section links are allowed; no evidence-ID or actor record-navigation links are introduced.
  expect(screen.getByRole('tabpanel').querySelectorAll('a')).toHaveLength(5);
});

test('researcher/private boundaries hold across every tab and private pivot availability never depends on a peer flag',()=>{
  const f=fixture();f.private_views.Red_0.native.pivot_enabled=false;f.private_views.Red_1.native.pivot_enabled=true;
  f.truth.research_truth={response:{history:[{type:'research_defender_signal',signal_tick:1,actor:'DEFENDER_SECRET',host:'SECRET_DEFENDER_HOST'}]}};
  const app=mount(f);
  open('Evidence');expect(document.body.textContent).toContain(PEER_EVIDENCE);
  app.rerender(<InvestigationPanel frame={f} view="Red_0" runId="run"/>);
  for(const name of ['Actions & decisions','Messages','Evidence','Timeline']){
    open(name);for(const hidden of [PEER_EVIDENCE,TRUTH_ONLY,'DEFENDER_SECRET','SECRET_DEFENDER_HOST'])expect(document.body.textContent).not.toContain(hidden);
  }
  open('Evidence');expect(screen.getByText('Not shown · pivots are disabled in this scope.')).toBeTruthy();expect(document.body.textContent).toContain(OWN_EVIDENCE);
  open('Timeline');expect(screen.getByText(/private views do not include defender tracks/)).toBeTruthy();
});

test('Timeline uses the existing projected records only once and keeps observation/delivery clocks distinct',()=>{
  const f=fixture();f.truth.research_truth={response:{history:[{type:'research_defender_decision',decision_tick:2,actor:'SENSOR_A',host:'HOST_A',action:'Restore'}]}};
  f.private_views.Red_0.research_evidence=[{host:'10.0.0.1',kind:'diagnostic',evidence_id:'ev',origin:'Red_0',source:'self_observed',observed_tick:1,received_tick:3,age:3,stale:false,response:'tcp_handshake'}];
  mount(f);open('Evidence');expect(screen.queryByRole('heading',{name:'Defender decisions'})).toBeNull();open('Timeline');
  expect(screen.getAllByRole('heading',{name:'Defender decisions'})).toHaveLength(1);expect(screen.getByText('Defender chose to restore a host')).toBeTruthy();expect(screen.getByText(/may refer to earlier steps/)).toBeTruthy();
  const row=screen.getByText('TCP handshake observed').closest('li')!;expect(within(row).getByText('Step 1')).toBeTruthy();expect(within(row).getByText('Step 3')).toBeTruthy();
  expect(screen.getByRole('tabpanel').querySelector('.timeline-scroll, table')).toBeNull();
});

test('only timeline records with explicit saved clocks in range can seek',()=>{
  const frame=fixture(),seek=vi.fn();
  frame.truth.research_truth={response:{history:[{type:'research_defender_signal',signal_tick:null,action:'Missing clock'},{type:'research_defender_signal',signal_tick:0,action:'Recorded zero'},{type:'research_defender_effect',effect_tick:20,action:'Unavailable frame'}]}};
  render(<InvestigationPanel frame={frame} view="truth" runId="run" latestSavedStep={4} onSeekStep={seek}/>);
  open('Timeline');
  const missing=screen.getByText('Missing clock').closest('li')!;
  expect(within(missing).getAllByText('Not recorded')).toHaveLength(2);
  expect(within(missing).queryByRole('button')).toBeNull();
  const zero=within(screen.getByText('Recorded zero').closest('li')!).getByRole('button',{name:'View signal step 0'});
  fireEvent.click(zero);
  expect(seek).toHaveBeenCalledExactlyOnceWith(0);
  expect(document.activeElement).toBe(screen.getByRole('tabpanel'));
  expect(within(screen.getByText('Unavailable frame').closest('li')!).queryByRole('button')).toBeNull();
});

test('scope/tick/unavailable transitions retain tab choice, reset raw disclosure state, and remove obsolete records',()=>{
  const f=fixture();const app=mount(f);open('Messages');const all=screen.getByText(/All available message records/).parentElement as HTMLDetailsElement;fireEvent.click(all.querySelector('summary')!);expect(all.open).toBe(true);
  app.rerender(<InvestigationPanel frame={f} view="Red_0" runId="run"/>);expect(tab('Messages').getAttribute('aria-selected')).toBe('true');expect((screen.getByText(/All available message records/).parentElement as HTMLDetailsElement).open).toBe(false);
  app.rerender(<InvestigationPanel frame={null} view="Red_0" runId="run" pending/>);expect(screen.getByText('Waiting for the requested saved message records.')).toBeTruthy();expect(count('Messages')).toBe('Not recorded');
  const next=fixture();next.tick=2;next.private_views.Red_0.inbox=[];app.rerender(<InvestigationPanel frame={next} view="Red_0" runId="run"/>);expect(screen.getByText(/Displayed step 2/)).toBeTruthy();expect(count('Messages')).toBe('0');
});

test('older and nonresearch frames show honest section/profile availability rather than inventing records',()=>{
  const f=fixture();f.engine_profile='legacy';Reflect.deleteProperty(f,'diagnostics');Reflect.deleteProperty(f.private_views.Red_0.native,'pivot_enabled');Reflect.deleteProperty(f.private_views.Red_1.native,'pivot_enabled');
  mount(f);expect(screen.getByText(/Saved decision diagnostics not recorded/)).toBeTruthy();open('Evidence');expect(screen.getByText(/investigative CC4 research evidence is not applicable/)).toBeTruthy();expect(screen.getByText('Pivot availability not recorded in this scope.')).toBeTruthy();open('Timeline');expect(screen.getByText(/Timeline tracks are not recorded/)).toBeTruthy();
});


test('missing profile remains unknown rather than not applicable, and failed/nonpending empty frame is not busy',()=>{
  const f=fixture();Reflect.deleteProperty(f,'engine_profile');const app=mount(f);open('Evidence');expect(screen.getByText('Profile not recorded; research evidence applicability is unknown.')).toBeTruthy();open('Timeline');expect(screen.getByText('Profile not recorded; timeline availability cannot be established.')).toBeTruthy();
  app.rerender(<InvestigationPanel frame={null} view="truth" runId="run" pending={false}/>);expect(screen.getByRole('tabpanel').getAttribute('aria-busy')).toBe('false');open('Messages');expect(screen.getByText('No saved frame loaded.',{selector:'p.empty-cell'})).toBeTruthy();
});
