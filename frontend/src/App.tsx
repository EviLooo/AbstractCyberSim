import {seconds,pricedDollars,actorDollars} from './formatMetrics';
import {hierarchyLabel} from './HierarchySettings';
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

import { Activity, ArrowDownToLine, ArrowRight, Braces, ChevronRight, CircleHelp, FlaskConical, FolderOpen, GitBranch, Layers3, Network as NetworkIcon, Pause, Play, Plus, Radio, Settings2, Shield, SkipForward, Square, Trash2, Upload, Users, X } from 'lucide-react';
import Network from './Network';
import type {ComplexityPreset} from './ComplexityEditor';
import ExperimentPlanner from './experiments/ExperimentPlanner';
import EpisodeSettings from './EpisodeSettings';
import ContextBar from './ContextBar';
import InvestigationPanel from './InvestigationPanel';
import LLMUsage from './LLMUsage';
import WorkbenchLayout,{MapWorkspace} from './laboratory/WorkbenchLayout';
import {actionTargetLabel} from './laboratory/presentation';
import RunControls from './laboratory/RunControls';
import ReplayStrip from './laboratory/ReplayStrip';
import LaboratoryInfo from './laboratory/LaboratoryInfo';
import CaseFileHeader from './laboratory/CaseFileHeader';
import {focusedAction,recordedMapTarget} from './laboratory/networkContext';
import {actorTarget,recordKey} from './investigationNavigationProjection';
import {InvestigationNavigationProvider,useInvestigationNavigation} from './InvestigationNavigation';
import HelpDialog from './ui/HelpDialog';
import HostInspector from './laboratory/HostInspector';
import {hostSummary,nodeLabel,shortZoneLabel} from './laboratory/nodeLabels';
import SimpleSetup from './SimpleSetup';
import RunOverview, {LoadingAgentRail} from './RunOverview';
import SavedConfiguration from './SavedConfiguration';
import DeleteEnvironment from './DeleteEnvironment';
import { readLocation, writeLocation } from './location';
import { projectNetwork, projectSummary } from './projection';
import { api, downloadJson } from './api';
import {displayName,agentName,runStatus} from './language';
import WorkbenchShell from './ui/WorkbenchShell';
import SimulationWelcome from './ui/SimulationWelcome';
import RunHistory from './ui/RunHistory';
import ComparisonSummary from './ui/ComparisonSummary';
import ResultsWorkspace from './ui/ResultsWorkspace';
import type { EpisodeConfig, Frame, Proposal, Run, Action } from './types';

type Page = 'laboratory' | 'experiments' | 'runs' | 'results';
type NumericBounds = {minimum?:number;maximum?:number};
type Capabilities = { episode_schema?: {$defs?:Record<string,{properties?:Record<string,NumericBounds>}>}; default_config: EpisodeConfig; engine_interpreter_available: boolean; setup_error?: string; profiles: { id: string; name: string; qualification: string;complexity_presets?:ComplexityPreset[];complexity_modules?:{id:string;version:string;qualification:string}[];default_config?:EpisodeConfig;targets?:string[];defenders?:string[];engine_interpreter_available?:boolean;setup_error?:string }[] };
const terminal = ['completed', 'stopped', 'errored', 'interrupted'];
const actions = ['Sleep', 'DiscoverRemoteSystems', 'DiscoverNetworkServices', 'ExploitRemoteService', 'PrivilegeEscalate'];

function Status({ value }: { value: string }) { return <span className={'status ' + value}><i/>{displayName(value)}</span>; }


