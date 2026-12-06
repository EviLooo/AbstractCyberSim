import type {EpisodeConfig} from '../types';

export default function TeamDiagram({architecture,workers}:{architecture:EpisodeConfig['team']['architecture'];workers:number}) {
  const count=Math.min(workers,8);
  const xs=Array.from({length:count},(_,i)=>count===1?90:24+i*132/(count-1));
  return <svg className={'team-diagram '+architecture} viewBox="0 0 180 82" role="img" aria-label={architecture==='hierarchy'?`One coordinator assigns work to ${workers} agents`:architecture==='swarm'?`${workers} agents share information directly`:`${workers} agents work without team messages`}>
    {architecture==='hierarchy'&&<><path d="M90 22v15M24 37h132"/><rect x="79" y="7" width="22" height="22" rx="6"/>{xs.map(x=><path key={x} d={`M${x} 37v13`}/>)}</>}
    {architecture==='swarm'&&xs.slice(1).map((x,i)=><path key={x} d={`M${xs[i]} 53h${x-xs[i]}`}/>)}
    {xs.map((x,i)=><g key={x}><circle cx={x} cy="56" r="9"/><text x={x} y="77" textAnchor="middle">{i+1}</text></g>)}
  </svg>;
}
