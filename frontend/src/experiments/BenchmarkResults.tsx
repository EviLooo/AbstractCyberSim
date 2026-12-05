import {ArrowDownToLine} from 'lucide-react';
import {downloadJson} from '../api';
import type {Benchmark,Results} from './types';

const captions:Record<string,string>={success:'Share of finished runs',success_tick:'Successful runs only',charged_tokens:'Average per finished run',behavioral_variance:'0 = same recorded actions'};
function format(value:number|null,metric:Benchmark) {
  if(value===null)return '—';
  if(metric.unit==='fraction'||metric.id==='invalid_rate')return `${(value*100).toFixed(1)}%`;
  return value.toLocaleString(undefined,{maximumFractionDigits:3});
}
export default function BenchmarkResults({results}:{results:Results}) {
  const core=results.benchmarks.slice(0,4);
  const tests=[...new Set(results.groups.map(g=>g.test_id))];
  const finished=results.groups.reduce((n,g)=>n+g.completed,0);
  function exportCsv() {
    const cell=(value:unknown)=>{const text=String(value??'');return `"${(/^[=+@\-]/.test(text)?"'"+text:text).replaceAll('"','""')}"`;};
    const rows=[['Test','Team','Finished runs','Simulator errors','Failed setup checks',...results.benchmarks.flatMap(m=>[m.label,m.label+' sample count'])],
      ...results.groups.map(g=>[g.test_name,g.organization_name,g.completed,g.failed,g.excluded,...results.benchmarks.flatMap(m=>[g.values[m.id],g.samples[m.id]])])];
    const url=URL.createObjectURL(new Blob([rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download='experiment-comparison.csv';link.click();URL.revokeObjectURL(url);
  }
  function metricCell(group:Results['groups'][number],metric:Benchmark) {
    const value=group.values[metric.id]??null;
    const samples=group.samples[metric.id]??0;
    return <td key={metric.id}><span aria-label={value===null?'Not enough recorded data':undefined}>{format(value,metric)}</span><small className="metric-samples">{samples} {samples===1?'run':'runs'}{metric.id==='behavioral_variance'&&samples<2?' · need at least 2':''}</small>{metric.id==='success'&&value!==null&&<div className="success-meter" aria-hidden="true"><span style={{width:`${Math.min(100,Math.max(0,value*100))}%`}}/></div>}</td>;
  }
  return <section className="experiment-results"><div className="heading-row"><div><h2>How the teams performed</h2><p className="field-hint">{finished} finished runs contribute to this comparison. A failed mission still counts as a finished run.</p></div><div className="run-buttons"><button className="secondary" onClick={exportCsv}><ArrowDownToLine size={15} aria-hidden="true"/> CSV</button><button className="secondary" onClick={()=>downloadJson(results,'experiment-comparison.json')}>JSON</button></div></div>
    {!finished&&<div className="plain-notice"><strong>No finished runs to measure yet</strong><p>Results will fill in as runs finish. If a run could not start or pass its setup check, inspect its history below.</p></div>}
    {tests.map(id=>{const groups=results.groups.filter(g=>g.test_id===id);return <section className="experiment-test-results" key={id}><h3>{groups[0].test_name}</h3><div className="experiment-table-scroll desktop-result-table"><table><thead><tr><th scope="col">Team</th><th scope="col">Finished</th>{core.map(m=><th scope="col" key={m.id}>{m.label}<small>{captions[m.id]}</small></th>)}</tr></thead><tbody>{groups.map(g=><tr key={g.organization_id}><th scope="row">{g.organization_name}<small>{g.censored} failed missions<br/>{g.failed} simulator errors · {g.excluded} failed setup checks</small></th><td>{g.completed}<small className="metric-samples">of {g.planned} planned</small></td>{core.map(m=>metricCell(g,m))}</tr>)}</tbody></table></div>
      <div className="mobile-results">{groups.map(g=><article key={g.organization_id}><header><h4>{g.organization_name}</h4><span>{g.completed}/{g.planned} finished</span></header><p>{g.censored} failed missions · {g.failed} simulator errors · {g.excluded} failed setup checks</p><dl>{core.map(m=><div key={m.id}><dt>{m.label}</dt><dd>{format(g.values[m.id]??null,m)}<small>{g.samples[m.id]??0} runs</small></dd></div>)}</dl></article>)}</div>
      <details className="all-measurements"><summary>More measurements ({results.benchmarks.length})</summary><p>Each value is an average of the finished runs that recorded it. The sample count appears below the value.</p><div className="experiment-table-scroll"><table><thead><tr><th scope="col">Measurement and explanation</th>{groups.map(g=><th scope="col" key={g.organization_id}>{g.organization_name}</th>)}</tr></thead><tbody>{results.benchmarks.map(m=><tr key={m.id}><th scope="row">{m.label}<small>{m.description}</small></th>{groups.map(g=><td key={g.organization_id}>{format(g.values[m.id]??null,m)}<small className="metric-samples">{g.samples[m.id]??0} runs</small></td>)}</tr>)}</tbody></table></div></details>
    </section>;})}
    <section className="metric-definitions"><h3>What the results mean</h3>{core.map(m=><details key={m.id}><summary>{m.label}: what does it mean?</summary><p>{m.description}</p></details>)}<p>A dash means the value could not be calculated from the available records. Programmed rules make no AI requests, so their AI token usage is zero. Each measurement shows how many runs it uses.</p></section>
    <p className="results-context">{results.note}</p>
  </section>;
}
