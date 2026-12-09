import {agentName} from './language';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import cytoscape from 'cytoscape';
import {Monitor,Router} from 'lucide-react';
import type { Frame, Run } from './types';
import { projectNetwork, projectTeam, projectLinkCount } from './projection';
import {networkLayout} from './laboratory/networkLayout';
import {focusedAccess,zoneRelations} from './laboratory/networkContext';
import ZoneOverview from './laboratory/ZoneOverview';

type ScreenLabel={id:string;label:string;x:number;y:number;width:number;nodeSize:number;kind:'host'|'zone'|'edge';boxWidth?:number;boxHeight?:number;color?:string;router?:boolean};
export default function Network({ frame, run, view, mode, selected = null, focus=null,actionTarget=null,actionZone=null, targetText=null,onSelect,onSelectActor }: { frame: Frame; run: Run; view: string; mode: 'network' | 'team'; selected?: string | null; focus?:string|null;actionTarget?:string|null;actionZone?:string|null;targetText?:string|null;onSelect: (id: string | null) => void;onSelectActor?:(id:string)=>void }) {
  const container = useRef<HTMLDivElement>(null);
  const cy = useRef<cytoscape.Core | null>(null);
  const [zoom, setZoom] = useState(1);
  const [labelState,setLabels]=useState<{frame:Frame;view:string;mode:string;runId:string;labels:ScreenLabel[]}|null>(null);
  const labelsReady=labelState?.frame===frame&&labelState.view===view&&labelState.mode===mode&&labelState.runId===run.id;
  const labels=labelsReady?labelState.labels:[];
  const projection = useMemo(() => projectNetwork(frame, view), [frame, view]);
  const access=useMemo(()=>focusedAccess(frame,view,focus,projection.hosts),[frame,view,focus,projection]);
  const relations=useMemo(()=>zoneRelations(projection,view!=='truth'),[projection,view]);
  const selectNode=(id:string)=>{if(mode==='team'&&onSelectActor)onSelectActor(id);else onSelect(id);};
  const baseColors=useMemo(()=>new Map(projection.hosts.map(h=>[h.id,h.color])),[projection]);
  const scope=`${run.id}:${view}`;
  const [zoneFocus,setZoneFocus]=useState<{scope:string;id:string}|null>(null);
  useEffect(()=>{setZoneFocus(previous=>previous?.scope===scope&&projection.zones.some(z=>z.id===previous.id)?previous:null);},[scope,projection.zones]);
  const focusedZone=mode==='network'&&zoneFocus?.scope===scope&&projection.zones.some(z=>z.id===zoneFocus.id)?zoneFocus.id:null;
  const [summary,setSummary]=useState(false);
  const fitCommand=useRef<(()=>void)|null>(null),touchCamera=useRef<(()=>void)|null>(null);
  const actors = Object.keys(frame.private_views).sort();
  const hierarchy = run.architecture === 'hierarchy';
  const choices = mode === 'network'
    ? projection.hosts.map(host => ({ id: host.id, label: host.label.replaceAll('\n', ' · ') }))
    : [...actors, ...(hierarchy ? ['Coordinator'] : [])].map(id => ({ id, label: agentName(id) }));
  const selectedIndex = choices.findIndex(choice => choice.id === selected);
  const previousKey = useRef('');
  const remembered = useRef<{ zoom: number; pan: cytoscape.Position; fitted:boolean;manual:boolean;size:{width:number;height:number};positions: Map<string, cytoscape.Position> } | null>(null);
  useLayoutEffect(() => {
    if (!container.current) return;
    const hosts = projection.hosts;
    // Discovery may add a zone before an existing zone. Reusing the old
    // absolute positions then overlaps hosts belonging to different parents.
    // Retain the camera only while the displayed node/zone inventory is stable.
    const inventory = mode==='network' ? hosts.map(h=>`${h.id}:${h.subnet}`).sort().join('|') : Object.keys(frame.private_views).join('|');
    const layoutKey = `${run.id}:${run.architecture}:${mode}:${view}:${inventory}:${focusedZone??''}`;
    const sameView = previousKey.current === layoutKey;
    const camera = sameView ? remembered.current : null;
    const savedPositions = camera?.positions || new Map<string, cytoscape.Position>();
    const initialSize=container.current.getBoundingClientRect();
    let size=camera?.size??{width:initialSize.width,height:initialSize.height};
    const visibleZones=focusedZone?projection.zones.filter(z=>z.id===focusedZone):projection.zones;
    const visibleHosts=focusedZone?hosts.filter(h=>h.subnet===focusedZone):hosts;
    let geometry=networkLayout(visibleHosts,visibleZones,{width:size.width||800,height:size.height||500},projection.edges);
    setSummary(mode==='network'&&!focusedZone&&geometry.summary);
    let elements: cytoscape.ElementDefinition[] = [];
    if (mode === 'network') {
      const zones = projection.zones;
      elements = zones.map(s => {const cell=geometry.cells.find(c=>c.id===s.id);return { data: { id: 'zone-' + s.id, label:s.label,zoneWidth:Math.max(1,(cell?.width??40)-24),zoneHeight:Math.max(1,(cell?.height??40)-24) }, classes: 'zone'+(focusedZone&&focusedZone!==s.id?' outside-zone':''), selectable: false };});
      for (const host of hosts) {
        const position = savedPositions.get(host.id)||geometry.positions.get(host.id)||{x:0,y:0};
        elements.push({ data: { id: host.id, label: host.target ? host.label + '\n[target]' : host.label, parent: 'zone-' + host.subnet, color:host.color, target:host.target ? 'TARGET' : '' }, position, classes: [host.router?'router':'',focusedZone&&focusedZone!==host.subnet?'outside-zone':''].join(' ') });
      }
      const ids = new Set(hosts.map(h => h.id));
      elements.push(...projection.edges.filter(e => ids.has(e.source) && ids.has(e.target)).map(e => ({ data: { ...e, label: e.label??'' },classes:[e.evidence_id?'observed-probe':'',e.reported||e.stale?'reported-probe':'',e.failed?'failed-probe':''].join(' ') })));
      // Agent view intentionally does not infer a routing graph from truth.
    } else {
      const actors = Object.keys(frame.private_views);
      const hierarchy = run.architecture === 'hierarchy';
      elements = [...actors, ...(hierarchy ? ['Coordinator'] : [])].map(id => ({ data: { id, label: agentName(id), color: id === 'Coordinator' ? '#a74327' : '#366661' }, ...(savedPositions.has(id)?{position:savedPositions.get(id)}:{}) }));
      for (const link of projectTeam(frame,run,frame.tick)) elements.push({data:{id:link.sender + '-to-' + link.recipient,source:link.sender,target:link.recipient,label:String(projectLinkCount(frame,view,link.sender,link.recipient)??'—')},classes:link.active ? 'communication-link' : 'communication-link interrupted'});
    }
    cy.current?.destroy();
    const instance = cytoscape({ container: container.current, elements, style: [
      { selector: 'node', style: { 'background-color': 'data(color)', 'label': 'data(label)', 'width': 32, 'height': 32, 'font-size': 14, 'font-family': 'Consolas, monospace', 'color': '#243833', 'text-valign': 'bottom', 'text-margin-y': 9, 'text-wrap': 'wrap', 'text-max-width':'150px', 'border-width': 2, 'border-color': '#fff', 'overlay-opacity': 0 } },
      { selector: 'node.router', style: { 'shape': 'diamond', 'width': 23, 'height': 23 } },
      { selector: 'node.zone', style: { 'background-color': '#eff2ed', 'background-opacity': 0.9, 'border-color': '#d5ddd6', 'border-width': 1, 'shape': 'round-rectangle', 'padding': '30px', 'text-valign': 'top', 'text-halign': 'center', 'text-margin-y': -12, 'font-size': 12, 'color': '#5a6e64' } },
      { selector: 'edge', style: { 'width': 1.4, 'line-color': '#c3cec7', 'curve-style': 'bezier', 'label': 'data(label)', 'font-size': 10, 'color': '#4c6761', 'text-background-color': '#f7f8f3', 'text-background-opacity': 1, 'text-background-padding': '3px' } },
      { selector: 'node:selected', style: { 'border-color': '#b85a37', 'border-width': 4 } }
      ,{selector:'edge.communication-link',style:{'target-arrow-shape':'triangle','target-arrow-color':'#8ba49a','control-point-step-size':30}}
      ,{selector:'edge.interrupted',style:{'line-color':'#a74327','target-arrow-color':'#a74327','line-style':'dashed'}}
      ,{selector:'edge.observed-probe',style:{'target-arrow-shape':'triangle','target-arrow-color':'#476c91','line-color':'#476c91'}}
      ,{selector:'edge.reported-probe',style:{'line-style':'dashed'}}
      ,{selector:'edge.failed-probe',style:{'line-color':'#a74327','target-arrow-color':'#a74327'}}
      // Labels are a screen-space layer: zoom never shrinks their text below 12px.
      ,{selector:'node, edge',style:{'text-opacity':0}}
      ,{selector:'node',style:{'label':''}}
      ,{selector:'node.zone',style:{'padding':'12px','min-width':'data(zoneWidth)','min-height':'data(zoneHeight)'}}
      ,{selector:'.outside-zone',style:{'display':'none'}}
    ], layout: camera ? {name:'preset',padding:25} : mode === 'team' ? { name: 'circle', radius: Math.max(120, actors.length * 32), avoidOverlap: true, padding: 50 } : { name: 'preset', padding: 25 }, minZoom: 0.05, maxZoom: 3 });
    let fitted=camera?.fitted??false;
    let manual=camera?.manual??false;
    let automaticCamera:{zoom:number;pan:cytoscape.Position}|null=camera&&!manual?{zoom:camera.zoom,pan:camera.pan}:null;
    if (camera) { instance.zoom(camera.zoom); instance.pan(camera.pan); }
    else if (instance.zoom() > 1.2) { instance.zoom(1.2); instance.center(); }
    instance.on('tap', 'node', event => { if (!event.target.hasClass('zone')) selectNode(event.target.id()); });
    instance.on('tap', event => {if(event.target===instance)onSelect(null);});
    instance.on('zoom',()=>setZoom(instance.zoom()));
    setZoom(instance.zoom());
    cy.current = instance;
    let alive=true;
    const updateLabels=()=>{
      if(!alive||instance.destroyed())return;
      const next:ScreenLabel[]=[];
      instance.nodes().forEach(node=>{
        if(node.hasClass('outside-zone'))return;
        const point=node.renderedPosition(),parent=node.hasClass('zone');
        const box=node.renderedBoundingBox({includeLabels:false,includeOverlays:false});
        if(!Number.isFinite(point.x)||!Number.isFinite(point.y))return;
        next.push({id:node.id(),label:String(node.data('label')??''),x:parent?box.x1+box.w/2:point.x,y:parent?box.y1-22:point.y,width:parent?Math.max(100,box.w):120,nodeSize:node.renderedHeight(),kind:parent?'zone':'host',boxWidth:box.w,boxHeight:box.h,color:String(node.data('color')??''),router:node.hasClass('router')});
      });
      const hosts=next.filter(label=>label.kind==='host');
      for(const label of hosts){const near=hosts.filter(other=>other!==label&&Math.abs(other.y-label.y)<24).map(other=>Math.abs(other.x-label.x));if(near.length)label.width=Math.max(64,Math.min(140,Math.min(...near)-8));}
      instance.edges().forEach(edge=>{const text=String(edge.data('label')??'');if(!text||edge.source().hasClass('outside-zone')||edge.target().hasClass('outside-zone'))return;const a=edge.source().renderedPosition(),b=edge.target().renderedPosition(),length=Math.hypot(b.x-a.x,b.y-a.y)||1;const point={x:(a.x+b.x)/2-(b.y-a.y)/length*12,y:(a.y+b.y)/2+(b.x-a.x)/length*12};if(Number.isFinite(point.x)&&Number.isFinite(point.y))next.push({id:edge.id(),label:text,x:point.x,y:point.y,width:180,nodeSize:0,kind:'edge'});});
      setLabels({frame,view,mode,runId:run.id,labels:next});
    };
    instance.on('pan zoom position select unselect',updateLabels);
    updateLabels();
    previousKey.current = layoutKey;
    const applyGeometry=()=>{
      if(mode!=='network')return;
      instance.batch(()=>{
        for(const cell of geometry.cells){const zone=instance.getElementById('zone-'+cell.id);zone.data({zoneWidth:Math.max(1,cell.width-24),zoneHeight:Math.max(1,cell.height-24)});}
        geometry.positions.forEach((position,id)=>instance.getElementById(id).position(position));
      });
    };
    const fit=()=>{
      instance.fit(focusedZone?instance.elements(':visible'):undefined,40);
      if(instance.zoom()>1.2){instance.zoom(1.2);instance.center();}
      fitted=true;manual=false;automaticCamera={zoom:instance.zoom(),pan:{...instance.pan()}};setZoom(instance.zoom());updateLabels();
    };
    fitCommand.current=()=>{instance.resize();fit();};
    touchCamera.current=()=>{manual=true;};
    // Settle initial geometry until the user takes camera control. Later frame
    // refreshes restore the accepted camera; a resize never overrides that camera.
    const resize=()=>{
      if(instance.destroyed())return;
      instance.resize();
      const rect=container.current?.getBoundingClientRect();
      if(automaticCamera&&(Math.abs(instance.zoom()-automaticCamera.zoom)>1e-6||Math.abs(instance.pan().x-automaticCamera.pan.x)>.1||Math.abs(instance.pan().y-automaticCamera.pan.y)>.1))manual=true;
      if(rect&&rect.width>0&&rect.height>0&&(!fitted||(!manual&&(Math.abs(rect.width-size.width)>1||Math.abs(rect.height-size.height)>1)))){
        size={width:rect.width,height:rect.height};
        geometry=networkLayout(visibleHosts,visibleZones,size,projection.edges);
        setSummary(mode==='network'&&!focusedZone&&geometry.summary);
        applyGeometry();fit();
      }
      updateLabels();
    };
    const observer=typeof ResizeObserver==='undefined'?null:new ResizeObserver(resize);
    const userCamera=()=>{fitted=true;manual=true;};
    container.current.addEventListener('wheel',userCamera,{passive:true});
    container.current.addEventListener('pointerdown',userCamera);
    resize();
    const layoutFrame=requestAnimationFrame(resize);
    observer?.observe(container.current);
    return () => {
      alive=false;
      observer?.disconnect();cancelAnimationFrame(layoutFrame);
      container.current?.removeEventListener('wheel',userCamera);
      container.current?.removeEventListener('pointerdown',userCamera);
      const positions = new Map<string, cytoscape.Position>();
      instance.nodes().forEach(node => { if (!node.isParent()) positions.set(node.id(), { ...node.position() }); });
      remembered.current = { fitted,manual,size,zoom: instance.zoom(), pan: { ...instance.pan() }, positions };
      fitCommand.current=null;touchCamera.current=null;
      instance.destroy(); cy.current = null;
    };
  }, [frame, projection, run.id, run.architecture, mode, view, onSelect,onSelectActor,focusedZone]);
  useEffect(() => {
    cy.current?.nodes().unselect();
    if (selectedIndex >= 0 && selected) cy.current?.getElementById(selected).select();
    // A Story/Inspector selection may belong to the other graph mode.
    // Do not clear it just because this canvas has no matching node.
  }, [selected, selectedIndex, frame, run.id, run.architecture, mode, view, onSelect]);

  useLayoutEffect(()=>{
    // Scope coloration is independent of graph layout and camera.
    if(mode!=='network'||!cy.current)return;
    const instance=cy.current;
    instance.batch(()=>projection.hosts.forEach(host=>instance.getElementById(host.id).data('color',access.get(host.id)?.color??host.color)));
  },[access,projection,mode,focusedZone]);
  function changeZoom(factor: number) {
    const instance = cy.current;
    if (!instance) return;
    touchCamera.current?.();
    instance.zoom({ level: Math.max(0.05, Math.min(3, instance.zoom() * factor)), renderedPosition: { x: instance.width() / 2, y: instance.height() / 2 } });
  }
  function fitVisible() {
    const instance = cy.current;
    if (!instance) return;
    fitCommand.current?.();
  }
  const overview=mode==='network'&&summary&&!focusedZone;
  const choose=(id:string|null)=>{if(id&&overview){const host=projection.hosts.find(h=>h.id===id);if(host)setZoneFocus({scope,id:host.subnet});}if(id)selectNode(id);else onSelect(null);};
  return <>
    <div className="graph-tools" role="group" aria-label="Graph controls">
      <div className="graph-camera">
        <button type="button" className="secondary" aria-label="Zoom out" disabled={overview||!choices.length || zoom <= 0.05} onClick={() => changeZoom(1 / 1.25)}>−</button>
        <span className="graph-zoom" aria-label="Graph zoom">{overview?'Zones':`${Math.round(zoom * 100)}%`}</span>
        <button type="button" className="secondary" aria-label="Zoom in" disabled={overview||!choices.length || zoom >= 3} onClick={() => changeZoom(1.25)}>+</button>
        <button type="button" className="secondary" disabled={overview||!choices.length} title={overview?'All available zones already fit. Open a zone to fit its devices.':undefined} onClick={fitVisible}>Fit graph</button>
      </div>
      <label className="graph-node-picker"><span>Inspect node</span><select value={selectedIndex < 0 ? '' : String(selectedIndex)} onChange={event => choose(event.target.value === '' ? null : choices[Number(event.target.value)].id)}><option value="">Choose a visible node</option>{choices.map((choice, index) => <option key={choice.id} value={index}>{choice.label}</option>)}</select></label>
      <button type="button" className="secondary graph-clear" title="Clear selection" disabled={selectedIndex < 0&&!focus} onClick={() => onSelect(null)}>Clear selection</button>
    </div>
    <div className="graph-selection" role="status">{selectedIndex >= 0 ? `Selected: ${choices[selectedIndex].label} · details in Inspector` : 'Choose a node in the graph or the list to inspect it.'}</div>
    {mode==='network'&&focus&&<div className="r4-map-focus">
      <strong>{agentName(focus)} focus</strong>
      {access.size?<span>Colors show this agent’s recorded access</span>:<span>Access for this agent is not available in this lens</span>}
      {targetText&&<span title={targetText}>{actionTarget||actionZone?'Recorded target: '+targetText:'Target not resolved in this lens: '+targetText}</span>}
      {actionZone&&focusedZone!==actionZone&&<button type="button" className="record-link" onClick={()=>setZoneFocus({scope,id:actionZone})}>Open target zone</button>}
    </div>}
    <div className="graph-stage"><div className="graph" style={{visibility:labelsReady?'visible':'hidden',opacity:overview?0:1,pointerEvents:overview?'none':undefined}} ref={container} aria-hidden={overview||undefined} aria-label={mode === 'network' ? 'CybORG network graph' : 'Agent communication graph'}/>
      {focusedZone&&<button className="r4-zone-return" onClick={()=>setZoneFocus(null)}>All {projection.zones.length} available zones</button>}
      {overview&&<ZoneOverview zones={projection.zones} hosts={projection.hosts} relations={relations} targetZone={actionZone??projection.hosts.find(h=>h.id===actionTarget)?.subnet??null} truth={view==='truth'} hasFocus={!!focus} onClear={()=>onSelect(null)} onOpen={id=>setZoneFocus({scope,id})}/>}
      <div className="r4-map-labels" hidden={overview}>{labels.map(label=>label.kind==='host'?<span key={label.id}>
        {mode==='network'&&<button type="button" aria-label={`Select ${label.label.replaceAll('\n',' · ')} on network`} title={label.label.replaceAll('\n',' · ')} onClick={()=>selectNode(label.id)} className={'r4-node-icon'+(label.router?' router':'')+(selected===label.id?' selected':'')} data-access={access.get(label.id)?.label} style={{left:label.x,top:label.y,background:access.get(label.id)?.color??baseColors.get(label.id)??label.color}}>{label.router?<Router size={16}/>:<Monitor size={18}/>}</button>}
        {mode==='network'&&actionTarget===label.id&&<span className="r4-target-ring" aria-label="Recorded action target; access state unchanged" style={{left:label.x,top:label.y,width:label.nodeSize+18,height:label.nodeSize+18}}/>}
        <button type="button" className="r4-map-label" aria-label={`Inspect ${label.label.replaceAll('\n',' · ')}`} title={label.label.replaceAll('\n',' · ')} onClick={()=>selectNode(label.id)} style={{left:label.x,top:label.y+Math.max(16,label.nodeSize/2)+5,maxWidth:label.width}}><span>{label.label.split('\n')[0]}</span>{selected===label.id&&label.label.includes('\n')&&<small>{label.label.split('\n').slice(1).join(' · ')}</small>}</button>
      </span>:<span key={label.id} className={'r4-map-annotation '+label.kind} style={{left:label.x,top:label.y,maxWidth:label.width}} title={label.label}>{label.label}</span>)}</div>
      {!choices.length && <p className="graph-empty">No nodes are available in this view at this tick.</p>}</div>
    {actionTarget&&mode==='network'&&projection.hosts.some(h=>h.id===actionTarget)&&<p className="r4-target-note">Dashed ring: recorded proposal target · access state unchanged.</p>}
  </>;
}
