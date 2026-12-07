import type {Frame} from './types';

export default function EnvironmentEvidence({frame, view}:{frame:Frame|null;view:string}) {
  if (!frame || !['enterprise_cc4','enterprise_cc4_research'].includes(frame.engine_profile??'')) return null;
  return <section className="environment-evidence"><div className="panel-heading"><h2>Environment at step {frame.tick}</h2><span>Saved simulator state</span></div>
    {view !== 'truth' ? <p className="field-hint">Choose Full network to inspect the defender’s records and network rules.</p> : <div className="environment-details">
      <p>Mission phase {(frame.truth.mission_phase ?? 0) + 1}. The intended connection rules and the connections actually blocked are shown separately.</p>
      <details><summary>Intended communication policy</summary><pre>{JSON.stringify(frame.truth.intended_policy,null,2)}</pre></details>
      <details><summary>Actual firewall blocks</summary><pre>{JSON.stringify(frame.truth.blocks,null,2)}</pre></details>
      <details open={!!frame.defender_events?.length}><summary>Defender signals and response decisions ({frame.defender_events?.length ?? 0})</summary><pre>{JSON.stringify(frame.defender_events ?? [],null,2)}</pre></details>
    </div>}
  </section>;
}
