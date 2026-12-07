import {hierarchyLabel} from './HierarchySettings';
import {displayName} from './language';
import { useEffect, useRef, useState } from 'react';
import { Braces, X } from 'lucide-react';
import { api } from './api';
import type { EpisodeConfig, Run } from './types';

const profileNames: Record<EpisodeConfig['scenario']['profile'], string> = {
  enterprise_legacy: 'Enterprise · Legacy',
  enterprise_cc4: 'Enterprise · CAGE Challenge 4',
  enterprise_cc4_research: 'Enterprise · CC4 Research',
};

const architectureNames = {
  independent: 'Independent',
  hierarchy: 'Coordinator-led (hierarchy)',
  swarm: 'Peer coordination (swarm)',
};

function label(value: string) {
  return displayName(value);
}

type Setting = [string, string | number];

function SettingsGroup({ title, rows }: { title: string; rows: (Setting | null)[] }) {
  return <section className="saved-settings-group">
    <h3>{title}</h3>
    <dl>
      {rows.map(row => row && <div key={row[0]}><dt>{row[0]}</dt><dd>{row[1]}</dd></div>)}
    </dl>
  </section>;
}

function ConfigurationSummary({ config }: { config: EpisodeConfig }) {
  const { scenario, team, cognition, communication, schedule, resources } = config;
  const research = scenario.research;
  const isScripted = cognition.provider === 'scripted';
  const provider = cognition.provider === 'openai' ? 'OpenAI' : label(cognition.provider);
  const accessAttempts = resources?.team_access_attempts;

  return <>
    <div className="saved-settings-grid">
      <SettingsGroup title="Environment" rows={[
        ['Profile', profileNames[scenario.profile] ?? label(scenario.profile)],
        research ? ['Challenge', label(research.recipe)] : null,
        ['World seed', scenario.world_seed],
        ['Targets', scenario.targets.length],
        ['Purpose', label(config.purpose)],
      ]}/>
      <SettingsGroup title="Team and decisions" rows={[
        ['Organization', architectureNames[team.architecture]],
        team.architecture==='hierarchy' ? ['Delegation', hierarchyLabel(team.hierarchy_mode)] : null,
        ['Workers', team.workers],
        !isScripted ? ['Reasoning', cognition.reasoning_effort ?? 'none'] : null,
        cognition.provider === 'openai' ? ['Parallel worker calls', cognition.worker_parallelism ?? 4] : null,
        ['Decision source', isScripted ? 'Programmed rules' : provider],
        [isScripted ? 'Policy' : 'Model', isScripted ? label(cognition.scripted_policy) : cognition.model || 'Unspecified'],
      ]}/>
      <SettingsGroup title="Run limits" rows={[
        ['Maximum steps', schedule.max_ticks],
        ['Scheduling', label(schedule.mode)],
        accessAttempts == null ? null : ['Team access attempts', accessAttempts],
        ['Target hold', scenario.mission ? `${scenario.mission.hold_ticks} steps` : 'Scenario default'],
        scenario.mission ? ['Mission deadline', scenario.mission.deadline_tick ?? 'None'] : null,
      ]}/>
      <SettingsGroup title="Defense and timing" rows={[
        ['Defender', label(scenario.defender)],
        research ? ['Defender change', label(research.change.mode)] : null,
        research ? ['Observation delay', `${research.evidence.observation_delay} steps`] : null,
        research ? ['Evidence stale after', `${research.evidence.stale_after} steps`] : null,
        ['Extra message delay', team.architecture === 'independent' ? 'No team messaging' : `${communication.extra_delay} steps`],
      ]}/>
    </div>
    <details className="saved-settings-json">
      <summary><Braces size={16} aria-hidden="true"/> Full configuration JSON</summary>
      <pre tabIndex={0} aria-label="Saved configuration JSON">{JSON.stringify(config, null, 2)}</pre>
    </details>
  </>;
}

export default function SavedConfiguration({ run, onClose }: { run: Run; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [config, setConfig] = useState<EpisodeConfig | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  useEffect(() => {
    let current = true;
    api<EpisodeConfig>(`/runs/${run.id}/config`).then(
      saved => { if (current) setConfig(saved); },
      () => { if (current) setFailed(true); },
    );
    return () => { current = false; };
  }, [run.id, attempt]);

  return <dialog ref={dialog} className="saved-configuration" aria-labelledby="saved-configuration-title" onClose={onClose}>
    <header className="saved-configuration-header">
      <div>
        <h2 id="saved-configuration-title">Saved configuration</h2>
        <p>{run.name} <span aria-hidden="true">·</span> {run.tick} steps</p>
      </div>
      <button className="icon-button" aria-label="Close saved configuration" onClick={() => dialog.current?.close()}>
        <X size={19} aria-hidden="true"/>
      </button>
    </header>
    <div className="saved-configuration-body" aria-busy={!config && !failed}>
      {config ? <ConfigurationSummary config={config}/> : failed
        ? <div className="saved-configuration-state">
          <p role="alert">Couldn’t load the saved configuration.</p>
          <button className="secondary" onClick={() => { setFailed(false); setAttempt(value => value + 1); }}>Try again</button>
        </div>
        : <p className="saved-configuration-state" role="status">Loading saved configuration…</p>}
    </div>
  </dialog>;
}
