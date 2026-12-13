import {cleanup, fireEvent, render, screen, within} from '@testing-library/react';
import {afterEach, expect, test, vi} from 'vitest';
import RunControls from '../src/laboratory/RunControls';
import ReplayStrip from '../src/laboratory/ReplayStrip';
import {createWorkbenchFixture} from './fixtures/workbench.mock';
vi.mock('../src/Network',()=>({default:()=> <div aria-label="Network canvas boundary"/>}));
afterEach(cleanup);

test('live paused commands remain separate and invoke only the supplied active-run callback', () => {
  const onStep=vi.fn(), onToggle=vi.fn(), onStop=vi.fn();
  render(<RunControls busy={false} live status="paused" {...{onStep,onToggle,onStop}}/>);
  expect(within(screen.getByRole('group',{name:'Live simulation'})).getByText('Live simulation')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Step'}));
  expect(onStep).toHaveBeenCalledTimes(1);expect(onToggle).not.toHaveBeenCalled();expect(onStop).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Run'}));fireEvent.click(screen.getByRole('button',{name:'Stop run'}));
  expect(onToggle).toHaveBeenCalledTimes(1);expect(onStop).toHaveBeenCalledTimes(1);
});

test('saved Replay exposes visible playback labels even with a dense scale or no playable steps',()=>{
  const {frame}=createWorkbenchFixture();
  const historical={...frame,tick:3};
  const actions={onSeek:vi.fn(),onToggle:vi.fn(),onPause:vi.fn(),onRecords:vi.fn()};
  const {rerender}=render(<ReplayStrip {...actions} frame={historical} view="truth" latest={4} requested={3} pending={false} playing={false}/>);
  const replay=screen.getByRole('region',{name:'Saved replay'});
  const controls=within(replay).getByRole('group',{name:'Saved replay controls'});
  const playback=(name:string,label=name)=>{
    const button=within(controls).getByRole('button',{name});
    expect(button.textContent?.trim()).toBe(label);
    return button as HTMLButtonElement;
  };
  expect(document.getElementById(replay.getAttribute('aria-describedby')!)?.textContent).toBe('Updates the workspace. No simulation or model calls.');
  fireEvent.click(playback('Play replay'));
  expect(actions.onToggle).toHaveBeenCalledOnce();
  expect(actions.onSeek).not.toHaveBeenCalled();
  rerender(<ReplayStrip {...actions} frame={historical} view="truth" latest={4} requested={3} pending={false} playing/>);
  expect(playback('Pause replay').disabled).toBe(false);
  rerender(<ReplayStrip {...actions} frame={frame} view="truth" latest={4} requested={null} pending={false} playing={false}/>);
  expect(playback('Restart replay from step 0','Restart replay').disabled).toBe(false);
  rerender(<ReplayStrip {...actions} frame={{...frame,tick:0}} view="truth" latest={0} requested={null} pending={false} playing={false}/>);
  expect(playback('Play replay').disabled).toBe(true);
});
test('running disables Step while Pause and Stop remain available; busy/non-live gates suppress every command', () => {
  const handlers={onStep:vi.fn(),onToggle:vi.fn(),onStop:vi.fn()};
  const app=render(<RunControls busy={false} live status="running" {...handlers}/>);
  expect((screen.getByRole('button',{name:'Step'}) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole('button',{name:'Step'}));fireEvent.click(screen.getByRole('button',{name:'Pause'}));
  expect(handlers.onStep).not.toHaveBeenCalled();expect(handlers.onToggle).toHaveBeenCalledTimes(1);
  for(const state of [{busy:true,live:true,status:'paused'},{busy:false,live:false,status:'completed'},{busy:false,live:false,status:'paused'}]) {
    Object.values(handlers).forEach(f=>f.mockClear());app.rerender(<RunControls {...state} {...handlers}/>);
    for(const button of screen.getAllByRole('button')) {expect((button as HTMLButtonElement).disabled).toBe(true);fireEvent.click(button);}
    Object.values(handlers).forEach(f=>expect(f).not.toHaveBeenCalled());
  }
});

test('App binds live commands to existing endpoints; saved Replay makes no execution request; configuration and routes remain reachable', async()=>{
  const {act}=await import('react');
  const {default:App}=await import('../src/App');
  const {createWorkbenchFixture,TEST_RUN_ID}=await import('./fixtures/workbench.mock');
  const fixture=createWorkbenchFixture();let run={...fixture.run,status:'paused' as typeof fixture.run.status};
  const posts:{path:string;body:unknown}[]=[];
  vi.spyOn(window,'scrollTo').mockImplementation(()=>{});vi.useFakeTimers();vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT',true);window.history.replaceState(null,'',`/?run=${TEST_RUN_ID}`);
  vi.stubGlobal('fetch',vi.fn<typeof fetch>(async(input,init)=>{
    const url=new URL(String(input),window.location.origin);const method=init?.method??'GET';const reply=(data:unknown)=>new Response(JSON.stringify(data),{status:200});
    if(url.pathname==='/api/runs'&&method==='GET')return reply([run]);
    if(url.pathname==='/api/capabilities')return reply(fixture.capabilities);
    if(url.pathname==='/api/configs/validate')return reply(fixture.config);
    if(url.pathname===`/api/runs/${TEST_RUN_ID}/frame`)return reply({...fixture.frame,tick:Number(url.searchParams.get('tick')??4)});
    if(method==='POST'&&url.pathname.startsWith(`/api/runs/${TEST_RUN_ID}/`)) {
      posts.push({path:url.pathname,body:init?.body?JSON.parse(String(init.body)):undefined});
      const command=url.pathname.split('/').at(-1);run={...run,status:command==='start'?'running':command==='stop'?'stopped':'paused'};return reply(run);
    }
    throw Error('Unexpected request '+method+' '+url.pathname);
  }));
  try {
    await act(async()=>{render(<App/>);await vi.advanceTimersByTimeAsync(250);});
    expect(screen.getAllByRole('combobox',{name:'Knowledge view'})).toHaveLength(1);
    const live=within(screen.getByRole('group',{name:'Live simulation'}));
    const replay=within(screen.getByRole('group',{name:'Saved replay controls'}));
    expect(replay.queryByRole('button',{name:'Step'})).toBeNull();
    expect(live.queryByRole('button',{name:/restart replay/i})).toBeNull();
    await act(async()=>{fireEvent.click(replay.getByRole('button',{name:'Restart replay from step 0'}));});
    expect(posts).toHaveLength(0);fireEvent.click(replay.getByRole('button',{name:'Pause replay'}));
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Latest'}));});expect(posts).toHaveLength(0);
    await act(async()=>{fireEvent.click(live.getByRole('button',{name:'Step'}));});
    expect(posts.at(-1)).toEqual({path:`/api/runs/${TEST_RUN_ID}/step`,body:{overrides:{}}});
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Run'}));});expect(posts.at(-1)?.path).toBe(`/api/runs/${TEST_RUN_ID}/control/start`);
    expect((screen.getByRole('button',{name:'Step'}) as HTMLButtonElement).disabled).toBe(true);
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Pause'}));});expect(posts.at(-1)?.path).toBe(`/api/runs/${TEST_RUN_ID}/control/pause`);
    fireEvent.click(screen.getByRole('button',{name:'New environment'}));expect(screen.getByText('New environment configuration')).toBeTruthy();fireEvent.click(screen.getByRole('button',{name:'Close configuration'}));
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Stop run'}));});expect(posts.at(-1)?.path).toBe(`/api/runs/${TEST_RUN_ID}/control/stop`);
    expect((screen.getByRole('button',{name:'Run'}) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole('button',{name:/^Run history/}));expect(window.location.search).toContain('page=runs');
    expect(screen.getByRole('textbox',{name:'Search saved runs'})).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:/^Results/}));expect(window.location.search).toContain('page=results');expect(screen.getByRole('link',{name:'All metrics CSV'})).toBeTruthy();
  } finally {cleanup();vi.clearAllTimers();vi.useRealTimers();vi.unstubAllGlobals();window.history.replaceState(null,'','/');}
});
