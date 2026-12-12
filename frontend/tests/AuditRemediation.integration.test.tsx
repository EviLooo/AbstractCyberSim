import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import RunHistory from '../src/ui/RunHistory';
import WorkbenchShell from '../src/ui/WorkbenchShell';
import HelpDialog from '../src/ui/HelpDialog';
import LaboratoryInfo from '../src/laboratory/LaboratoryInfo';
import BenchmarkResults from '../src/experiments/BenchmarkResults';
import RunOverview from '../src/RunOverview';
import ObjectiveProgress from '../src/ObjectiveProgress';
import ResearchEvidence from '../src/ResearchEvidence';
import {InspectorRecordLinks} from '../src/InvestigationNavigation';
import {availableMessages} from '../src/MessageEvidence';
import {projectSummary} from '../src/projection';
import {useState} from 'react';
import type {Results} from '../src/experiments/types';
import {createWorkbenchFixture,OBSERVED_HOST,OWN_HOST,PEER_EVIDENCE} from './fixtures/workbench.mock';

afterEach(cleanup);

test('history and recent status agree on legacy errors; creation and short ID disambiguate same-name runs',()=>{
  const {run}=createWorkbenchFixture();
  const error={...run,id:'1'.repeat(32),status:'completed',error:'Synthetic failure',termination_reason:'runtime_error',tick:1,created_at:'2026-01-01T02:00:00+03:00'};
  const budget={...run,id:'2'.repeat(32),status:'completed',error:'Synthetic budget',termination_reason:'token_budget',created_at:''};
  const runs=[error,budget],noop=vi.fn();
  render(<WorkbenchShell page="runs" onNavigate={noop} runs={runs} onOpenRun={noop} connected onHelp={noop}>
    <RunHistory runs={runs} onOpen={noop} onConfig={noop} onReuse={noop} onDelete={noop} onCreate={noop}/>
  </WorkbenchShell>);
  const rows=screen.getAllByRole('row');
  expect(within(rows[1]).getByText('Stopped with an error').className).toBe('status errored');
  expect(within(rows[1]).getByText('1 step')).toBeTruthy();
  expect(within(rows[1]).getByText('11111111')).toBeTruthy();
  expect(within(rows[1]).getByText('31 Dec 2025, 23:00').getAttribute('datetime')).toBe('2025-12-31T23:00:00.000Z');
  expect(within(rows[2]).getByText('AI token budget reached').className).toBe('status token_budget');
  expect(within(rows[2]).getByText('Not recorded')).toBeTruthy();
  const recent=screen.getByText('Recent environments').closest('details')!;
  expect(recent.textContent).toContain('Stopped with an error · 1 step');
  fireEvent.change(screen.getByRole('textbox',{name:'Search saved runs'}),{target:{value:'22222222'}});
  expect(screen.getAllByRole('row')).toHaveLength(2);
  expect(screen.getByText('22222222')).toBeTruthy();
});

test('Escape dismisses Help and open workbench disclosures and returns focus',()=>{
  const {run}=createWorkbenchFixture();
  const noop=vi.fn();
  function Harness(){
    const [help,setHelp]=useState(false);
    return <WorkbenchShell page="laboratory" onNavigate={noop} runs={[run]} onOpenRun={noop} connected onHelp={()=>setHelp(true)}>
      <LaboratoryInfo/>{help&&<HelpDialog onClose={()=>setHelp(false)}/>}
      <RunHistory runs={[run]} onOpen={noop} onConfig={noop} onReuse={noop} onDelete={noop} onCreate={noop}/>
    </WorkbenchShell>;
  }
  const {container}=render(<Harness/>);
  const opener=screen.getByRole('button',{name:'Help using the simulation'});
  opener.focus();fireEvent.click(opener);
  const close=screen.getByRole('button',{name:'Close help'});
  expect(document.activeElement).toBe(close);
  fireEvent.keyDown(close,{key:'Escape'});
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(document.activeElement).toBe(opener);
  for(const selector of ['.r4-information','.row-menu','.recent-menu']){
    const menu=container.querySelector<HTMLDetailsElement>(selector)!;menu.open=true;
    const summary=menu.querySelector('summary')!;summary.focus();
    fireEvent.keyDown(summary,{key:'Escape'});
    expect(menu.open).toBe(false);
    expect(document.activeElement).toBe(summary);
  }
});

