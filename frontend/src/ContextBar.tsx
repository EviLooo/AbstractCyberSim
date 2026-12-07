import { X } from 'lucide-react';

type Props = {
  view:string; workers:string[]; loadedTick:number|null; latestTick:number; requestedTick:number|null;
  pending:boolean; error:string|null; selectedLabel:string|null; hasSelection:boolean; notice:string|null;
  onScopeChange:(view:string)=>void; onClear:()=>void; onDismissNotice:()=>void;
};
const scopeLabel = (scope:string) => scope === 'truth' ? 'Researcher truth'
  : scope === 'unavailable' ? 'Unavailable private view' : `${scope.replace('Red_', 'Worker ')} · private knowledge`;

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
      <p className="context-boundary">{view === 'truth' ? 'Privileged simulator state · workers cannot see this' : 'Only this worker’s observations and received records'}</p>
      <div className="context-state" role="status" aria-live="polite" aria-atomic="true">
        <span>{loadedTick === null ? 'No saved frame loaded' : `Loaded tick t${loadedTick}`}</span>
        <span>{pending ? `Loading ${requestedTick === null ? 'latest saved frame' : `requested t${requestedTick}`}…`
          : error ? 'Saved frame unavailable' : requestedTick === null ? `Latest request · run tick t${latestTick}` : `Replay · requested t${requestedTick} of ${latestTick}`}</span>
      </div>
      <div className="context-selection">
        <span>{selectedLabel ? `Selected ${selectedLabel}` : hasSelection && pending ? 'Selection awaiting saved frame' : 'No entity selected'}</span>
        {hasSelection && <button type="button" className="icon-button" aria-label="Clear selected entity" onClick={props.onClear}><X size={14}/></button>}
      </div>
    </section>
    {notice && <aside className="scope-notice" aria-label="Scope change notice">
      <div role="status" aria-live="polite"><strong>Scope changed to {scopeLabel(notice)}.</strong><p>The previous selection was cleared; select a node to inspect it in this view. Metrics and panels use the selected knowledge scope.</p></div>
      <div className="scope-notice-actions">{view !== 'truth' && <button type="button" className="secondary" onClick={() => props.onScopeChange('truth')}>Back to Researcher truth</button>}
        <button type="button" className="icon-button" aria-label="Dismiss scope change notice" onClick={props.onDismissNotice}><X size={16}/></button></div>
    </aside>}
    {error && <p className="error-banner" role="alert">Unable to load the requested saved frame: {error}</p>}
  </>;
}
