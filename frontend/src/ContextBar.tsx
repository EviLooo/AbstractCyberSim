import {agentName} from './language';
import { X } from 'lucide-react';

type Props = {
  view:string; workers:string[]; loadedTick:number|null; latestTick:number; requestedTick:number|null;
  pending:boolean; error:string|null; selectedLabel:string|null; hasSelection:boolean; notice:string|null;
  onScopeChange:(view:string)=>void; onClear:()=>void; onDismissNotice:()=>void;
  compact?:boolean;
};
const scopeLabel = (scope:string) => scope === 'truth' ? 'Researcher truth'
  : scope === 'unavailable' ? 'Unavailable private view' : `${agentName(scope)} · private knowledge`;

export default function ContextBar(props:Props) {
  const {view,workers,loadedTick,latestTick,requestedTick,pending,error,selectedLabel,hasSelection,notice} = props;
  return <>
    <section className={'context-bar ' + (view === 'truth' ? 'context-truth' : 'context-private')} aria-label="Investigation context" aria-busy={pending}>
      <label className="context-scope">Viewing as
        <select aria-label="Knowledge view" value={view} onChange={event => props.onScopeChange(event.target.value)}>
          <option value="truth">Researcher truth</option>
          {view !== 'truth' && !workers.includes(view) && <option value={view} disabled>{scopeLabel(view)}</option>}
          {workers.map(actor => <option key={actor} value={actor}>{scopeLabel(actor)}</option>)}
        </select>
      </label>
      <div className="context-boundary">{props.compact&&notice?<aside className="context-compact-notice" aria-label="Scope change notice">
        <strong role="status" title={`Scope changed to ${scopeLabel(notice)}. Previous selection cleared.`}>Scope changed · previous selection was cleared</strong>
        {view!=='truth'&&<button type="button" className="record-link" aria-label="Back to Researcher truth" onClick={()=>props.onScopeChange('truth')}>Reset lens</button>}
        <button type="button" className="icon-button" aria-label="Dismiss scope change notice" onClick={props.onDismissNotice}><X size={14}/></button>
      </aside>:view==='truth'?'Privileged simulator state · workers cannot see this':'Only this worker’s observations and received records'}</div>
      <div className="context-state" role="status" aria-live="polite" aria-atomic="true">
        <strong className={props.compact&&loadedTick!==null?'sr-only':undefined}>{loadedTick === null ? 'No saved frame loaded' : `Viewing step ${loadedTick} of ${latestTick}${requestedTick === null ? '' : ' · Replay'}`}</strong>
        {props.compact&&loadedTick!==null&&(pending||error||requestedTick===null)&&<strong>{pending||error?`Showing saved step ${loadedTick}`:'Latest saved step'}</strong>}
        {loadedTick !== null && loadedTick !== latestTick && <span>Latest run step {latestTick}</span>}
        {(pending || error) && <span>{pending ? `Loading ${requestedTick === null ? 'latest saved frame' : `requested step ${requestedTick}`}…` : 'Saved frame unavailable'}</span>}
      </div>
      <div className="context-selection">
        <span>{selectedLabel ? `Selected ${selectedLabel}` : hasSelection && pending ? 'Selection awaiting saved frame' : 'No entity selected'}</span>
        {hasSelection && <button type="button" className="icon-button" aria-label="Clear selected entity" onClick={props.onClear}><X size={14}/></button>}
      </div>
    {!props.compact&&notice && <aside className="scope-notice" aria-label="Scope change notice">
      <div role="status" aria-live="polite"><strong>Scope changed to {scopeLabel(notice)}.</strong><p>The previous selection was cleared; select a node to inspect it in this view. Metrics and panels use the selected knowledge scope.</p></div>
      <div className="scope-notice-actions">{view !== 'truth' && <button type="button" className="secondary" onClick={() => props.onScopeChange('truth')}>Back to Researcher truth</button>}
        <button type="button" className="icon-button" aria-label="Dismiss scope change notice" onClick={props.onDismissNotice}><X size={16}/></button></div>
    </aside>}
    </section>
    {error && <p className="error-banner" role="alert">Unable to load the requested saved frame: {error}</p>}
  </>;
}
