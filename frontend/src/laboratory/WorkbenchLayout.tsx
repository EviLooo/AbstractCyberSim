import {Fragment,useLayoutEffect,useRef,useState,type ReactNode} from 'react';

const shortDesktop=()=>window.innerWidth>900&&window.innerHeight<=800;

// Keep one map and one replay strip. Match keyboard order to visual order on
// short desktop screens, while retaining their state and any active control.
export function MapWorkspace({header,replay,children}:{header:ReactNode;replay:ReactNode;children:ReactNode}) {
  const root=useRef<HTMLElement>(null);
  const restoreFocus=useRef<HTMLElement|null>(null);
  const [replayFirst,setReplayFirst]=useState(shortDesktop);
  useLayoutEffect(()=>{
    const resize=()=>{
      const next=shortDesktop();
      if(next===replayFirst)return;
      const active=document.activeElement;
      if(active instanceof HTMLElement&&root.current?.contains(active))restoreFocus.current=active;
      setReplayFirst(next);
    };
    window.addEventListener('resize',resize);
    return()=>window.removeEventListener('resize',resize);
  },[replayFirst]);
  useLayoutEffect(()=>{
    if(restoreFocus.current?.isConnected&&document.activeElement===document.body)restoreFocus.current.focus({preventScroll:true});
    restoreFocus.current=null;
  },[replayFirst]);
  const strip=<Fragment key="replay">{replay}</Fragment>;
  const map=<Fragment key="map">{children}</Fragment>;
  return <section ref={root} className="network-panel" data-replay-position={replayFirst?'above':'below'}>{header}{replayFirst?[strip,map]:[map,strip]}</section>;
}

// One persistent subtree: viewport changes only its CSS layout, never its identity.
export default function WorkbenchLayout({graph, inspector, investigation, story}: {
  graph: ReactNode; inspector: ReactNode; investigation: ReactNode; story?: ReactNode;
}) {
  const element=useRef<HTMLDivElement>(null);
  useLayoutEffect(()=>{
    const root=element.current;
    if(!root?.closest('.r4-laboratory'))return;
    let task=0;
    const measure=()=>{
      if(window.innerWidth<=900){root.style.removeProperty('--r4-map-height');root.style.removeProperty('--r4-workspace-height');return;}
      const map=root.querySelector<HTMLElement>('.network-panel'),canvas=root.querySelector<HTMLElement>('.graph');
      if(!map||!canvas)return;
      const top=root.getBoundingClientRect().top+window.scrollY,mapBox=map.getBoundingClientRect(),canvasBox=canvas.getBoundingClientRect();
      if(!mapBox.width||!canvasBox.height)return;
      // Budget for the primary controls through Replay. Optional link
      // details below it must not squeeze the canvas as they expand.
      const replay=map.querySelector<HTMLElement>('.r4-replay');
      const replayBottom=replay?.getBoundingClientRect().bottom??0;
      const legend=map.querySelector<HTMLElement>('.graph-legend');
      const primaryBottom=Math.max(replayBottom,canvasBox.bottom,legend?.getBoundingClientRect().bottom??0);
      const primaryHeight=primaryBottom>mapBox.top?primaryBottom-mapBox.top:mapBox.height;
      const minimum=window.innerHeight<750?380:420;
      const height=Math.max(minimum,Math.min(560,window.innerHeight-(mapBox.top+window.scrollY)-(primaryHeight-canvasBox.height)-(window.innerHeight<801?12:20)));
      const remaining=Math.max(300,window.innerHeight-top-20);
      if(root.style.getPropertyValue('--r4-map-height')!==`${height}px`)root.style.setProperty('--r4-map-height',`${height}px`);
      if(root.style.getPropertyValue('--r4-workspace-height')!==`${remaining}px`)root.style.setProperty('--r4-workspace-height',`${remaining}px`);
    };
    const queue=()=>{cancelAnimationFrame(task);task=requestAnimationFrame(measure);};
    const observer=typeof ResizeObserver==='undefined'?null:new ResizeObserver(queue);
    [root,root.parentElement,...document.querySelectorAll('.workbench-header,.workbench-context,.page-heading,.r4-replay')].forEach(node=>{if(node)observer?.observe(node);});
    window.addEventListener('resize',queue);queue();
    return()=>{observer?.disconnect();window.removeEventListener('resize',queue);cancelAnimationFrame(task);};
  },[]);
  return <div ref={element} className="lab-layout workbench-layout">
    {story&&<aside className="workbench-agents" aria-label="Agents and recorded goals">{story}</aside>}
    <div className="workbench-map">{graph}</div>
    <div className="workbench-casefile">{inspector}{investigation}</div>
  </div>;
}
