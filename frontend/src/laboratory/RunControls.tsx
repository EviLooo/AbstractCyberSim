import { Pause, Play, SkipForward, Square } from 'lucide-react';

type Props = {
  busy: boolean; live: boolean; status: string;
  onStep: () => void; onToggle: () => void; onStop: () => void;
};
// App retains command ownership and active-run eligibility; saved Replay is separate.
export default function RunControls({busy, live, status, onStep, onToggle, onStop}: Props) {
  return <div className="run-buttons" role="group" aria-label="Live simulation">
    <span className="r4-live-label" >{live?'Live simulation':'Saved run · live controls disabled'}</span>
    <button className="secondary" disabled={busy || !live || status === 'running'} onClick={onStep}><SkipForward size={15}/> Step</button>
    <button className={live ? 'primary' : 'secondary'} disabled={busy || !live} onClick={onToggle}>{status === 'running' ? <Pause size={15}/> : <Play size={15}/>} {status === 'running' ? 'Pause' : 'Run'}</button>
    <button className="secondary" disabled={busy || !live} aria-label="Stop run" title={live?'Stop and close the native engine':'No live simulation to stop'} onClick={onStop}><Square size={16}/> Stop</button>
  </div>;
}
