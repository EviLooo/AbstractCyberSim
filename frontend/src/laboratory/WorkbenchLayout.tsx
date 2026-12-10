import {useLayoutEffect,useRef,type ReactNode} from 'react';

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
      // Include controls, legend, replay and their actual wrapping in the budget.
      const height=Math.max(180,Math.min(540,window.innerHeight-(mapBox.top+window.scrollY)-(mapBox.height-canvasBox.height)-20));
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
