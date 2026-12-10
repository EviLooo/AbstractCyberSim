import {hierarchyLabel} from '../HierarchySettings';
import {ArrowDownToLine} from 'lucide-react';
import {downloadJson} from '../api';
import type {Benchmark,Results} from './types';

const captions:Record<string,string>={execution_seconds:'Average per finished run',success:'Share of finished runs',success_tick:'Successful runs only',charged_tokens:'Average per finished run',behavioral_variance:'0 = same recorded actions'};
function compactCost(value:number) {
  if(value>0&&value<.01)return '<$0.01';
  return '$'+value.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
}
function Cost({total,known}:{total:number|null|undefined;known:number|null|undefined}){
  if(total!=null)return <span title={`${total} USD (recorded estimate)`}>{compactCost(total)}</span>;
  if(known==null)return <span>Not recorded</span>;
  // Display the known subtotal as a lower bound even below one cent.
  return <span title={`${known} USD known subtotal; remaining usage unpriced`}>{known>0&&known<.01?'Known subtotal < $0.01':'≥'+compactCost(Math.floor(known*100)/100)}</span>;
}
function Measurement({value,metric}:{value:number|null;metric:Benchmark}){
  if(value==null)return <span aria-label="Not enough recorded data">—</span>;
  const fraction=metric.unit==='fraction'||metric.id==='invalid_rate';
  const exact=fraction?`${value} (recorded fraction)`:`${value} ${metric.unit}`;
  const places=metric.unit==='seconds'?2:metric.unit==='steps'?1:metric.unit==='tokens'?0:3;
  const label=fraction?`${(value*100).toFixed(1)}%`:metric.unit==='USD'?compactCost(value):
    value.toLocaleString(undefined,{maximumFractionDigits:places,minimumFractionDigits:['steps','seconds'].includes(metric.unit)?places:0})+(metric.unit==='seconds'?' s':'');
  return <span title={exact}>{label}</span>;
}
function teamName(g:Results['groups'][number]){return g.organization_name+(g.hierarchy_mode?' · '+hierarchyLabel(g.hierarchy_mode):'');}
export default function BenchmarkResults({results}:{results:Results}) {
  const core=results.benchmarks.filter(m=>['success','success_tick','charged_tokens','behavioral_variance','execution_seconds'].includes(m.id));
  const tests=[...new Set(results.groups.map(g=>g.test_id))];
  const finished=results.groups.reduce((n,g)=>n+g.completed,0);
  function exportCsv() {
    const cell=(value:unknown)=>{const text=String(value??'');return `"${(/^[=+@\-]/.test(text)?"'"+text:text).replaceAll('"','""')}"`;};
    const rows=[['Test','Team','Total API cost USD','Known API cost USD','Finished runs','Simulator errors','Failed setup checks',...results.benchmarks.flatMap(m=>[m.label,m.label+' sample count'])],
      ...results.groups.map(g=>[g.test_name,teamName(g),g.cost_usd_total,g.cost_usd_known_total,g.completed,g.failed,g.excluded,...results.benchmarks.flatMap(m=>[g.values[m.id],g.samples[m.id]])])];
    const url=URL.createObjectURL(new Blob([rows.map(r=>r.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download='experiment-comparison.csv';link.click();URL.revokeObjectURL(url);
  }
  function metricCell(group:Results['groups'][number],metric:Benchmark) {
    const value=group.values[metric.id]??null;
    const samples=group.samples[metric.id]??0;
    return <td key={metric.id}><Measurement value={value} metric={metric}/><small className="metric-samples">{samples} {samples===1?'run':'runs'}{metric.id==='behavioral_variance'&&samples<2?' · need at least 2':''}</small>{metric.id==='success'&&value!==null&&<div className="success-meter" aria-hidden="true"><span style={{width:`${Math.min(100,Math.max(0,value*100))}%`}}/></div>}</td>;
  }
  return <section className="experiment-results"><div className="heading-row"><div><h2>How the teams performed</h2><p className="field-hint">{finished} finished runs contribute to this comparison. A failed mission still counts as a finished run.</p></div><div className="run-buttons"><strong title="Includes failed and stopped attempts. ≥ indicates a known subtotal with unpriced requests.">Total API cost: <Cost total={results.cost_usd_total} known={results.cost_usd_known_total}/></strong><button className="secondary" onClick={exportCsv}><ArrowDownToLine size={15} aria-hidden="true"/> CSV</button><button className="secondary" onClick={()=>downloadJson(results,'experiment-comparison.json')}>JSON</button></div></div>
    {results.groups.some(g=>(g.values.budget_extended??0)>0)&&<p className="plain-notice">Some runs continued with an increased token allowance. Their results include that extension; compare them with runs using equivalent allowances.</p>}
    {!finished&&<div className="plain-notice"><strong>No finished runs to measure yet</strong><p>Results will fill in as runs finish. If a run could not start or pass its setup check, inspect its history below.</p></div>}
    {tests.map(id=>{const groups=results.groups.filter(g=>g.test_id===id);return <section className="experiment-test-results" key={id}><h3>{groups[0].test_name}</h3>{groups.some(g=>{const n=g.samples.success??0;return n>0&&n<5;})&&<p className="plain-notice">Few recorded runs. The success percentages describe these runs only. Use the sample counts below; small differences in the number of successes can produce large percentage changes.</p>}<p>API cost by team, including failed and stopped attempts: <span className="team-costs">{groups.map(g=><span key={g.organization_id}>{teamName(g)}: <Cost total={g.cost_usd_total} known={g.cost_usd_known_total}/></span>)}</span></p><div className="experiment-table-scroll desktop-result-table"><table><thead><tr><th scope="col">Team</th><th scope="col">Finished</th>{core.map(m=><th scope="col" key={m.id}>{m.label}<small>{captions[m.id]}</small></th>)}</tr></thead><tbody>{groups.map(g=><tr key={g.organization_id}><th scope="row">{teamName(g)}<small>{g.censored} failed missions<br/>{g.failed} simulator errors · {g.excluded} failed setup checks</small></th><td>{g.completed}<small className="metric-samples">of {g.planned} planned</small></td>{core.map(m=>metricCell(g,m))}</tr>)}</tbody></table></div>
      <div className="mobile-results">{groups.map(g=><article key={g.organization_id}><header><h4>{teamName(g)}</h4><span>{g.completed}/{g.planned} finished</span></header><p>{g.censored} failed missions · {g.failed} simulator errors · {g.excluded} failed setup checks</p><dl>{core.map(m=><div key={m.id}><dt>{m.label}</dt><dd><Measurement value={g.values[m.id]??null} metric={m}/><small>{g.samples[m.id]??0} runs</small></dd></div>)}</dl></article>)}</div>
      <details className="all-measurements"><summary>More measurements ({results.benchmarks.length})</summary><p>Each value is an average of the finished runs that recorded it. The sample count appears below the value.</p><div className="experiment-table-scroll"><table><thead><tr><th scope="col">Measurement and explanation</th>{groups.map(g=><th scope="col" key={g.organization_id}>{teamName(g)}</th>)}</tr></thead><tbody>{results.benchmarks.map(m=><tr key={m.id}><th scope="row">{m.label}<small>{m.description}</small></th>{groups.map(g=><td key={g.organization_id}><Measurement value={g.values[m.id]??null} metric={m}/><small className="metric-samples">{g.samples[m.id]??0} runs</small></td>)}</tr>)}</tbody></table></div></details>
    </section>;})}
    <section className="metric-definitions"><h3>What the results mean</h3>{core.map(m=><details key={m.id}><summary>{m.label}: what does it mean?</summary><p>{m.description}</p></details>)}<p>A dash means no measurement was recorded. A ≥ cost is the known subtotal with some unpriced usage; it is not a complete total. Programmed rules make no AI requests, so their AI token usage is zero. Each measurement shows how many runs it uses.</p></section>
    <p className="results-context">{results.note}</p>
  </section>;
}
