import {act} from 'react';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import App from '../src/App';
import InvestigationPanel from '../src/InvestigationPanel';
import {EvidenceCitations,InvestigationNavigationProvider,useInvestigationNavigation} from '../src/InvestigationNavigation';
import {createWorkbenchFixture,TEST_RUN_ID} from './fixtures/workbench.mock';
import {projectSummary} from '../src/projection';
import type {Frame} from '../src/types';

afterEach(()=>{cleanup();vi.useRealTimers();vi.restoreAllMocks();vi.unstubAllGlobals();});
vi.mock('../src/Network',()=>({default:()=> <div aria-label="Test graph"/>}));

function Investigation({frame}:{frame:Frame}) {
  const nav=useInvestigationNavigation(frame,'Red_0','run',null,'same');
  return <InvestigationNavigationProvider value={nav}>
    <EvidenceCitations ids={['R3-EXACT','r3-exact']}/>
    <InvestigationPanel frame={frame} view="Red_0" runId="run"/>
  </InvestigationNavigationProvider>;
}

test('Actions come first, technical disclosures are closed, and exact duplicate citations still reveal and focus both records',()=>{
  const f:Frame=structuredClone(createWorkbenchFixture().frame);
  f.actions=[{actor:'Red_0',proposal:{action:'Probe',target:'10.0.0.2',rationale:'R3 saved reason'},native_action:'R3 native',valid:true,rejection:null,outcome:'UNKNOWN'}];
  const record=f.private_views.Red_0.research_evidence![0];
  f.private_views.Red_0.research_evidence=[{...record,evidence_id:'R3-EXACT'},{...record,evidence_id:'R3-EXACT',text:'SECOND MATCH'}];
  render(<Investigation frame={f}/>);
  expect(screen.getByRole('tab',{name:/^Actions & decisions/}).getAttribute('aria-selected')).toBe('true');
  const actions=screen.getByRole('heading',{name:'Actions at step 4'});
  const decisions=screen.getByText('Decision diagnostics · research details').closest('details')!;
  expect(actions.compareDocumentPosition(decisions)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(decisions.open).toBe(false);
  expect(screen.getByText('Action details').closest('details')!.open).toBe(false);
  const list=screen.getAllByRole('list',{name:'Recorded evidence citations'})[0];
  expect(within(list).getAllByRole('listitem')).toHaveLength(2);
  expect(within(list).getAllByRole('button')).toHaveLength(1);
  fireEvent.click(within(list).getByRole('button',{name:'Open evidence R3-EXACT (2 available records)'}));
  const matches=document.querySelectorAll('[data-record-highlight=true]');
  expect(matches).toHaveLength(2);expect(document.activeElement).toBe(matches[0]);
  expect(screen.getByRole('tab',{name:/^Evidence/}).getAttribute('aria-selected')).toBe('true');
  fireEvent.click(screen.getByRole('button',{name:'Clear record highlight'}));
  expect(document.querySelectorAll('[data-record-highlight=true]')).toHaveLength(0);
});

test.each(['Red_0','Red_1'])('promoted metrics and goals stay scoped to %s; Story selection and resize preserve selection without execution',async actor=>{
  const f=createWorkbenchFixture(),peer=actor==='Red_0'?'Red_1':'Red_0';
  const run={...f.run,hierarchy_mode:actor==='Red_0'?'objectives_v2':'pr4_v2'};
  const objective=(id:string)=>({objective_id:id,status:'active',steps:1,note:id+' NOTE',objective:{goal:'investigate',target:id+' PRIVATE GOAL',scope:[id],instructions:id+' PRIVATE INSTRUCTIONS',max_steps:4}});
  const frame={...f.frame,objective_workers:{[actor]:objective(actor),[peer]:objective(peer)}};
  vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);
  vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
  window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}&view=${actor}`);
  const fetcher=vi.fn<typeof fetch>(async(input,init)=>{
    const path=new URL(String(input),window.location.origin).pathname;
    if(path==='/api/runs')return new Response(JSON.stringify([run]));
    if(path==='/api/capabilities')return new Response(JSON.stringify(f.capabilities));
    if(path.endsWith('/frame'))return new Response(JSON.stringify(frame));
    if(path==='/api/configs/validate'&&init?.method==='POST')return new Response(String(init.body));
    throw new Error('Unexpected request '+path);
  });vi.stubGlobal('fetch',fetcher);
  await act(async()=>{render(<App/>);await vi.advanceTimersByTimeAsync(250);});
  const metrics=screen.getByRole('region',{name:'Saved step operational summary'}),summary=projectSummary(frame,actor);
  expect(within(metrics).getByText('Own Controlled Hosts').parentElement?.querySelector('strong')?.textContent).toBe(String(summary.hosts));
  expect(within(metrics).getByText('Own Delivered Messages').parentElement?.querySelector('strong')?.textContent).toBe(String(summary.messages));
  expect(screen.getByText('Agent goals · recorded objectives').parentElement?.textContent).toContain(actor+' PRIVATE GOAL');
  expect(document.body.textContent).not.toContain(peer+' PRIVATE');
  const story=screen.getByRole('region',{name:'Simulation overview'});
  expect(within(story).getAllByRole('button',{name:/^Agent [0-9]+ /})).toHaveLength(1);
  fireEvent.click(within(story).getByRole('button',{name:/^Agent [0-9]+ /}));
  expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');
  fireEvent.click(screen.getByRole('button',{name:'Full Inspector details'}));
  const inspector=screen.getByRole('complementary',{name:'Case file Inspector'});
  expect(within(inspector).getByRole('heading',{name:new RegExp(actor)})).toBeTruthy();
  const before=window.location.search;
  for(const width of [1440,1180,768]){Object.defineProperty(window,'innerWidth',{value:width,configurable:true});fireEvent(window,new Event('resize'));expect(window.location.search).toBe(before);expect(screen.getByRole('button',{name:'Network'}).getAttribute('aria-pressed')).toBe('true');}
  expect(fetcher.mock.calls.filter(([input,init])=>init?.method==='POST'&&!String(input).includes('/configs/validate'))).toHaveLength(0);
});
