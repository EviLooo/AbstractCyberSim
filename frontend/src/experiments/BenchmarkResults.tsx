import {ArrowDownToLine} from 'lucide-react';
import {downloadJson} from '../api';
import type {Benchmark,Results} from './types';

function format(value:number|null,metric:Benchmark) {
  if(value===null)return '—';
  if(metric.unit==='fraction'||metric.id==='invalid_rate')return `${(value*100).toFixed(1)}%`;
  return value.toLocaleString(undefined,{maximumFractionDigits:3});
}
export default function BenchmarkResults({results}:{results:Results}) {
  const core=results.benchmarks.slice(0,4);
  const tests=[...new Set(results.groups.map(g=>g.test_id))];
  function exportCsv() {
    const cell=(value:unknown)=>`"${String(value??'').replaceAll('"','""')}"`;
    const rows=[['Test','Organization','Completed','Technical errors','Excluded',...results.benchmarks.map(m=>m.label)],
      ...results.groups.map(g=>[g.test_name,g.organization_name,g.completed,g.failed,g.excluded,...results.benchmarks.map(m=>g.values[m.id])])];
    const url=URL.createObjectURL(new Blob([rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download='experiment-comparison.csv';link.click();URL.revokeObjectURL(url);
  }
  return <section className="experiment-results"><div className="heading-row"><div><span className="eyebrow">COMPARISON</span><h2>Benchmark results</h2></div><div className="run-buttons"><button className="secondary" onClick={exportCsv}><ArrowDownToLine size={15} aria-hidden="true"/> CSV</button><button className="secondary" onClick={()=>downloadJson(results,'experiment-comparison.json')}>JSON</button></div></div>
    {tests.map(id=>{const groups=results.groups.filter(g=>g.test_id===id);return <section className="experiment-test-results" key={id}><h3>{groups[0].test_name}</h3><div className="experiment-table-scroll"><table><thead><tr><th scope="col">Organization</th><th scope="col">Completed</th>{core.map(m=><th scope="col" key={m.id} title={m.description}>{m.label}<small>{m.unit}</small></th>)}</tr></thead><tbody>{groups.map(g=><tr key={g.organization_id}><th scope="row">{g.organization_name}<small>{g.failed} simulator errors · {g.excluded} failed setup checks · {g.censored} failed missions</small></th><td>{g.completed}/{g.planned}</td>{core.map(m=><td key={m.id} title={`${g.samples[m.id]??0} recorded trials`}>{format(g.values[m.id]??null,m)}</td>)}</tr>)}</tbody></table></div>
    <details><summary>All recorded measurements ({results.benchmarks.length})</summary><div className="experiment-table-scroll"><table><thead><tr><th scope="col">Benchmark</th>{groups.map(g=><th scope="col" key={g.organization_id}>{g.organization_name}</th>)}</tr></thead><tbody>{results.benchmarks.map(m=><tr key={m.id}><th scope="row" title={m.description}>{m.label}</th>{groups.map(g=><td key={g.organization_id} title={`${g.samples[m.id]??0} recorded trials`}>{format(g.values[m.id]??null,m)}</td>)}</tr>)}</tbody></table></div></details></section>;})}
    <details><summary>What these numbers mean</summary>{results.benchmarks.slice(0,4).map(m=><p key={m.id}><strong>{m.label}: </strong>{m.description}</p>)}<p>Programmed agents do not call an AI model, so their AI token count is zero. A dash means this value could not be calculated from the available records. Each metric may use a different number of runs.</p><p>{results.note}</p></details>
  </section>;
}
