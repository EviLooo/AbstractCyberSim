import {act} from 'react';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import App from '../src/App';
import ObjectiveProgress from '../src/ObjectiveProgress';
import {createWorkbenchFixture,TEST_RUN_ID} from './fixtures/workbench.mock';
import type {Frame} from '../src/types';
afterEach(()=>{cleanup();vi.clearAllTimers();vi.useRealTimers();vi.unstubAllGlobals();vi.restoreAllMocks();});
vi.mock('../src/Network',()=>({default:()=> <div aria-label="Test graph"/>}));
const objective=(actor:string)=>({objective_id:actor,status:'active',steps:0,note:actor+' note',objective:{goal:'investigate',target:actor+' SECRET TARGET',scope:[actor+' SECRET SCOPE'],instructions:actor+' SECRET INSTRUCTIONS',max_steps:4}});
test.each(['Red_0','Red_1'])('%s objectives do not even read the other worker state',actor=>{
 const f=createWorkbenchFixture();const peer=actor==='Red_0'?'Red_1':'Red_0';
 const workers:NonNullable<Frame['objective_workers']>={[actor]:objective(actor)};
 Object.defineProperty(workers,peer,{enumerable:true,get(){throw new Error('Peer objective must not be read');}});
 render(<ObjectiveProgress frame={{...f.frame,objective_workers:workers}} view={actor}/>);
 expect(screen.getByText(new RegExp(actor+' SECRET TARGET'),{selector:'strong'})).toBeTruthy();
 expect(document.body.textContent).not.toContain(peer+' SECRET');
});
test.each(['Red_0','Red_1'])('mounted private %s excludes peer targets and investigative records',async actor=>{
 const f=createWorkbenchFixture(),peer=actor==='Red_0'?'Red_1':'Red_0';
 const frame:Frame={...f.frame,objective_workers:{Red_0:objective('Red_0'),Red_1:objective('Red_1')}};
 vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
 window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}&view=${actor}`);
 vi.stubGlobal('fetch',vi.fn<typeof fetch>(async(input,init)=>{
  const url=new URL(String(input),window.location.origin);
  if(url.pathname==='/api/runs')return new Response(JSON.stringify([{...f.run,hierarchy_mode:'objectives_v2'}]));
  if(url.pathname==='/api/capabilities')return new Response(JSON.stringify(f.capabilities));
  if(url.pathname.endsWith('/frame'))return new Response(JSON.stringify(frame));
  if(url.pathname==='/api/configs/validate'&&init?.method==='POST')return new Response(String(init.body));
  throw new Error('No live requests permitted');
 }));
 await act(async()=>{render(<App/>);await vi.advanceTimersByTimeAsync(250);});
 fireEvent.click(screen.getByText('Agent goals · recorded objectives'));
 expect(screen.getByRole('region',{name:'Worker objectives'}).textContent).toContain(actor+' SECRET TARGET');
 expect(document.body.textContent).not.toContain(peer+' SECRET');
 const story=screen.getByRole('region',{name:'Simulation overview'});expect(within(story).getAllByRole('button',{name:/^Agent [0-9]+ /})).toHaveLength(1);
 for(const tab of ['Messages','Evidence','Timeline','Actions & decisions']){
  fireEvent.click(screen.getByRole('tab',{name:new RegExp('^'+tab.replace('&','&'))}));
  const panel=screen.getByRole('tabpanel');expect(panel.textContent).not.toContain(peer+' SECRET');
  if(tab==='Evidence')expect(panel.textContent).not.toContain(peer==='Red_1'?'TEST_WORKER_1_PRIVATE_EVIDENCE':'TEST_WORKER_0_EVIDENCE');
 }
});
