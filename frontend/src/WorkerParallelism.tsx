import type { EpisodeConfig } from './types';

export default function WorkerParallelism({ cognition, onChange }: {
  cognition: EpisodeConfig['cognition'];
  onChange: (cognition: EpisodeConfig['cognition']) => void;
}) {
  if (cognition.provider !== 'openai') return null;
  return <label className="field">Parallel worker calls
    <select aria-label="Parallel worker calls" value={cognition.worker_parallelism ?? 4}
      onChange={e=>onChange({...cognition,worker_parallelism:Number(e.target.value)})}>
      {[1,2,4,8,16].map(n=><option key={n} value={n}>{n===1?'1 · Serial':n}</option>)}
    </select>
  </label>;
}
