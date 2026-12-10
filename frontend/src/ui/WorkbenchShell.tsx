import {Activity,ChevronDown,FlaskConical,FolderOpen,HelpCircle,Network} from 'lucide-react';
import type {ReactNode} from 'react';
import type {Run} from '../types';
import {displayName,runStatus,stepCount} from '../language';

export type Page = 'laboratory'|'experiments'|'runs'|'results';
const destinations = [
  {id:'laboratory',label:'Simulation',description:'Watch agents work',icon:Network},
  {id:'experiments',label:'Experiments',description:'Build and compare tests',icon:FlaskConical},
  {id:'runs',label:'Run history',description:'Normal environments',icon:FolderOpen},
  {id:'results',label:'Results',description:'Compare saved evaluations',icon:Activity},
] as const;

export default function WorkbenchShell({page,onNavigate,runs,onOpenRun,connected,onHelp,children}:{
  page:Page;onNavigate:(page:Page)=>void;runs:Run[];onOpenRun:(run:Run)=>void;connected:boolean;onHelp:()=>void;children:ReactNode;
}) {
  return <div className="workbench-shell app-shell" onKeyDown={event=>{
    if(event.key!=='Escape'||!(event.target instanceof HTMLElement))return;
    const menu=event.target.closest<HTMLDetailsElement>('details[open]:is(.recent-menu,.row-menu,.r4-information,.planner-tools,.r4-zone-links),.casefile-usage > details[open]');
    if(!menu)return;
    event.preventDefault();event.stopPropagation();menu.open=false;menu.querySelector('summary')?.focus();
  }}>
    <a href="#main-content" className="skip-link">Skip to main content</a>
    <header className="workbench-header">
      <button className="workbench-brand" onClick={()=>onNavigate('laboratory')} aria-label="AbstractCyberSim home">
        <svg viewBox="0 0 40 40" fill="none" aria-hidden="true"><path d="M10 11h20M10 11l10 19m10-19L20 30" stroke="currentColor" strokeWidth="2"/><circle cx="10" cy="11" r="4" fill="currentColor"/><circle cx="30" cy="11" r="4" fill="currentColor"/><circle cx="20" cy="30" r="4" fill="currentColor"/></svg>
        <span>AbstractCyberSim<small>Agent simulation workspace</small></span>
      </button>
      <nav className="workbench-nav" aria-label="Main navigation">{destinations.map(item=><button
        key={item.id} className={page===item.id?'workbench-nav-item active':'workbench-nav-item'}
        aria-current={page===item.id?'page':undefined} onClick={()=>onNavigate(item.id)}>
        <item.icon size={19} aria-hidden="true"/><span>{item.label}<small>{item.description}</small></span>
      </button>)}</nav>
      <div className="workbench-utilities"><span className={connected?'service-state online':'service-state offline'}><i/>{connected?'Connected locally':'Reconnecting'}</span>
        <button className="workbench-help" onClick={onHelp} aria-label="Help using the simulation"><HelpCircle size={20} aria-hidden="true"/></button>
      </div>
    </header>
    <div className="workbench-context"><span>A controlled simulation. Your run history stays on this device.</span>
      {!!runs.length&&<details className="recent-menu"><summary>Recent environments <span>{runs.length}</span><ChevronDown size={14} aria-hidden="true"/></summary><div>{runs.slice(0,5).map(run=><button key={run.id} onClick={event=>{onOpenRun(run);event.currentTarget.closest('details')?.removeAttribute('open');}}><strong>{run.name}</strong><small>{displayName(runStatus(run))} · {stepCount(run.tick)}</small></button>)}</div></details>}
    </div>
    <main id="main-content" className="workspace" tabIndex={-1}>{children}</main>
  </div>;
}
