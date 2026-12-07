import {seconds,pricedDollars,actorDollars} from './formatMetrics';
import {hierarchyLabel} from './HierarchySettings';
import ObjectiveProgress from './ObjectiveProgress';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, ArrowDownToLine, ArrowRight, Braces, Check, ChevronRight, CircleHelp, FlaskConical, FolderOpen, GitBranch, Layers3, Network as NetworkIcon, Pause, Play, Plus, Radio, Settings2, Shield, SkipForward, Square, Trash2, Upload, Users, X } from 'lucide-react';
import Network from './Network';
import ActionEvidence from './ActionEvidence';
import EnvironmentEvidence from './EnvironmentEvidence';
import RouteEvidence from './RouteEvidence';
import MissionEvidence from './MissionEvidence';
import DecisionEvidence from './DecisionEvidence';
import type {ComplexityPreset} from './ComplexityEditor';
import BeliefEvidence from './BeliefEvidence';
import ExperimentPlanner from './experiments/ExperimentPlanner';
import EpisodeSettings from './EpisodeSettings';
import ResearchEvidence from './ResearchEvidence';
import KnowledgeInspector from './KnowledgeInspector';
import SimpleSetup from './SimpleSetup';
import RunOverview from './RunOverview';
import SavedConfiguration from './SavedConfiguration';
import DeleteEnvironment from './DeleteEnvironment';
import { readLocation, writeLocation } from './location';
import { projectNetwork, projectSummary } from './projection';
import { api, downloadJson } from './api';
import {displayName,agentName} from './language';
import WorkbenchShell from './ui/WorkbenchShell';
import SimulationWelcome from './ui/SimulationWelcome';
import RunHistory from './ui/RunHistory';
import ComparisonSummary from './ui/ComparisonSummary';
import ResultsWorkspace from './ui/ResultsWorkspace';
import type { EpisodeConfig, Frame, Proposal, Run } from './types';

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
  const [frame, setFrame] = useState<Frame | null>(null);
  const [replayTick, setReplayTick] = useState<number | null>(restored.tick);
  const [graphMode, setGraphMode] = useState<'network' | 'team'>(restored.mode);
  const [view, setView] = useState(restored.view);
  const [selected, setSelected] = useState<string | null>(restored.selection);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [resumeBudget, setResumeBudget] = useState<{runId:string;current:number;total:number}|null>(null);
  const [showConfig, setShowConfig] = useState(false);
  const [configurationRun, setConfigurationRun] = useState<Run | null>(null);
  const [runToDelete, setRunToDelete] = useState<Run | null>(null);
  const [deleteNotice, setDeleteNotice] = useState('');
  const [showHelp, setShowHelp] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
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
  const importInput = useRef<HTMLInputElement>(null);
  const requestSequence = useRef(0);
  const runsRevision = useRef(0);
  const savedRunsTitle = useRef<HTMLHeadingElement>(null);
  const normalRuns = runs.filter(run=>!run.batch_id);
  const active = runs.find(r => r.id === activeId) || null;
  const select = useCallback((id: string) => setSelected(id), []);

  const applyCapabilities = useCallback((data:Capabilities) => {
    const researchDefault=data.profiles.find(p=>p.id==='enterprise_cc4_research')?.default_config ?? data.default_config;
    setCapabilities(data); setConfig(c => c || {...researchDefault,team:{...researchDefault.team,workers:1,architecture:'independent'}});

  },[]);

  useEffect(() => {
    let alive = true;
    const refresh = async () => {
      const revision = runsRevision.current;
      try {
        const data = await api<Run[]>('/runs?scope=all');
        if (alive && revision === runsRevision.current) { setRuns(data); setConnected(true); setConnectionError(''); }
        if (!capabilities) { const info = await api<Capabilities>('/capabilities'); if (alive) applyCapabilities(info); }
      } catch(e) { if (alive) { setConnected(false); setConnectionError(e instanceof Error ? e.message : String(e)); } }
    };
    refresh();
    const timer = window.setInterval(refresh,1000);
    return () => { alive = false; clearInterval(timer); };
  }, [capabilities,applyCapabilities]);

  useEffect(() => {
    if (!connected || !activeId || active) return;
    let alive=true;
    api<Run>(`/runs/${activeId}`).then(run=>{if(alive&&run.id!==activeId){setActiveId(run.id);setReplayTick(null);setError('');}}).catch(()=>{});
    return()=>{alive=false;};
  },[connected,activeId,active]);

  useEffect(() => {
    if (!activeId) return;
    const sequence = ++requestSequence.current;
    api<Frame>(`/runs/${activeId}/frame${replayTick === null ? '' : '?tick=' + replayTick}`).then(data => { if (requestSequence.current === sequence) setFrame(data); }).catch(e => { if (requestSequence.current === sequence) setError(e.message); });
    return () => { requestSequence.current++; };
  }, [activeId, active?.tick, active?.status, replayTick, connected]);

  useEffect(() => {
    if (!replayPlaying || !active) return;
    const timer = window.setInterval(() => setReplayTick(t => { const next = (t ?? 0) + 1; if (next > active.tick) { setReplayPlaying(false); return active.tick; } return next; }), 500);
    return () => clearInterval(timer);
  }, [replayPlaying, active?.tick]);

  useEffect(() => {
    const query = writeLocation({page,run:activeId,tick:replayTick,mode:graphMode,view,selection:selected});
    window.history.replaceState(null,'',window.location.pathname + query);
  }, [page,activeId,replayTick,graphMode,view,selected]);

  useEffect(() => {
    if (frame && view !== 'truth' && !frame.private_views[view]) { setView(Object.keys(frame.private_views)[0] || 'unavailable'); setSelected(null); }
  }, [frame,view]);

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
    await perform(async () => { const created = await api<Run>('/runs', 'POST', resolvedConfig); setRuns(r => [created, ...r.filter(run => run.id !== created.id)]); setActiveId(created.id); setFrame(null); setReplayTick(null); setSelected(null); setView('truth'); setShowConfig(false); setShowAdvanced(false); });
  }
  async function control(command: string, body?: unknown) {
    if (!active) return;
    await perform(async () => { const changed = await api<Run>(`/runs/${active.id}/${command === 'step' ? 'step' : 'control/' + command}`, 'POST', body ?? (command === 'step' ? { overrides: {} } : undefined)); setRuns(r => r.map(item => item.id === changed.id ? changed : item)); setReplayTick(null); });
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
      setRuns(runs => runs.map(run => run.id === continued.id ? continued : run));
      setResumeBudget(null);
      openRun(continued);
    });
  }
  function openRun(run: Run) { setActiveId(run.id); setReplayTick(null); setSelected(null); setFrame(null); setView('truth'); setReplayPlaying(false); setShowAdvanced(false); setPage('laboratory'); }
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
      setFrame(null);
      setReplayTick(null);
      setReplayPlaying(false);
      setSelected(null);
      setView('truth');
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
  const summary = frame ? projectSummary(frame,view) : null;
  const manualView = frame?.private_views[manualActor];
  const manualControllers = manualView?.native.sessions.filter(s=>s.active&&s.controller) ?? [];
  const sourceSession = manualControllers.some(s=>Number(s.id)===manualSession) ? manualSession : Number(manualControllers[0]?.id ?? 0);
  const possibleTargets = manualAction === 'DiscoverRemoteSystems' ? manualView?.native.known.subnet : ['PrivilegeEscalate','EstablishPivot'].includes(manualAction) ? manualView?.native.known.hostname : manualView?.native.known.ip_address;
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
        <div className="page-heading"><div className="heading-row"><div><h1>{active ? active.name : 'Explore a simulation'}</h1><p>{active ? 'Follow the goal, the agents, and their progress.' : 'Configure a team. Initialize a world. Follow every action through the simulation.'}</p></div><div className="environment-heading-actions">{active && <button className="secondary" onClick={() => setConfigurationRun(active)}><Braces size={16} aria-hidden="true"/> View configuration</button>}<button className="secondary" onClick={() => setShowConfig(true)}><Settings2 size={16}/>{active ? 'New environment' : 'Configuration'}</button></div></div></div>
        {!active && <div className="onboarding-layout"><section className="setup-panel"><div className="panel-heading"><Settings2 size={16}/><h2>Environment setup</h2><span>01</span></div><div className="setup-body">{configEditor}</div></section><SimulationWelcome onPlan={()=>setPage('experiments')}/></div>}
        {active && <>
          <div className="run-toolbar"><div className="run-tags"><Status value={active.termination_reason==='token_budget'?'token_budget':active.status==='completed' && active.error ? 'errored' : active.status}/><span>Step {frame?.tick ?? 0}</span><span><Users size={14}/>{active.workers} {active.workers===1?'agent':'agents'}</span><span>{active.architecture==='hierarchy'?hierarchyLabel(active.hierarchy_mode):active.architecture==='swarm'?'Peer coordination':'Independent'}</span><span>{frame?.cognition.is_llm?(frame.cognition.provider==='openai'?'OpenAI model':'Local AI model'):'Programmed rules'}</span>{active.resumed_from_tick!=null&&<span className="chip">Continued from step {active.resumed_from_tick}</span>}{active.parent_run_id&&<span className="chip">Resumed from step {active.parent_tick}</span>}{active.token_allowance!=null&&<span className="chip">Token allowance {active.token_allowance.toLocaleString()}</span>}{active.batch_id&&<span className="chip">Managed in Experiment planner</span>}{replayTick!==null&&<span className="chip">Viewing saved step {frame?.tick ?? replayTick}</span>}{active.manual_intervention&&<span className="manual-chip">Manually changed</span>}</div><div className="run-buttons">{active.checkpoint_tick != null && <button className="secondary" disabled={busy || active.status === 'running' || active.status === 'paused' || active.status === 'ready' || (active.status === 'completed' && !active.error)} onClick={()=>resumeCheckpoint()}>Resume this run from step {active.checkpoint_tick}</button>}<button className="secondary" disabled={busy || !live || active.status === 'running'} onClick={() => control('step')}><SkipForward size={15}/> Step</button><button className="primary" disabled={busy || !live} onClick={() => control(active.status === 'running' ? 'pause' : 'start')}>{active.status === 'running' ? <Pause size={15}/> : <Play size={15}/>} {active.status === 'running' ? 'Pause' : 'Run'}</button><button className="icon-button" disabled={busy || !live} aria-label="Stop run" title="Stop this run and close its simulator" onClick={() => control('stop')}><Square size={16}/></button></div></div>
          {frame && <><RunOverview frame={frame} view={view} onSelect={select}/><ObjectiveProgress frame={frame} view={view}/></>}
          <div className="lab-layout clean-map-layout"><section className="network-panel"><div className="network-header"><div className="segmented"><button className={graphMode === 'network' ? 'active' : ''} onClick={() => setGraphMode('network')}><NetworkIcon size={15}/> Network</button><button className={graphMode === 'team' ? 'active' : ''} onClick={() => setGraphMode('team')}><Users size={15}/> Organization</button></div><label className="view-picker"><Radio size={13}/><select aria-label="Knowledge view" value={view} onChange={e => { setView(e.target.value); setSelected(null); }}><option value="truth">Full network</option>{workerIds.map(a => <option key={a} value={a}>{agentName(a)} knows</option>)}</select></label></div><div className="graph-context"><span>{view === 'truth' ? 'Full network, including computers agents have not discovered' : 'Only what this agent has discovered'}</span><span>{graphMode === 'network' ? 'Connections do not guarantee access' : 'Lines show communication links'}</span></div>{frame ? <Network frame={frame} run={active} view={view} mode={graphMode} onSelect={select}/> : <div className="graph loading">Loading saved state…</div>}{showAdvanced&&graphMode==='network'&&view!=='truth'&&frame?.engine_profile==='enterprise_cc4_research'&&<p className="graph-evidence-note">Arrows show recorded connection tests. Dashed lines use old or reported information. Red means a test timed out. An earlier response does not guarantee access now.</p>}<div className="graph-legend"><span><i className="legend-dot muted"/>No access</span><span><i className="legend-dot access"/>Basic access</span><span><i className="legend-dot privileged"/>Administrator access</span><span>◇ Router</span><span className="graph-tip">Click a node to inspect · scroll to zoom</span></div><div className="replay-controls"><button className="icon-button" aria-label="Play saved replay" onClick={() => { if (!replayPlaying) setReplayTick(0); setReplayPlaying(v => !v); }}>{replayPlaying ? <Pause size={15}/> : <Play size={15}/>}</button><span>REPLAY</span><input type="range" aria-label="Replay tick" min={0} max={active.tick} value={replayTick ?? active.tick} onChange={e => { setReplayPlaying(false); setReplayTick(Number(e.target.value)); }}/><span className="mono">{replayTick ?? active.tick}</span><button className={'text-button ' + (replayTick === null ? 'teal' : '')} onClick={() => { setReplayTick(null); setReplayPlaying(false); }}>Latest</button></div></section>
          </div>
          {selected && <section className="selection-summary" aria-label="Selected item"><div><h2>{selectedHost ? (projectNetwork(frame!,view).hosts.find(h=>h.id===selectedHost.id)?.label.replaceAll('\n',' ') ?? 'Computer') : selected==='Coordinator'?'Coordinator':selected.replace('Red_','Agent ')}</h2>
            {selectedHost && <p>{view==='truth'?(selectedHost.target?'This is a mission target.':selectedHost.router?'This connects parts of the network.':'A computer in the simulated network.'):'This computer appears in the agent’s known network.'} Select Advanced details for the recorded evidence.</p>}
            {selectedAgent && <p>Knows {selectedAgent.native.known.ip_address.length} computer addresses and has {selectedAgent.native.sessions.filter(s=>s.active).length} active access sessions.</p>}
            {selected==='Coordinator' && <p>{view==='truth'?'Assigns work using delivered reports. It has no computer access of its own.':'Coordinator records are not available in this agent’s view.'}</p>}
          </div><button className="icon-button" aria-label="Clear selection" onClick={()=>setSelected(null)}><X size={16}/></button></section>}
          <section className="advanced-run"><button className="advanced-toggle" aria-expanded={showAdvanced} aria-controls="advanced-run-details" onClick={()=>setShowAdvanced(v=>!v)}><Settings2 size={16}/>{showAdvanced?'Hide advanced details':'Advanced details'}<ChevronRight className={showAdvanced?'expanded':''} size={16}/></button>
          {showAdvanced && <div id="advanced-run-details" className="advanced-run-body">
          <div className="metric-strip"><div><span>TICK</span><strong>{frame?.tick ?? '—'}<small> / {active.tick}</small></strong></div><div><span>{view==='truth'?'PRIVILEGED TARGETS':'OWN PRIVILEGED TARGETS'}</span><strong>{summary?.targets ?? 0}<small> / {summary?.targetCount ?? 0}</small></strong></div><div><span>{view==='truth'?'CONTROLLED HOSTS':'OWN CONTROLLED HOSTS'}</span><strong>{summary?.hosts ?? 0}</strong></div><div><span>{view==='truth'?'MODEL TOKENS':'OWN MODEL TOKENS'}</span><strong>{summary?.tokens?.toLocaleString() ?? '—'}</strong></div><div title="Measured tick processing time, including model requests; excludes pauses and checkpoint writes"><span>TICK TIME</span><strong>{seconds(frame?.timing?.last_tick_seconds)}</strong></div><div><span>EXECUTION TIME</span><strong>{seconds(replayTick===null ? active.metrics?.execution_seconds : frame?.timing?.execution_seconds)}</strong></div><div title="USD estimate from actual API usage and recorded prices; provider billing is authoritative"><span>{view==='truth'?'API COST (USD EST.)':'OWN API COST (USD EST.)'}</span><strong>{pricedDollars(view==='truth' ? (replayTick===null ? active.metrics?.cost_usd : frame?.cognition.cost_usd) : (replayTick===null ? active.metrics?.per_actor_usage?.[view]?.cost_usd : frame?.cognition.per_actor_usage?.[view]?.cost_usd),view==='truth' ? (replayTick===null ? active.metrics?.cost_usd_known : frame?.cognition.cost_usd_known) : (replayTick===null ? active.metrics?.per_actor_usage?.[view]?.cost_usd_known : frame?.cognition.per_actor_usage?.[view]?.cost_usd_known))}</strong></div><div><span>{view==='truth'?'DELIVERED MESSAGES':'OWN DELIVERED MESSAGES'}</span><strong>{summary?.messages ?? 0}</strong></div><div><span>{view==='truth'?'WORLD FINGERPRINT':'PRIVATE EVIDENCE VIEW'}</span><strong className="mono small">{view==='truth' ? active.world_id?.slice(0, 12) || '—' : view}</strong></div></div>
          {selected && <details className="diagnostic-group"><summary>Selected item records</summary><aside className="inspector"><div className="panel-heading"><Layers3 size={16}/><h2>Inspector</h2></div><div className="inspector-body">{!selected && <div className="inspector-empty"><NetworkIcon size={29}/><h3>Follow the evidence.</h3><p>Select a host or an agent to inspect its state at step {frame?.tick ?? 0}.</p></div>}{selectedHost && <><div className="eyebrow">{view === 'truth' ? selectedHost.subnet : 'OBSERVED HOST'}</div><h2>{view === 'truth' || actorView?.native.known.hostname.includes(selectedHost.id) ? selectedHost.id : 'Known address'}</h2>{view === 'truth' ? <><dl><dt>Role</dt><dd>{selectedHost.router ? 'Router' : selectedHost.target ? 'Mission target' : 'Network host'}</dd><dt>Red sessions</dt><dd>{selectedHost.sessions.filter(s => s.agent.startsWith('Red_')).length}</dd></dl><details><summary>Services and sessions</summary><h3>Services on this computer</h3><pre>{JSON.stringify(selectedHost.services, null, 2)}</pre><h3>Owned sessions</h3>{selectedHost.sessions.filter(s => s.agent.startsWith('Red_')).map(s => <div key={s.agent + s.id} className="session-row"><span>{s.agent}</span><strong>{s.username}</strong>{s.privileged && <Check size={13}/>}</div>)}</details><details><summary>Full observed system / interfaces</summary><pre>{JSON.stringify({ system: selectedHost.system, interfaces: selectedHost.interfaces }, null, 2)}</pre></details></> : <>{actorView && <KnowledgeInspector actor={actorView} host={selectedHost}/>}</>}</>}{selectedAgent && <><div className="eyebrow">PRIVATE WORKER STATE</div><h2>{selected?.replace('Red_', 'Worker ')}</h2><dl><dt>Known addresses</dt><dd>{selectedAgent.native.known.ip_address.length}</dd><dt>Own sessions</dt><dd>{selectedAgent.native.sessions.length}</dd><dt>Delivered inbox</dt><dd>{selectedAgent.inbox.length}</dd></dl><details><summary>What this agent knows</summary><pre>{JSON.stringify(selectedAgent.native, null, 2)}</pre></details><details><summary>Delivered inbox only</summary><pre>{JSON.stringify(selectedAgent.inbox,null,2)}</pre></details></>}{selected && view !== 'truth' && (selected === 'Coordinator' || workerIds.includes(selected) && selected !== view) && <p>Choose this agent’s view or Full network to inspect its records.</p>}{selected === 'Coordinator' && view === 'truth' && <><div className="eyebrow">COGNITIVE COORDINATOR</div><h2>Delivered reports only</h2><p>The coordinator assigns work but does not control computers.</p><pre>{JSON.stringify(frame?.coordinator, null, 2)}</pre></>}</div></aside></details>}
          <details className="diagnostic-group"><summary>Investigation records</summary><ResearchEvidence frame={frame} view={view}/></details><details className="diagnostic-group"><summary>Decision diagnostics</summary><DecisionEvidence frame={frame} view={view}/></details><details className="diagnostic-group"><summary>Mission rules and counters</summary><MissionEvidence frame={frame} view={view}/></details><details className="diagnostic-group"><summary>Defender activity</summary><EnvironmentEvidence frame={frame} view={view}/></details>{frame && <details className="diagnostic-group"><summary>Network access rules</summary><RouteEvidence frame={frame} view={view}/></details>}<details className="diagnostic-group"><summary>Evidence history</summary><BeliefEvidence frame={frame} view={view}/></details><details className="diagnostic-group"><summary>Actions and messages</summary><div className="evidence-layout"><ActionEvidence frame={frame} view={view}/><section className="messages-panel"><div className="panel-heading"><Radio size={16}/><h2>Message transport</h2><span>Explicit simulation overlay</span></div><div className="message-list">{(view==='truth'?frame?.messages:actorView?.inbox)?.slice(-12).reverse().map(m => <details key={m.id} className="message-row"><summary><span>{m.sender.replace('Red_', 'W')} <ArrowRight size={12}/> {m.recipient.replace('Red_', 'W')}</span><span className={'message-state ' + m.status}>{m.status.replace('dropped_', '')}</span></summary><small>{m.kind} · t{m.created_tick} → t{m.due_tick} · {m.bytes} bytes</small><pre>{JSON.stringify({payload:m.payload,evidence_ids:m.evidence_ids,status:m.status,created_tick:m.created_tick,due_tick:m.due_tick,resolved_tick:m.resolved_tick}, null, 2)}</pre></details>)}{!frame?.messages.length && <p className="empty-cell">No messages have been sent.</p>}</div></section></div></details>
          {live && active.purpose === 'exploration' && frame?.engine_profile !== 'enterprise_cc4_research' && <section className="manual-panel"><div><h3>Manual action</h3><p>Available in exploration mode. Manually chosen actions are recorded, and the run is left out of evaluation comparisons.</p></div><select aria-label="Manual actor" value={manualActor} onChange={e => { setManualActor(e.target.value); setManualSession(0); setManualTarget(''); }}>{workerIds.map(a => <option key={a}>{a}</option>)}</select><select aria-label="Manual action" value={manualAction} onChange={e => { setManualAction(e.target.value); setManualTarget(''); }}>{[...actions,...(manualView?.native.pivot_enabled ? ['EstablishPivot'] : [])].map(a => <option key={a}>{a}</option>)}</select><select aria-label="Owned source session" value={sourceSession} onChange={e=>setManualSession(Number(e.target.value))}>{manualControllers.map(s=><option key={String(s.id)} value={Number(s.id)}>Source {String(s.id)} · {String(s.hostname)}</option>)}</select><select aria-label="Observed target" value={manualTarget} onChange={e => setManualTarget(e.target.value)}><option value="">Choose observed target</option>{possibleTargets?.map(t => <option key={t}>{t}</option>)}</select><button className="secondary" disabled={busy || active.status === 'running' || (manualAction !== 'Sleep' && !manualTarget)} onClick={() => control('step', { overrides: { [manualActor]: { action: manualAction, session: sourceSession, target: manualTarget || null, rationale: 'Researcher manual intervention' } satisfies Proposal } })}>Apply & step</button></section>}
          {live && active.purpose==='exploration' && frame?.engine_profile==='enterprise_cc4_research' && <section className="manual-panel"><div><h3>Simulated manual action</h3><p>These actions meet the basic requirements, but may still fail. Every action you choose by hand is recorded.</p></div><select aria-label="Research manual worker" value={manualActor} onChange={e=>{setManualActor(e.target.value);setResearchManual(null);}}>{workerIds.map(a=><option key={a}>{a}</option>)}</select><select aria-label="Simulated action candidate" value={researchManual?JSON.stringify(researchManual):''} onChange={e=>setResearchManual(e.target.value?JSON.parse(e.target.value):null)}><option value="">Choose own eligible action</option>{manualView?.eligible_candidates?.map((p,i)=><option key={i} value={JSON.stringify(p)}>{p.action} {p.method??p.probe??''} {p.target} - {p.source_host} {p.token_ref??''}</option>)}</select><button className="secondary" disabled={busy||active.status==='running'||!researchManual||!!manualView?.native.pending_action} onClick={()=>control('step',{overrides:{[manualActor]:researchManual}})}>Apply &amp; step</button></section>}
          {view==='truth'&&<details className="plain-notice"><summary>API cost by agent (USD estimate)</summary><p>Includes retries and coordinator requests. Unpriced or older usage shows --.</p><table><thead><tr><th>Agent</th><th>API cost</th></tr></thead><tbody>{[...workerIds,...(active.architecture==='hierarchy'?['Coordinator']:[])].map(actor=><tr key={actor}><td>{agentName(actor)}</td><td>{actorDollars(replayTick===null?active.metrics:frame?.cognition,actor)}</td></tr>)}</tbody></table></details>}
          {active.termination_reason==='token_budget'&&<p className="plain-notice">This run reached its token allowance. Click Resume this run to explicitly increase the allowance and continue the same saved run.</p>}
          {resumeBudget?.runId===active.id&&<section className="plain-notice" aria-label="Extend token allowance"><h3>Continue this run with more token allowance</h3><p>Current allowance: {resumeBudget.current.toLocaleString()} tokens. This changes the run budget and is recorded in its history. API calls may cost money when you press Run.</p><label className="field">New total token allowance<input type="number" min={resumeBudget.current+1} max={10000000} step={100000} value={resumeBudget.total} onChange={e=>setResumeBudget({...resumeBudget,total:Number(e.target.value)})}/></label><button className="primary" disabled={busy||!Number.isSafeInteger(resumeBudget.total)||resumeBudget.total<=resumeBudget.current||resumeBudget.total>10000000} onClick={()=>resumeCheckpoint(resumeBudget.total)}>Apply allowance &amp; resume same run</button><button className="secondary" onClick={()=>setResumeBudget(null)}>Cancel</button><p>Resume prepares the checkpoint paused. Press Run afterwards to continue.</p></section>}
          {active.termination_reason && <p className="termination-note">Run ended: <strong>{displayName(active.termination_reason)}</strong>{active.error ? ' · ' + active.error : ''}. Saved frames remain available.</p>}
          </div>}</section>
        </>}
      </>}
      {page === 'experiments' && config && <ExperimentPlanner initialConfig={config} profiles={capabilities?.profiles??[]} episodeSchema={capabilities?.episode_schema}/>}

      {page === 'runs' && <><div className="page-heading"><h1 ref={savedRunsTitle} tabIndex={-1}>Saved environments</h1><p>Environments created in Simulation are saved here. Experiment environments stay inside their tests in Experiments. Opening a replay makes no AI calls.</p></div>{deleteNotice && <p className="delete-environment-notice" role="status">{deleteNotice}</p>}<RunHistory runs={normalRuns} onOpen={openRun} onConfig={setConfigurationRun} onReuse={run=>perform(async()=>{setConfig(await api<EpisodeConfig>(`/runs/${run.id}/config`));setPage('laboratory');setShowConfig(true);})} onDelete={run=>{setDeleteNotice('');setRunToDelete(run);}} onCreate={()=>setPage('laboratory')}/></>}
      {page === 'results' && <><div className="page-heading"><div className="heading-row"><div><h1>Results</h1><p>Choose a saved experiment to see how its teams performed.</p></div><a className="secondary" href="/api/export/metrics.csv"><ArrowDownToLine size={16}/> All metrics CSV</a></div></div><ResultsWorkspace onPlan={()=>setPage('experiments')}><section className="results-panel"><table><thead><tr><th>Select</th><th>Run / mode</th><th>Status</th><th>Success</th><th>Tokens</th><th>Duplicates</th><th>Rejected</th></tr></thead><tbody>{runs.map(r => <tr key={r.id}><td><input type="checkbox" aria-label={'Compare ' + r.name} checked={compareIds.includes(r.id)} onChange={e => setCompareIds(ids => e.target.checked ? [...ids, r.id] : ids.filter(i => i !== r.id))}/></td><td><strong>{r.name}</strong><small>{r.architecture==='hierarchy'?hierarchyLabel(r.hierarchy_mode):displayName(r.architecture)} · {displayName(r.purpose)}{r.manual_intervention ? ' · manual' : ''}</small></td><td><Status value={r.termination_reason==='token_budget'?'token_budget':r.status==='completed' && r.error ? 'errored' : r.status}/></td><td>{r.status==='completed'?(r.metrics?.success?'Yes':'No'):'Not finished'}</td><td>{r.metrics?.charged_tokens ?? '—'}</td><td>{r.metrics?.duplicate_actions ?? '—'}</td><td>{r.metrics?.rejected_decisions_total ?? r.metrics?.invalid_actions ?? '—'}</td></tr>)}{!runs.length && <tr><td colSpan={7} className="empty-cell">No results exist. No experiments have been run.</td></tr>}</tbody></table><div className="editor-footer"><button className="primary" disabled={busy || compareIds.length < 2} onClick={() => perform(async () => setComparison(await api('/analysis/compare', 'POST', { run_ids: compareIds })))}>Compare selected evaluations</button>{comparison && <button className="secondary" onClick={() => downloadJson(comparison, 'paired-analysis.json')}>Export analysis</button>}</div>{comparison && <div className="comparison-result"><ComparisonSummary value={comparison}/></div>}</section></ResultsWorkspace></>}
      <footer className="workspace-footer"><span>AbstractCyberSim / CybORG</span><span>Simulated environment · saved locally</span></footer>
    <input hidden type="file" accept=".json" ref={importInput} onChange={e => { const file = e.target.files?.[0]; if (file) perform(async () => { const imported = JSON.parse(await file.text()); if (!['1.0','2.0'].includes(imported.schema_version)) throw new Error('Import a saved environment configuration with version 1.0 or 2.0. A design-only example cannot be run.'); setConfig(await api<EpisodeConfig>('/configs/validate', 'POST', imported)); }); e.target.value = ''; }}/>
    {runToDelete && <DeleteEnvironment key={runToDelete.id} run={runToDelete} onClose={() => setRunToDelete(null)} onDeleted={forgetDeletedRun}/>}
    {configurationRun && <SavedConfiguration key={configurationRun.id} run={configurationRun} onClose={() => setConfigurationRun(null)}/>}
    {showConfig && <div className="modal-backdrop" onClick={() => setShowConfig(false)}><section className="config-modal" onClick={e => e.stopPropagation()}><div className="modal-heading"><h2>New environment configuration</h2><button className="icon-button" aria-label="Close configuration" onClick={() => setShowConfig(false)}><X size={19}/></button></div><p className="modal-description">Settings apply to a new environment; the existing run keeps its original configuration.</p><div className="setup-body">{configEditor}</div></section></div>}
    {showJson && <div className="modal-backdrop"><section className="json-modal"><div className="modal-heading"><h2>All episode settings</h2><button className="icon-button" onClick={() => setShowJson(false)} aria-label="Close JSON editor"><X size={19}/></button></div><textarea className="json-editor" aria-label="Episode JSON configuration" value={jsonText} onChange={e => setJsonText(e.target.value)}/><div className="editor-footer"><button className="primary" onClick={() => perform(async () => { const next = JSON.parse(jsonText); if (!['1.0','2.0'].includes(next.schema_version)) throw new Error('Use a saved environment configuration with version 1.0 or 2.0'); setConfig(await api<EpisodeConfig>('/configs/validate', 'POST', next)); setShowJson(false); })}>Apply configuration</button><p>Every setting is validated before applying.</p></div></section></div>}
    {showHelp && <div className="modal-backdrop" onClick={()=>setShowHelp(false)}><section className="help-modal" onClick={e=>e.stopPropagation()}><div className="modal-heading"><h2>Follow the simulation</h2><button className="icon-button" aria-label="Close help" onClick={()=>setShowHelp(false)}><X size={19}/></button></div><ol><li><strong>Create:</strong> choose a challenge and a team. The environment starts paused.</li><li><strong>Step:</strong> advance one simulation step. The agent cards show the action and its result. Some actions take several steps.</li><li><strong>Run or pause:</strong> let the agents continue, or pause to look around.</li><li><strong>Explore:</strong> select a computer on the map. Use the view selector to see the full network or only what an agent knows.</li><li><strong>Replay:</strong> move the slider to revisit saved steps. This does not run the agents again.</li></ol><p>Advanced details contains the original evidence and diagnostic records. Advanced settings contains the full research configuration.</p><p>Programmed agents use rules and make no AI requests. Ollama uses your installed local model. OpenAI uses the configured hosted model and API key.</p></section></div>}
  </WorkbenchShell>;
}
