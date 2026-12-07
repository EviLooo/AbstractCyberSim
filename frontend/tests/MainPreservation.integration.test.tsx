import {act} from 'react';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,test,vi} from 'vitest';
import App from '../src/App';
import {createWorkbenchFixture,TEST_RUN_ID} from './fixtures/workbench.mock';
vi.mock('../src/Network',()=>({default:()=> <div aria-label="Test graph"/>}));
const reply=(data:unknown)=>new Response(JSON.stringify(data));
let unexpected:string[];
beforeEach(()=>{
  const f=createWorkbenchFixture(); unexpected=[];vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
  window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}`);
  vi.stubGlobal('fetch',vi.fn<typeof fetch>(async(input,init)=>{
    const url=new URL(String(input),window.location.origin),method=init?.method??'GET';
    if(method==='GET'&&url.pathname==='/api/runs'&&url.search==='?scope=all')return reply([f.run]);
    if(method==='GET'&&url.pathname==='/api/capabilities')return reply(f.capabilities);
    if(method==='GET'&&url.pathname===`/api/runs/${TEST_RUN_ID}/frame`)return reply(f.frame);
    if(method==='POST'&&url.pathname==='/api/configs/validate')return reply(JSON.parse(String(init?.body)));
    unexpected.push(method+' '+url.pathname+url.search);throw Error('No engine/provider/execution allowed');
  }));
});
afterEach(()=>{cleanup();expect(unexpected).toEqual([]);vi.clearAllTimers();vi.useRealTimers();vi.unstubAllGlobals();vi.restoreAllMocks();window.history.replaceState(null,'','/');});
async function mount(){await act(async()=>{render(<App/>);await vi.advanceTimersByTimeAsync(250);});}
test('main shell, Story, saved history and configuration retain main data flow without execution',async()=>{
  await mount();expect(screen.getByRole('region',{name:'Simulation overview'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/^Run history/}));
  expect(screen.getByRole('heading',{name:'Saved environments'})).toBeTruthy();expect(screen.getByRole('textbox',{name:'Search saved runs'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/^Simulation/}));fireEvent.click(screen.getByRole('button',{name:'New environment'}));
  expect(screen.getByRole('heading',{name:'New environment configuration'})).toBeTruthy();
  expect(screen.getAllByRole('option',{name:'OpenAI (API key)'}).length).toBeGreaterThan(0);
});