test('message and evidence shortcuts count the correct actor-specific records, independently of delivered snapshot totals',()=>{
  const {frame}=createWorkbenchFixture();
  const sample=frame.messages[0],evidence=frame.private_views.Red_0.research_evidence![0];
  frame.messages=[{...sample,id:'a',sender:'Red_1',recipient:'Red_0',status:'delivered'},
    {...sample,id:'b',sender:'Red_1',recipient:'Red_0',status:'expired'},
    {...sample,id:'c',sender:'Red_0',recipient:'Red_1',status:'delivered'}];
  frame.private_views.Red_0.inbox=[frame.messages[0]];
  frame.private_views.Red_0.research_evidence=[evidence];
  frame.private_views.Red_1.research_evidence=[evidence,{...evidence,evidence_id:'another'}];
  const navigate=vi.fn();
  const app=render(<><InspectorRecordLinks frame={frame} view="truth" actor="Red_0" compact onNavigate={navigate}/><InspectorRecordLinks frame={frame} view="truth" actor="Red_1" compact onNavigate={navigate}/></>);
  const own=screen.getByRole('navigation',{name:'Available records for Red_0'});
  const peer=screen.getByRole('navigation',{name:'Available records for Red_1'});
  expect(within(own).getByRole('button',{name:'Open addressed messages for Red_0 (2 available records)'})).toBeTruthy();
  expect(within(peer).getByRole('button',{name:'Open addressed messages for Red_1 (1 available records)'})).toBeTruthy();
  expect(within(own).getByRole('button',{name:'Open available evidence for Red_0 (1 available records)'})).toBeTruthy();
  expect(within(peer).getByRole('button',{name:'Open available evidence for Red_1 (2 available records)'})).toBeTruthy();
  expect(projectSummary(frame,'truth').messages).toBe(2);
  expect(availableMessages(frame,'truth','Red_0')).toHaveLength(3);
  app.rerender(<InspectorRecordLinks frame={frame} view="Red_0" actor="Red_0" compact onNavigate={navigate}/>);
  expect(screen.getByRole('button',{name:'Open inbox records for Red_0 (1 available records)'})).toBeTruthy();
  expect(projectSummary(frame,'Red_0').messages).toBe(1);
  expect(availableMessages(frame,'Red_0','Red_0')).toHaveLength(1);
});

test('known mission target can be inspected, while address-only knowledge cannot disclose its native name',()=>{
  const {frame}=createWorkbenchFixture();
  const select=vi.fn();
  frame.private_views.Red_0.mission={target_names:[OBSERVED_HOST]};
  const app=render(<RunOverview frame={frame} rail view="Red_0" onSelect={vi.fn()} onSelectTarget={select}/>);
  fireEvent.click(screen.getByRole('button',{name:/^Inspect mission target/}));
  expect(select).toHaveBeenCalledWith(OBSERVED_HOST);
  frame.private_views.Red_0.native.known.hostname=frame.private_views.Red_0.native.known.hostname.filter(name=>name!==OBSERVED_HOST);
  app.rerender(<RunOverview frame={{...frame}} rail view="Red_0" onSelect={vi.fn()} onSelectTarget={select}/>);
  expect(screen.queryByRole('button',{name:/^Inspect mission target/})).toBeNull();
});

test('missing objectives are explicit and evidence keeps source and target separate within one lens',()=>{
  const {frame}=createWorkbenchFixture();
  const {container}=render(<><ObjectiveProgress frame={frame} view="Red_0"/><ResearchEvidence frame={frame} view="Red_0"/></>);
  const objectives=screen.getByRole('region',{name:'Worker objectives'});
  expect(within(objectives).getByText('Objective not recorded')).toBeTruthy();
  expect(objectives.textContent).not.toContain('Agent 2');
  const row=container.querySelector('[data-record-key="research-0-1"]')!;
  expect(row).toBeTruthy();
  expect(row.textContent).toContain(`Target${OBSERVED_HOST} · 10.0.0.0/24 · 10.0.0.2`);
  expect(row.textContent).toContain(`Source host: ${OWN_HOST} · 10.0.0.0/24 · 10.0.0.1`);
  expect(row.querySelector('pre')?.textContent).toContain('"host": "10.0.0.2"');
  expect(row.querySelector('pre')?.textContent).toContain(`"source_host": "${OWN_HOST}"`);
  expect(row.textContent).toContain('test-own-probe');
  expect(container.textContent).not.toContain(PEER_EVIDENCE);
});

test('small benchmark samples, exact values, duration units, and partial estimated cost remain distinguishable',()=>{
  const benchmarks=[['success','Success','fraction'],['success_tick','Steps','steps'],['charged_tokens','Tokens','tokens'],['execution_seconds','Execution time','seconds']].map(([id,label,unit])=>({id,label,unit,direction:'lower',description:label}));
  const results:Results={benchmarks,note:'Synthetic',cost_usd_total:null,cost_usd_known_total:.000334,groups:[
    {test_id:'t1',test_name:'Test 1',organization_id:'team',organization_name:'Team',planned:3,completed:3,failed:0,excluded:0,censored:1,cost_usd_known_total:.000334,
      values:{success:2/3,success_tick:39.333,charged_tokens:700005.667,execution_seconds:301.056},
      samples:{success:3,success_tick:2,charged_tokens:3,execution_seconds:3}},
  ]};
  const {container}=render(<BenchmarkResults results={results}/>);
  expect(screen.getByText(/Few recorded runs/)).toBeTruthy();
  expect(container.querySelector('[title="39.333 steps"]')?.textContent).toBe('39.3');
  expect(container.querySelector('[title="700005.667 tokens"]')?.textContent).toBe('700,006');
  expect(container.querySelector('[title="301.056 seconds"]')?.textContent).toBe('301.06 s');
  expect(container.querySelector('[title^="0.000334 USD"]')?.textContent).toBe('Known subtotal < $0.01');
});