export default function App() {
  const restored = useRef(readLocation(window.location.search)).current;
  const [page, setPage] = useState<Page>(restored.page);
  useEffect(()=>{window.scrollTo({top:0,behavior:'auto'});},[page]);
  const [connected, setConnected] = useState(false);
  const [connectionError, setConnectionError] = useState('');
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [config, setConfig] = useState<EpisodeConfig | null>(null);
  const [resolvedConfig, setResolvedConfig] = useState<EpisodeConfig | null>(null);
  const [configError, setConfigError] = useState('');
  const [runs, setRuns] = useState<Run[]>([]);
  const [activeId, setActiveId] = useState<string | null>(restored.run);
  // Settling a request and accepting a display frame are different events.
  // A slow/missing historical step must not blank the last accepted snapshot.
  const [frameLoad,setFrameLoad]=useState<{key:string;runId:string;accepted:{key:string;data:Frame}|null;error:string|null}|null>(null);
  const [frameRevision,setFrameRevision]=useState(0);
  const [scopeNotice,setScopeNotice]=useState<string|null>(null);
  const [replayTick, setReplayTick] = useState<number | null>(restored.tick);
  const [graphMode, setGraphMode] = useState<'network' | 'team'>(restored.mode);
  const [view, setView] = useState(restored.view);
  const [selected, setSelected] = useState<string | null>(restored.selection);
  const [agentFocus,setAgentFocus]=useState<string|null>(restored.focus??(restored.selection&&/^Red_[0-7]$/.test(restored.selection)?restored.selection:null));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [resumeBudget, setResumeBudget] = useState<{runId:string;current:number;total:number}|null>(null);
  const [showConfig, setShowConfig] = useState(false);
  const [configurationRun, setConfigurationRun] = useState<Run | null>(null);
  const [runToDelete, setRunToDelete] = useState<Run | null>(null);
  const [deleteNotice, setDeleteNotice] = useState('');
  const [showHelp, setShowHelp] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [actionChoice,setActionChoice]=useState<{frame:Frame;view:string;runId:string;selection:string|null;index:number}|null>(null);
  const [inspectorRequest,setInspectorRequest]=useState(0);
  const [showJson, setShowJson] = useState(false);
  const [jsonText, setJsonText] = useState('');
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<Record<string, unknown> | null>(null);
  const [manualActor, setManualActor] = useState('Red_0');
  const [manualSession, setManualSession] = useState(0);
  const [manualAction, setManualAction] = useState('DiscoverRemoteSystems');
  const [manualTarget, setManualTarget] = useState('');
  const [researchManual, setResearchManual] = useState<Proposal|null>(null);
  const [replayPlaying, setReplayPlaying] = useState(false);
  const replayTimer=useRef<number|null>(null);
  const importInput = useRef<HTMLInputElement>(null);
  const requestSequence = useRef(0);
  const runsRevision = useRef(0);
  const savedRunsTitle = useRef<HTMLHeadingElement>(null);
  const normalRuns = runs.filter(run=>!run.batch_id);
  const active = runs.find(r => r.id === activeId) || null;
  const select = useCallback((id: string|null) => {
    setSelected(id);
    if(id===null)setAgentFocus(null);
  }, []);
  const selectStoryAgent=useCallback((id:string)=>{
    setSelected(id);
    setAgentFocus(id==='Coordinator'?null:id);
  },[]);
  function clearAgentFocus(){if(selected===agentFocus)setSelected(null);setAgentFocus(null);}

  const shouldPoll=!!capabilities&&runs.some(run=>run.status==='running');
  const frameKey=JSON.stringify([activeId,replayTick,replayTick===null?active?.tick:null,active?.status,frameRevision]);
  const accepted=frameLoad?.runId===activeId?frameLoad?.accepted:null;
  const frame=accepted?.data??null;
  const framePending=!!activeId&&frameLoad?.key!==frameKey;
  const frameError=frameLoad?.key===frameKey?frameLoad.error:null;
  const currentFrame=!framePending&&!frameError?frame:null;
  const focus=frame&&agentFocus&&Object.hasOwn(frame.private_views,agentFocus)?agentFocus:null;
  const recordNavigation=useInvestigationNavigation(frame,view,activeId,selected,JSON.stringify([frameKey,page,graphMode,focus]));
  const selectedActionIndex=actionChoice&&frame===actionChoice.frame&&view===actionChoice.view&&activeId===actionChoice.runId&&selected===actionChoice.selection&&page==='laboratory'&&frame?.actions?.[actionChoice.index]&&(view==='truth'||frame.actions[actionChoice.index].actor===view)&&(!focus||frame.actions[actionChoice.index].actor===focus)?actionChoice.index:null;
  const selectedActionRecord=selectedActionIndex===null?null:frame!.actions[selectedActionIndex];
  const mapAction=selectedActionRecord??focusedAction(frame,view,focus);
  const mapTarget=recordedMapTarget(frame,view,mapAction);
  const actionTarget=mapTarget?.host??null;
  function selectAction(action:Action,index:number){if(!frame||!activeId||frame.actions[index]!==action||(view!=='truth'&&action.actor!==view)||(focus&&action.actor!==focus))return;recordNavigation.clear();setActionChoice({frame,view,runId:activeId,selection:selected,index});}
  useEffect(()=>{setActionChoice(null);},[frame,view,activeId,selected,focus,page]);
  const seekReplayTick=useCallback((tick:number|null)=>{
    requestSequence.current+=1;
    setFrameRevision(value=>value+1);
    setReplayTick(tick);
  },[]);
  const pauseReplay=useCallback(()=>{
    if(replayTimer.current!==null)window.clearTimeout(replayTimer.current);
    replayTimer.current=null;
    setReplayPlaying(false);
  },[]);
  function toggleReplay(){
    if(replayPlaying){pauseReplay();return;}
    if(!active||active.tick<1)return;
    if(frameError)seekReplayTick(replayTick);
    else if(currentFrame?.tick===active.tick)seekReplayTick(0);
    setReplayPlaying(true);
  }
  function changeScope(next:string){if(next===view)return;setView(next);select(null);setScopeNotice(next);}

  const applyCapabilities = useCallback((data:Capabilities) => {
    const researchDefault=data.profiles.find(p=>p.id==='enterprise_cc4_research')?.default_config ?? data.default_config;
    setCapabilities(data); setConfig(c => c || {...researchDefault,team:{...researchDefault.team,workers:1,architecture:'independent'}});

  },[]);

  useEffect(() => {
    let alive = true;
    let initializing=false;
    let refreshSequence=0;
    let settledSequence=0;
    const refresh = async () => {
      if(initializing)return;
      initializing=!capabilities;
      const sequence=++refreshSequence;
      const revision = runsRevision.current;
      // A newer issued request does not invalidate a response. Only a newer
      // settled response, a run revision or unmount can make it obsolete.
      const canSettle=()=>alive && revision===runsRevision.current && sequence>=settledSequence;
      try {
        const data = await api<Run[]>('/runs?scope=all');
        if (canSettle()) { settledSequence=sequence; setRuns(data); setConnected(true); setConnectionError(''); }
        if (!capabilities) { const info = await api<Capabilities>('/capabilities'); if (canSettle()) { settledSequence=sequence; applyCapabilities(info); } }
      } catch(e) { if (canSettle()) { settledSequence=sequence; setConnected(false); setConnectionError(e instanceof Error ? e.message : String(e)); } }
      finally { initializing=false; }
    };
    const refreshVisible=()=>{if(document.visibilityState!=='hidden')void refresh();};
    if(!capabilities)void refresh();
    const timer=window.setInterval(refreshVisible,shouldPoll||!capabilities?1000:30000);
    document.addEventListener('visibilitychange',refreshVisible);
    window.addEventListener('focus',refreshVisible);
    return () => {
      alive=false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange',refreshVisible);
      window.removeEventListener('focus',refreshVisible);
    };
  }, [capabilities,applyCapabilities,shouldPoll]);

  useEffect(() => {
    if (!connected || !activeId || active) return;
    let alive=true;
    api<Run>(`/runs/${activeId}`).then(run=>{if(alive&&run.id!==activeId){setActiveId(run.id);setReplayTick(null);setError('');}}).catch(()=>{});
    return()=>{alive=false;};
  },[connected,activeId,active]);

  useEffect(() => {
    // A cold deep link has no tick/status until the list resolves.
    // Wait for that metadata so it cannot invalidate a duplicate download.
    if (!activeId || !active) return;
    const sequence=++requestSequence.current;
    api<Frame>(`/runs/${activeId}/frame${replayTick===null?'':'?tick='+replayTick}`).then(data=>{
      if(requestSequence.current!==sequence)return;
      if(!Number.isInteger(data.tick)||data.tick<0||(replayTick!==null&&data.tick!==replayTick))throw new Error('Saved frame does not match the requested tick');
      setFrameLoad({key:frameKey,runId:activeId,accepted:{key:frameKey,data},error:null});
    }).catch(e=>{
      if(requestSequence.current!==sequence)return;
      setFrameLoad(previous=>({key:frameKey,runId:activeId,accepted:previous?.runId===activeId?previous.accepted:null,error:e instanceof Error?e.message:String(e)}));
    });
    return()=>{requestSequence.current++;};
  },[frameKey]);


  useEffect(()=>{
    if(!replayPlaying||!active||framePending)return;
    if(frameError){pauseReplay();return;}
    if(!currentFrame)return;
    if(currentFrame.tick>=active.tick){pauseReplay();return;}
    // Advance only after an accepted frame, never from an outstanding seek.
    const timer=window.setTimeout(()=>{
      if(replayTimer.current!==timer)return;
      replayTimer.current=null;
      seekReplayTick(currentFrame.tick+1);
    },500);
    replayTimer.current=timer;
    return ()=>{
      window.clearTimeout(timer);
      if(replayTimer.current===timer)replayTimer.current=null;
    };
  },[replayPlaying,active?.tick,currentFrame,framePending,frameError,pauseReplay,seekReplayTick]);

  useEffect(() => {
    const query = writeLocation({page,run:activeId,tick:replayTick,mode:graphMode,view,selection:selected,focus:agentFocus});
    window.history.replaceState(null,'',window.location.pathname + query);
  }, [page,activeId,replayTick,graphMode,view,selected,agentFocus]);

  useEffect(() => {
    if (currentFrame && view !== 'truth' && !currentFrame.private_views[view]) { setView(Object.keys(currentFrame.private_views)[0] || 'unavailable'); select(null);setScopeNotice(Object.keys(currentFrame.private_views)[0] || 'unavailable'); }
  }, [currentFrame,view]);

  useLayoutEffect(()=>{
    if(frame&&agentFocus&&!Object.hasOwn(frame.private_views,agentFocus))setAgentFocus(null);
  },[frame,agentFocus]);

  useLayoutEffect(()=>{
    if(!frame || !active || selected===null)return;
    // Validate the accepted scope's entity union, not one graph mode. The
    // Organization actor inventory is structural; this grants no record access.
    const hostAvailable=projectNetwork(frame,view).hosts.some(host=>host.id===selected);
    const actorAvailable=Object.hasOwn(frame.private_views,selected);
    const coordinatorAvailable=selected==='Coordinator' && active?.architecture==='hierarchy';
    if(!hostAvailable && !actorAvailable && !coordinatorAvailable)setSelected(null);
  },[frame,view,selected,active?.architecture]);

  useEffect(() => {
    setResolvedConfig(null); setConfigError('');
    if (!config) return;
    let alive = true;
    const timer = window.setTimeout(() => api<EpisodeConfig>('/configs/validate','POST',config).then(value => { if (alive) setResolvedConfig(value); }).catch(e => { if (alive) setConfigError(e.message); }),200);
    return () => { alive = false; clearTimeout(timer); };
  }, [config]);

  async function perform(task: () => Promise<unknown>) { setBusy(true); setError(''); try { await task(); } catch (e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); } }
  const configurationReady = !!resolvedConfig && JSON.stringify(config) === JSON.stringify(resolvedConfig);
  async function createRun() {
    if (!resolvedConfig || !configurationReady) return;
    await perform(async () => { const created = await api<Run>('/runs', 'POST', resolvedConfig); runsRevision.current+=1; setRuns(r => [created, ...r.filter(run => run.id !== created.id)]); setActiveId(created.id); setFrameLoad(null);setFrameRevision(value=>value+1); setReplayTick(null); select(null); setView('truth');setScopeNotice(null);setReplayPlaying(false); setShowConfig(false); setShowAdvanced(false); });
  }
  async function control(command: string, body?: unknown) {
    if (!active) return;
    await perform(async () => { const changed = await api<Run>(`/runs/${active.id}/${command === 'step' ? 'step' : 'control/' + command}`, 'POST', body ?? (command === 'step' ? { overrides: {} } : undefined)); runsRevision.current+=1; setRuns(r => r.map(item => item.id === changed.id ? changed : item)); seekReplayTick(null); });
  }
  async function resumeCheckpoint(tokenBudget?:number) {
    if (!active) return;
    const tick = active.checkpoint_tick;
    if (tick == null) return;
    if(active.termination_reason==='token_budget'&&tokenBudget===undefined){
      await perform(async()=>{const saved=await api<EpisodeConfig>(`/runs/${active.id}/config`);const current=active.token_allowance??saved.cognition.max_team_tokens;setResumeBudget({runId:active.id,current,total:Math.min(10000000,current+1000000)});});
      return;
    }
    await perform(async () => {
      const continued = await api<Run>(`/runs/${active.id}/resume?tick=${tick}${tokenBudget===undefined?'':'&token_budget='+tokenBudget}`, 'POST');
      runsRevision.current+=1;
      setRuns(runs => runs.map(run => run.id === continued.id ? continued : run));
      setResumeBudget(null);
      openRun(continued);

    });
  }
  function openRun(run: Run) { requestSequence.current+=1;setActiveId(run.id); setReplayTick(null); select(null); setFrameLoad(null);setFrameRevision(value=>value+1); setView('truth');setScopeNotice(null); setReplayPlaying(false); setShowAdvanced(false); setPage('laboratory'); }
  function forgetDeletedRun(id: string) {
    runsRevision.current += 1;
    setRuns(current => current.filter(run => run.id !== id));
    if (compareIds.includes(id)) {
      setCompareIds(ids => ids.filter(selected => selected !== id));
      setComparison(null);
    }
    if (activeId === id) {
      requestSequence.current += 1;
      setActiveId(null);
      setFrameLoad(null);setFrameRevision(value=>value+1);
      setReplayTick(null);
      setReplayPlaying(false);
      select(null);
      setView('truth');setScopeNotice(null);
    }
    setDeleteNotice('Environment moved to local trash.');
    requestAnimationFrame(() => savedRunsTitle.current?.focus());
  }
  function showConfigJson() { setJsonText(JSON.stringify(config, null, 2)); setShowJson(true); }
  const workerIds = frame ? Object.keys(frame.private_views) : [];
  const visibleIds = frame ? new Set(projectNetwork(frame,view).hosts.map(h => h.id)) : new Set<string>();
  const selectedHost = frame?.truth.hosts.find(h => h.id === selected && visibleIds.has(h.id));
  const selectedAgent = selected && (view === 'truth' || view === selected) && frame?.private_views[selected];
  const actorView = frame?.private_views[view];
  const selectedProjection=selectedHost&&frame?projectNetwork(frame,view):null;
  const visibleHost=selectedProjection?.hosts.find(h=>h.id===selectedHost?.id);
  const visibleZone=selectedProjection?.zones.find(z=>z.id===visibleHost?.subnet);
  const identity=frame&&visibleHost?nodeLabel(frame,view,visibleHost,visibleZone?shortZoneLabel(visibleZone.label):undefined):null;
  const selectedLabel=selectedHost?(identity?hostSummary(identity):null):(selectedAgent||focus===selected&&!!focus)?`${agentName(selected!)} · ${selected}`:selected==='Coordinator'&&view==='truth'?'Coordinator':null;
  const summary = frame && (view==='truth' || frame.private_views[view]) ? projectSummary(frame,view) : null;
  const manualView = currentFrame?.private_views[manualActor];
  const manualControllers = manualView?.native.sessions.filter(s=>s.active&&s.controller) ?? [];
  const sourceSession = manualControllers.some(s=>Number(s.id)===manualSession) ? manualSession : Number(manualControllers[0]?.id ?? 0);
  const possibleTargets = manualAction === 'DiscoverRemoteSystems' ? manualView?.native.known.subnet : ['PrivilegeEscalate','EstablishPivot'].includes(manualAction) ? manualView?.native.known.hostname : manualView?.native.known.ip_address;
  const checkpointAvailable=active?.checkpoint_tick!=null;
  const resumable=!!active&&checkpointAvailable&&!['running','paused','ready'].includes(active.status)&&!(active.status==='completed'&&!active.error);
  const live = active && (!active.batch_id || active.resumed_from_tick != null) && !terminal.includes(active.status);

  const selectedProfile = capabilities?.profiles.find(p => p.id === config?.scenario.profile);
  const advancedConfigFields = config && <>
    <EpisodeSettings config={config} onChange={setConfig} profiles={capabilities?.profiles} episodeSchema={capabilities?.episode_schema}/>
    <div className="config-actions"><button className="text-button" onClick={showConfigJson}><Braces size={14}/> All settings / JSON</button><button className="text-button" disabled={!configurationReady} onClick={() => resolvedConfig && downloadJson(resolvedConfig, 'episode-config.json')}><ArrowDownToLine size={14}/> Export</button><button className="text-button" onClick={() => importInput.current?.click()}><Upload size={14}/> Import</button></div>
    <details className="resolved-settings"><summary>Resolved settings before initialization</summary><pre>{configurationReady ? JSON.stringify(resolvedConfig,null,2) : 'Waiting for a valid configuration…'}</pre></details>

  </>;
  const configEditor = config && <>
    <SimpleSetup config={config} onChange={setConfig}/>
    <details className="advanced-settings"><summary>Advanced settings</summary><div className="advanced-settings-body">{advancedConfigFields}</div></details>
    {configError && <p role="alert" className="error-text">{configError}</p>}
    <button className="primary full" onClick={createRun} disabled={busy || !configurationReady || !(selectedProfile?.engine_interpreter_available ?? capabilities?.engine_interpreter_available)}><Plus size={16}/> Create environment</button>
    <p className="field-hint">Creates a paused world. Actions begin only when you press Step or Run.</p>
  </>;


  return <WorkbenchShell page={page} onNavigate={setPage} runs={normalRuns} onOpenRun={openRun} connected={connected} onHelp={()=>setShowHelp(true)}>
      {connectionError && <div className="error-banner" role="status">Service connection lost. This page will reconnect; the selected saved frame stays in the URL.</div>}
      {error && <div className="error-banner" role="alert">{error}<button onClick={() => setError('')} aria-label="Dismiss error"><X size={16}/></button></div>}
      {page === 'laboratory' && <>
        <div className="page-heading"><div className="heading-row"><div><h1>{active ? active.name : 'Simulation'}</h1><p>{active ? 'Follow the goal, the agents, and their progress.' : 'Configure a team. Initialize a world. Follow every action through the simulation.'}</p></div><div className="environment-heading-actions">{active && <button className="secondary" onClick={() => setConfigurationRun(active)}><Braces size={16} aria-hidden="true"/> View configuration</button>}<button className="secondary" onClick={() => setShowConfig(true)}><Settings2 size={16}/>{active ? 'New environment' : 'Configuration'}</button></div></div></div>
        {!active && <><aside className="r4-saved-entry" aria-label="Open the saved investigation workspace"><strong>Inspect an existing saved simulation</strong><p>The map, agents and Case File appear when you open a saved run. Opening replay does not start or resume execution. Experiment-owned runs remain inside their tests.</p><div><button className="secondary" onClick={()=>setPage('runs')}>Open Run history</button><button className="secondary" onClick={()=>setPage('experiments')}>Open Experiments</button></div></aside><div className="onboarding-layout"><section className="setup-panel"><div className="panel-heading"><Settings2 size={16}/><h2>Environment setup</h2><span>01</span></div><div className="setup-body">{configEditor}</div></section><SimulationWelcome onPlan={()=>setPage('experiments')}/></div></>}
        {active && <InvestigationNavigationProvider value={recordNavigation}><div className="laboratory-workbench r4-laboratory">
          <div className="run-toolbar"><div className="run-tags"><Status value={runStatus(active)}/><span><Users size={14}/>{active.workers} {active.workers===1?'agent':'agents'}</span><span>{active.architecture==='hierarchy'?'Coordinator-led team · '+hierarchyLabel(active.hierarchy_mode):displayName(active.architecture)}</span><span>{frame ? (frame.cognition.is_llm?(frame.cognition.provider==='openai'?'OpenAI model':'Local AI model'):'Programmed rules') : 'Saved cognition loading'}</span>{active.resumed_from_tick!=null&&<span className="chip">Continued from step {active.resumed_from_tick}</span>}{active.token_allowance!=null&&<span className="chip">Token allowance {active.token_allowance.toLocaleString()}</span>}{active.parent_run_id&&<span className="chip">Resumed from step {active.parent_tick}</span>}{active.batch_id&&<span className="chip">Managed in Experiment planner</span>}{active.manual_intervention&&<span className="manual-chip">Manually changed</span>}</div><div className="run-buttons">{active.checkpoint_tick != null && <button className="secondary" disabled={busy||!resumable} onClick={()=>resumeCheckpoint()}>Resume this run from step {active.checkpoint_tick}</button>}<RunControls busy={busy} live={!!live} status={active.status} onStep={()=>control('step')} onToggle={()=>control(active.status==='running'?'pause':'start')} onStop={()=>control('stop')}/><LaboratoryInfo/></div></div>
          <ContextBar compact view={view} workers={workerIds} loadedTick={frame?.tick??null} latestTick={active.tick} requestedTick={replayTick} pending={framePending} error={frameError} selectedLabel={selectedLabel} hasSelection={selected!==null} notice={scopeNotice} onScopeChange={changeScope} onClear={()=>select(null)} onDismissNotice={()=>setScopeNotice(null)}/>
          <section className="laboratory-summary" aria-label="Saved step operational summary">
            <div><span>{view==='truth'?'Controlled Hosts':'Own Controlled Hosts'}</span><strong>{framePending && !frame ? 'Loading…' : summary?.hosts ?? 'Not recorded'}</strong><small>{view==='truth'?'Current access':'Selected worker’s recorded access'}</small></div>
            <div><span>{view==='truth'?'Delivered Messages':'Own Delivered Messages'}</span><strong>{framePending && !frame ? 'Loading…' : summary?.messages ?? 'Not recorded'}</strong><small>{view==='truth'?'By this step':'Delivered to this inbox by this step'}</small></div>
            <section className="casefile-usage" aria-label="Usage accounting"><details><summary>Usage accounting</summary><LLMUsage frame={frame} view={view}/></details></section>
          </section>
          <WorkbenchLayout story={framePending && !frame ? <LoadingAgentRail count={view==='truth' ? active.workers + Number(active.architecture==='hierarchy') : 1}/> : frame && <RunOverview rail coordinator={active.architecture==='hierarchy'} supportsWorkerObjectives={active.architecture==='hierarchy'&&(active.hierarchy_mode==='objectives_v2'||active.hierarchy_mode==='pr4_v2')} frame={frame} view={view} runStatus={runStatus(active)} selected={focus??selected} onSelect={selectStoryAgent} onSelectTarget={id=>{setGraphMode('network');select(id);}}/>} graph={<MapWorkspace replay={<ReplayStrip frame={frame} view={view} focus={focus} latest={active.tick} requested={replayTick} pending={framePending} unavailable={!!frameError} playing={replayPlaying} onSeek={seekReplayTick} onPause={pauseReplay} onToggle={toggleReplay} onRecords={actor=>{const target=actorTarget(frame,view,actor,'action');if(target)recordNavigation.navigate(target);}}/>} header={<div className="network-header"><div className="segmented"><button aria-pressed={graphMode==='network'} className={graphMode === 'network' ? 'active' : ''} onClick={() => setGraphMode('network')}><NetworkIcon size={15}/> Network</button><button aria-pressed={graphMode==='team'} className={graphMode === 'team' ? 'active' : ''} onClick={() => setGraphMode('team')}><Users size={15}/> Organization</button></div></div>}><div className="graph-context"><span>{view === 'truth' ? 'Full network, including computers agents have not discovered' : 'Only what this agent has discovered'}</span><span>{graphMode === 'network' ? 'Connections do not guarantee access' : frame?.communication_topology?'Lines show saved communication links':'Lines show configuration fallback'}</span></div>{frame && <Network frame={frame} run={active} view={view} mode={graphMode} selected={graphMode==='team'?(focus??selected):selected} focus={focus} actionTarget={actionTarget} actionZone={mapTarget?.zone} targetText={frame&&mapAction?.proposal.target?actionTargetLabel(frame,view,mapAction):null} onSelect={select} onSelectActor={selectStoryAgent}/>}{!frame && <div className="graph loading" role="status">{frameError ? 'Saved state unavailable.' :
            <div className="r4-loading-state">Loading saved state…<strong>{active.name}</strong></div>}</div>}<div className="graph-legend">{graphMode==='team'?<><span>Agent{frame&&Object.keys(frame.private_views).length!==1?'s':''}{active.architecture==='hierarchy'?' · purple Coordinator':''}</span>{frame?.communication_topology&&<><span>Active communication</span>{frame.communication_topology.some(link=>!link.active)&&<span>Interrupted · red dashed</span>}</>}<span>Number = visible delivered messages · — = unavailable</span></>:<><span><i className="legend-dot muted"/>{focus?'No recorded active session':'No access'}</span><span><i className="legend-dot access"/>Basic access</span><span><i className="legend-dot privileged"/>Administrator access</span>{focus&&<span>Grey · Access not recorded</span>}<span>◇ Router</span></>}<span className="graph-tip">Click a node to inspect · scroll to zoom</span></div></MapWorkspace>
          } inspector={<CaseFileHeader frame={frame} view={view} focus={focus} onClearFocus={clearAgentFocus} selectedLabel={frame ? selectedLabel : null} selectedActor={selectedAgent?selected:null} action={selectedActionRecord} onInspector={()=>setInspectorRequest(value=>value+1)} onAction={()=>{if(selectedActionIndex!==null)recordNavigation.navigate({tab:0,keys:[recordKey('action',selectedActionIndex)],explanation:'Opened the selected saved action record. Other records remain available.'});}} onClearAction={()=>{setActionChoice(null);recordNavigation.clear();}} onNavigate={recordNavigation.navigate}/>} investigation={<InvestigationPanel frame={frame} view={view} focus={focus} runId={active.id} pending={framePending} latestSavedStep={active.tick} onSeekStep={step=>{pauseReplay();seekReplayTick(step);}} inspector={<aside className="inspector" aria-label="Case file Inspector"><div className="panel-heading"><Layers3 size={16}/><h2>Inspector</h2></div><div className="inspector-body">{!selected && <div className="inspector-start"><h3>Investigate this step</h3><p>{frame ? 'Open Actions to review this step, or select an agent or host for details.' : 'Waiting for the requested saved frame.'}</p></div>}{selectedHost&&identity&&<HostInspector host={selectedHost} identity={identity} actorView={actorView} focus={focus} truth={view==='truth'}/>}{selectedAgent && <><div className="eyebrow">PRIVATE WORKER STATE</div><h2>{agentName(selected!)} · {selected}</h2><dl><dt>Known addresses</dt><dd>{selectedAgent.native.known.ip_address.length}</dd><dt>Own sessions</dt><dd>{selectedAgent.native.sessions.length}</dd><dt>Saved inbox entries</dt><dd>{selectedAgent.inbox?.length??'Not recorded'}</dd></dl><details><summary>What this agent knows</summary><pre>{JSON.stringify(selectedAgent.native, null, 2)}</pre></details><details><summary>Delivered inbox only</summary><pre>{JSON.stringify(selectedAgent.inbox,null,2)}</pre></details></>}{selected && view !== 'truth' && (selected === 'Coordinator' || workerIds.includes(selected) && selected !== view) && <p>Choose this agent’s view or Full network to inspect its records.</p>}{selected === 'Coordinator' && view === 'truth' && <><div className="eyebrow">COGNITIVE COORDINATOR</div><h2>Coordinator responsibilities</h2><p>Assigns work to workers and receives their reports. Only delivered reports are shown.</p><details><summary>Recorded coordinator state</summary><pre>{JSON.stringify(frame?.coordinator, null, 2)}</pre></details></>}</div></aside>} selection={selected} inspectorRequest={inspectorRequest} onSelectAction={selectAction} selectedAction={selectedActionIndex}/>} />
          <section className="advanced-run"><button className="advanced-toggle" aria-expanded={showAdvanced} aria-controls="advanced-run-details" onClick={()=>setShowAdvanced(v=>!v)}><Settings2 size={16}/>{showAdvanced?'Hide advanced details':'Advanced details'}<ChevronRight className={showAdvanced?'expanded':''} size={16}/></button>
          {showAdvanced && <div id="advanced-run-details" className="advanced-run-body">
          <div className="metric-strip"><div><span>{view==='truth'?'WORLD FINGERPRINT':'PRIVATE EVIDENCE VIEW'}</span><strong className="mono small">{view==='truth' ? active.world_id?.slice(0, 12) || '—' : view}</strong></div></div>

          {live && active.purpose === 'exploration' && currentFrame && currentFrame.engine_profile !== 'enterprise_cc4_research' && <section className="manual-panel"><div><h3>Manual action</h3><p>Available in exploration mode. Manually chosen actions are recorded, and the run is left out of evaluation comparisons.</p></div><select aria-label="Manual actor" value={manualActor} onChange={e => { setManualActor(e.target.value); setManualSession(0); setManualTarget(''); }}>{workerIds.map(a => <option key={a}>{a}</option>)}</select><select aria-label="Manual action" value={manualAction} onChange={e => { setManualAction(e.target.value); setManualTarget(''); }}>{[...actions,...(manualView?.native.pivot_enabled ? ['EstablishPivot'] : [])].map(a => <option key={a}>{a}</option>)}</select><select aria-label="Owned source session" value={sourceSession} onChange={e=>setManualSession(Number(e.target.value))}>{manualControllers.map(s=><option key={String(s.id)} value={Number(s.id)}>Source {String(s.id)} · {String(s.hostname)}</option>)}</select><select aria-label="Observed target" value={manualTarget} onChange={e => setManualTarget(e.target.value)}><option value="">Choose observed target</option>{possibleTargets?.map(t => <option key={t}>{t}</option>)}</select><button className="secondary" disabled={busy || active.status === 'running' || (manualAction !== 'Sleep' && !manualTarget)} onClick={() => control('step', { overrides: { [manualActor]: { action: manualAction, session: sourceSession, target: manualTarget || null, rationale: 'Researcher manual intervention' } satisfies Proposal } })}>Apply & step</button></section>}
          {live && active.purpose==='exploration' && currentFrame?.engine_profile==='enterprise_cc4_research' && <section className="manual-panel"><div><h3>Simulated manual action</h3><p>These actions meet the basic requirements, but may still fail. Every action you choose by hand is recorded.</p></div><select aria-label="Research manual worker" value={manualActor} onChange={e=>{setManualActor(e.target.value);setResearchManual(null);}}>{workerIds.map(a=><option key={a}>{a}</option>)}</select><select aria-label="Simulated action candidate" value={researchManual?JSON.stringify(researchManual):''} onChange={e=>setResearchManual(e.target.value?JSON.parse(e.target.value):null)}><option value="">Choose own eligible action</option>{manualView?.eligible_candidates?.map((p,i)=><option key={i} value={JSON.stringify(p)}>{p.action} {p.method??p.probe??''} {p.target} - {p.source_host} {p.token_ref??''}</option>)}</select><button className="secondary" disabled={busy||active.status==='running'||!researchManual||!!manualView?.native.pending_action} onClick={()=>control('step',{overrides:{[manualActor]:researchManual}})}>Apply &amp; step</button></section>}
          {view==='truth'&&<details className="plain-notice"><summary>API cost by agent (USD estimate)</summary><p>Includes retries and coordinator requests. Unpriced or older usage shows --.</p><table><thead><tr><th>Agent</th><th>API cost</th></tr></thead><tbody>{[...workerIds,...(active.architecture==='hierarchy'?['Coordinator']:[])].map(actor=><tr key={actor}><td>{agentName(actor)}</td><td>{actorDollars(replayTick===null?active.metrics:frame?.cognition,actor)}</td></tr>)}</tbody></table></details>}
          {active.termination_reason==='token_budget'&&<p className="plain-notice">This run reached its token allowance. {resumable?'Use Resume this run in the run controls to review a new allowance and continue this checkpoint.':active.batch_id?'Resume is unavailable here. Check this run’s test in Experiments.':'This saved run has no resumable checkpoint available here.'}</p>}
          {resumeBudget?.runId===active.id&&<section className="plain-notice" aria-label="Extend token allowance"><h3>Continue this run with more token allowance</h3><p>Current allowance: {resumeBudget.current.toLocaleString()} tokens. This changes the run budget and is recorded in its history. API calls may cost money when you press Run.</p><label className="field">New total token allowance<input type="number" min={resumeBudget.current+1} max={10000000} step={100000} value={resumeBudget.total} onChange={e=>setResumeBudget({...resumeBudget,total:Number(e.target.value)})}/></label><button className="primary" disabled={busy||!Number.isSafeInteger(resumeBudget.total)||resumeBudget.total<=resumeBudget.current||resumeBudget.total>10000000} onClick={()=>resumeCheckpoint(resumeBudget.total)}>Apply allowance &amp; resume same run</button><button className="secondary" onClick={()=>setResumeBudget(null)}>Cancel</button><p>Resume prepares the checkpoint paused. Press Run afterwards to continue.</p></section>}
          {active.termination_reason && <p className="termination-note">Saved end reason: <strong>{displayName(active.termination_reason)}</strong>{active.error ? ' · ' + active.error : ''}. Saved frames remain available.</p>}
          </div>}</section>
        </div></InvestigationNavigationProvider>}
      </>}
      {page === 'experiments' && config && <ExperimentPlanner initialConfig={config} profiles={capabilities?.profiles??[]} episodeSchema={capabilities?.episode_schema} onOpenResults={()=>setPage('results')}/>}

      {page === 'runs' && <><div className="page-heading"><h1 ref={savedRunsTitle} tabIndex={-1}>Run history</h1><p>Environments created in Simulation are saved here. Experiment environments stay inside their tests in Experiments. Opening a replay makes no AI calls.</p></div>{deleteNotice && <p className="delete-environment-notice" role="status">{deleteNotice}</p>}<RunHistory runs={normalRuns} onOpen={openRun} onConfig={setConfigurationRun} onReuse={run=>perform(async()=>{setConfig(await api<EpisodeConfig>(`/runs/${run.id}/config`));setPage('laboratory');setShowConfig(true);})} onDelete={run=>{setDeleteNotice('');setRunToDelete(run);}} onCreate={()=>setPage('laboratory')}/></>}
      {page === 'results' && <><div className="page-heading"><div className="heading-row"><div><h1>Results</h1><p>Choose a saved experiment to see how its teams performed.</p></div><a className="secondary" href="/api/export/metrics.csv"><ArrowDownToLine size={16}/> All metrics CSV</a></div></div><ResultsWorkspace onPlan={()=>setPage('experiments')}><section className="results-panel"><table><thead><tr><th>Select</th><th>Run / mode</th><th>Status</th><th>Success</th><th>Tokens</th><th>Duplicates</th><th>Rejected</th></tr></thead><tbody>{runs.map(r => <tr key={r.id}><td><input type="checkbox" aria-label={'Compare ' + r.name} checked={compareIds.includes(r.id)} onChange={e => setCompareIds(ids => e.target.checked ? [...ids, r.id] : ids.filter(i => i !== r.id))}/></td><td><strong>{r.name}</strong><small>{r.architecture==='hierarchy'?hierarchyLabel(r.hierarchy_mode):displayName(r.architecture)} · {displayName(r.purpose)}{r.manual_intervention ? ' · manual' : ''}</small></td><td><Status value={runStatus(r)}/></td><td>{runStatus(r)==='completed'?(r.metrics?.success===true?'Yes':r.metrics?.success===false?'No':'Not recorded'):'Not finished'}</td><td>{r.metrics?.charged_tokens ?? '—'}</td><td>{r.metrics?.duplicate_actions ?? '—'}</td><td>{r.metrics?.rejected_decisions_total ?? r.metrics?.invalid_actions ?? '—'}</td></tr>)}{!runs.length && <tr><td colSpan={7} className="empty-cell">No results exist. No experiments have been run.</td></tr>}</tbody></table><div className="editor-footer"><button className="primary" disabled={busy || compareIds.length < 2} onClick={() => perform(async () => setComparison(await api('/analysis/compare', 'POST', { run_ids: compareIds })))}>Compare selected evaluations</button>{comparison && <button className="secondary" onClick={() => downloadJson(comparison, 'paired-analysis.json')}>Export analysis</button>}</div>{comparison && <div className="comparison-result"><ComparisonSummary value={comparison}/></div>}</section></ResultsWorkspace></>}
      <footer className="workspace-footer"><span>AbstractCyberSim / CybORG</span><span>Simulated environment · saved locally</span></footer>
    <input hidden type="file" accept=".json" ref={importInput} onChange={e => { const file = e.target.files?.[0]; if (file) perform(async () => { const imported = JSON.parse(await file.text()); if (!['1.0','2.0'].includes(imported.schema_version)) throw new Error('Import a saved environment configuration with version 1.0 or 2.0. A design-only example cannot be run.'); setConfig(await api<EpisodeConfig>('/configs/validate', 'POST', imported)); }); e.target.value = ''; }}/>
    {runToDelete && <DeleteEnvironment key={runToDelete.id} run={runToDelete} onClose={() => setRunToDelete(null)} onDeleted={forgetDeletedRun}/>}
    {configurationRun && <SavedConfiguration key={configurationRun.id} run={configurationRun} onClose={() => setConfigurationRun(null)}/>}
    {showConfig && <div className="modal-backdrop" onClick={() => setShowConfig(false)}><section className="config-modal" onClick={e => e.stopPropagation()}><div className="modal-heading"><h2>New environment configuration</h2><button className="icon-button" aria-label="Close configuration" onClick={() => setShowConfig(false)}><X size={19}/></button></div><p className="modal-description">Settings apply to a new environment; the existing run keeps its original configuration.</p><div className="setup-body">{configEditor}</div></section></div>}
    {showJson && <div className="modal-backdrop"><section className="json-modal"><div className="modal-heading"><h2>All episode settings</h2><button className="icon-button" onClick={() => setShowJson(false)} aria-label="Close JSON editor"><X size={19}/></button></div><textarea className="json-editor" aria-label="Episode JSON configuration" value={jsonText} onChange={e => setJsonText(e.target.value)}/><div className="editor-footer"><button className="primary" onClick={() => perform(async () => { const next = JSON.parse(jsonText); if (!['1.0','2.0'].includes(next.schema_version)) throw new Error('Use a saved environment configuration with version 1.0 or 2.0'); setConfig(await api<EpisodeConfig>('/configs/validate', 'POST', next)); setShowJson(false); })}>Apply configuration</button><p>Every setting is validated before applying.</p></div></section></div>}
    {showHelp&&<HelpDialog onClose={()=>setShowHelp(false)}/>}
  </WorkbenchShell>;
}
