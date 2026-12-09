import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import cytoscape from 'cytoscape';
import {Monitor,Router,Server} from 'lucide-react';
import {agentName} from './language';
import type {Frame,Run} from './types';
import {projectNetwork,projectTeam,projectLinkCount} from './projection';
import {defaultTopologyLevel,networkLayout,topologyPositions} from './laboratory/networkLayout';
import {focusedAccess,zoneRelations} from './laboratory/networkContext';
import ZoneOverview,{shortZoneLabel,ZoneNode,type TopologyLevel} from './laboratory/ZoneOverview';

type ScreenLabel={id:string;label:string;x:number;y:number;width:number;nodeSize:number;kind:'host'|'group'|'edge'|'aggregate';zoneId?:string;color?:string;router?:boolean;caption?:boolean;glyphSize?:number};
type Camera={zoom:number;pan:cytoscape.Position;fitted:boolean;manual:boolean;size:{width:number;height:number};positions:Map<string,cytoscape.Position>};
type Props={frame:Frame;run:Run;view:string;mode:'network'|'team';selected?:string|null;focus?:string|null;actionTarget?:string|null;actionZone?:string|null;targetText?:string|null;onSelect:(id:string|null)=>void;onSelectActor?:(id:string)=>void};

export default function Network({frame,run,view,mode,selected=null,focus=null,actionTarget=null,actionZone=null,targetText=null,onSelect,onSelectActor}:Props) {
  const container=useRef<HTMLDivElement>(null);
  const cy=useRef<cytoscape.Core|null>(null);
  const [zoom,setZoom]=useState(1);
  const fitCommand=useRef<(()=>void)|null>(null),touchCamera=useRef<(()=>void)|null>(null);
  const cameras=useRef(new Map<string,Camera>());
  const projection=useMemo(()=>projectNetwork(frame,view),[frame,view]);
  const hostsById=useMemo(()=>new Map(projection.hosts.map(h=>[h.id,h])),[projection]);
  const zonesById=useMemo(()=>new Map(projection.zones.map(z=>[z.id,z])),[projection]);
  const access=useMemo(()=>focusedAccess(frame,view,focus,projection.hosts),[frame,view,focus,projection]);
  const relations=useMemo(()=>zoneRelations(projection,view!=='truth'),[projection,view]);
  const summaries=useMemo(()=>{
    const result=new Map(projection.zones.map(zone=>[zone.id,{hosts:0,basic:0,administrators:0}]));
    for(const host of projection.hosts){
      const summary=result.get(host.subnet);
      if(!summary)continue;
      summary.hosts++;
      if(access.get(host.id)?.level==='basic')summary.basic++;
      if(access.get(host.id)?.level==='administrator')summary.administrators++;
    }
    return result;
  },[projection,access]);
  const scope=JSON.stringify([run.id,view]);
  const [zoneFocus,setZoneFocus]=useState<{scope:string;id:string}|null>(null);
  const [preference,setPreference]=useState<{scope:string;level:TopologyLevel}>(()=>({scope,level:defaultTopologyLevel(projection.hosts,projection.zones)}));
  const defaultLevel=defaultTopologyLevel(projection.hosts,projection.zones);
  const canExpand=projection.hosts.length>0&&projection.hosts.length<=96&&projection.zones.length<=18;
  const focusedZone=mode==='network'&&zoneFocus?.scope===scope?zonesById.get(zoneFocus.id):undefined;
  const level=preference.scope===scope?preference.level:defaultLevel;
  const availableLevel=level==='devices'&&!canExpand&&projection.zones.length?'overview':level;
  const overview=mode==='network'&&!focusedZone&&availableLevel==='overview';
  const scene=mode==='team'?'team':focusedZone?'zone':overview?'overview':'devices';
  const sceneKey=JSON.stringify([scope,scene,focusedZone?.id]);
  const [labelState,setLabels]=useState<{frame:Frame;key:string;labels:ScreenLabel[]}|null>(null);
  const labelsReady=labelState?.frame===frame&&labelState.key===sceneKey;
  const labels=labelsReady?labelState.labels:[];
  const targetZone=actionZone&&zonesById.has(actionZone)?actionZone:(actionTarget?hostsById.get(actionTarget)?.subnet:null);
  const actors=useMemo(()=>Object.keys(frame.private_views).sort(),[frame.private_views]),hierarchy=run.architecture==='hierarchy';
  const selectNode=(id:string)=>{if(mode==='team'&&onSelectActor)onSelectActor(id);else onSelect(id);};
  const openZone=(id:string)=>setZoneFocus({scope,id});
  const choices=mode==='network'?projection.hosts.map(host=>({id:host.id,label:host.label.replaceAll('\n',' · ')}))
    :[...actors,...(hierarchy?['Coordinator']:[])].map(id=>({id,label:agentName(id)}));
  const selectedIndex=choices.findIndex(choice=>choice.id===selected);
  const zoneHostCount=focusedZone?summaries.get(focusedZone.id)?.hosts??0:projection.hosts.length;
  useEffect(()=>{if(preference.scope!==scope)setPreference({scope,level:defaultLevel});},[preference.scope,scope,defaultLevel]);
  useEffect(()=>{setZoneFocus(previous=>previous?.scope===scope&&zonesById.has(previous.id)?previous:null);},[scope,zonesById]);

  useLayoutEffect(()=>{
    const canvas=container.current;
    if(!canvas)return;
    const visibleZones=focusedZone?[focusedZone]:projection.zones;
    const visibleHosts=focusedZone?projection.hosts.filter(h=>h.subnet===focusedZone.id):projection.hosts;
    const inventory=scene==='team'?actors:overview?visibleZones.map(z=>z.id).sort():visibleHosts.map(h=>[h.id,h.subnet]).sort((a,b)=>a[0].localeCompare(b[0]));
    const key=JSON.stringify([sceneKey,run.architecture,inventory]);
    const camera=cameras.current.get(key);
    const initialRect=canvas.getBoundingClientRect();
    let size=camera?.size??{width:initialRect.width,height:initialRect.height};
    const geometryFor=(w:number,h:number)=>{
      const bounds={width:w||800,height:h||500};
      if(scene==='team')return {positions:new Map<string,cytoscape.Position>(),cells:[]};
      return overview?{positions:topologyPositions(visibleZones,relations,bounds),cells:[]}:networkLayout(visibleHosts,visibleZones,bounds,projection.edges);
    };
    let geometry=geometryFor(size.width,size.height);
    const pos=(id:string,fallbackKey=id)=>camera?.positions.get(id)??geometry.positions.get(fallbackKey);
    const groupId=(id:string)=>'zone-'+id;
    const elements:cytoscape.ElementDefinition[]=[];
    if(overview){
      for(const zone of visibleZones)elements.push({data:{id:groupId(zone.id),zoneId:zone.id,label:zone.label,color:'#dce8f4'},position:pos(groupId(zone.id),zone.id),selectable:false,classes:'aggregate-zone'});
      for(const r of relations)elements.push({data:{id:'relation-'+JSON.stringify([r.source,r.target]),source:groupId(r.source),target:groupId(r.target),count:r.count},classes:['zone-relation',view!=='truth'?'observed-probe':'',r.reported||r.stale?'reported-probe':'',r.failed===r.count?'failed-probe':''].join(' ')});
    }else if(scene!=='team'){
      for(const cell of geometry.cells)elements.push({data:{id:groupId(cell.id),zoneId:cell.id,label:cell.label,zoneWidth:Math.max(1,cell.width-24),zoneHeight:Math.max(1,cell.height-24)},selectable:false,classes:'zone'});
      const visibleIds=new Map(visibleHosts.map(host=>[host.id,host.subnet]));
      const parents=new Set(visibleZones.map(z=>z.id));
      for(const host of visibleHosts)elements.push({data:{id:host.id,label:host.target?host.label+'\n[target]':host.label,...(parents.has(host.subnet)?{parent:groupId(host.subnet)}:{}),color:host.color},position:pos(host.id),classes:host.router?'router':''});
      for(const e of projection.edges){
        if(!visibleIds.has(e.source)||!visibleIds.has(e.target))continue;
        elements.push({data:{...e,label:e.label??''},classes:[visibleIds.get(e.source)!==visibleIds.get(e.target)?'inter-zone':'',e.evidence_id?'observed-probe':'',e.reported||e.stale?'reported-probe':'',e.failed?'failed-probe':''].join(' ')});
      }
    }else{
      for(const id of [...Object.keys(frame.private_views),...(hierarchy?['Coordinator']:[])])elements.push({data:{id,label:agentName(id),color:id==='Coordinator'?'#a74327':'#366661'},position:pos(id)});
      for(const link of projectTeam(frame,run,frame.tick))elements.push({data:{id:link.sender+'-to-'+link.recipient,source:link.sender,target:link.recipient,label:String(projectLinkCount(frame,view,link.sender,link.recipient)??'—')},classes:link.active?'communication-link':'communication-link interrupted'});
    }
    cy.current?.destroy();
    const instance=cytoscape({container:canvas,elements,style:[
      {selector:'node',style:{'background-color':'data(color)','width':32,'height':32,'border-width':2,'border-color':'#fff','overlay-opacity':0}},
      {selector:'node.router',style:{shape:'diamond',width:24,height:24}},
      {selector:'node.zone',style:{'background-color':'#dce8f4','background-opacity':.26,'border-color':'#becfe2','border-opacity':.8,'border-width':1,shape:'round-rectangle',padding:'12px','min-width':'data(zoneWidth)','min-height':'data(zoneHeight)','z-compound-depth':'bottom'}},
      {selector:'node.aggregate-zone',style:{width:25,height:25,'border-width':1,'border-color':'#7897b7'}},
      {selector:'edge',style:{width:1.4,'line-color':'#aebfba','curve-style':'bezier','z-index':1}},
      {selector:'edge.inter-zone,edge.zone-relation',style:{width:2,'line-color':'#6586a8','z-index':2}},
      {selector:'node:selected',style:{'border-color':'#b85a37','border-width':4}},
      {selector:'edge.communication-link',style:{'target-arrow-shape':'triangle','target-arrow-color':'#8ba49a','control-point-step-size':30}},
      {selector:'edge.interrupted',style:{'line-color':'#a74327','target-arrow-color':'#a74327','line-style':'dashed'}},
      {selector:'edge.observed-probe',style:{'target-arrow-shape':'triangle','target-arrow-color':'#476c91','line-color':'#476c91'}},
      {selector:'edge.reported-probe',style:{'line-style':'dashed'}},
      {selector:'edge.failed-probe',style:{'line-color':'#a74327','target-arrow-color':'#a74327'}},
    ],layout:!camera&&scene==='team'?{name:'circle',radius:Math.max(120,actors.length*32),avoidOverlap:true,padding:50}:{name:'preset',padding:25},minZoom:.05,maxZoom:3,autoungrabify:scene!=='team'});
    let fitted=camera?.fitted??false,manual=camera?.manual??false,alive=true;
    let automaticCamera:{zoom:number;pan:cytoscape.Position}|null=camera&&!manual?{zoom:camera.zoom,pan:camera.pan}:null;
    if(camera){instance.zoom(camera.zoom);instance.pan(camera.pan);}
    else if(instance.zoom()>1.2){instance.zoom(1.2);instance.center();}
    instance.on('tap','node',event=>{
      if(event.target.hasClass('aggregate-zone'))setZoneFocus({scope,id:String(event.target.data('zoneId'))});
      else if(!event.target.hasClass('zone')){
        if(scene==='team'&&onSelectActor)onSelectActor(event.target.id());else onSelect(event.target.id());
      }
    });
    instance.on('tap',event=>{if(event.target===instance)onSelect(null);});
    instance.on('zoom',()=>setZoom(instance.zoom()));
    setZoom(instance.zoom());cy.current=instance;
    const updateLabels=()=>{
      if(!alive||instance.destroyed())return;
      const next:ScreenLabel[]=[];
      instance.nodes().forEach(node=>{
        const point=node.renderedPosition(),group=node.hasClass('zone'),aggregate=node.hasClass('aggregate-zone');
        const box=node.renderedBoundingBox({includeLabels:false,includeOverlays:false});
        if(!Number.isFinite(point.x)||!Number.isFinite(point.y))return;
        next.push({id:node.id(),zoneId:node.data('zoneId'),label:String(node.data('label')??''),x:group?box.x1+box.w/2:point.x,y:group?box.y1-10:point.y,
          width:group?Math.max(80,box.w):120,nodeSize:node.renderedHeight(),kind:group?'group':aggregate?'aggregate':'host',color:node.data('color'),router:node.hasClass('router')});
      });
      const hosts=next.filter(label=>label.kind==='host');
      for(const label of hosts){
        let horizontal=Infinity,vertical=Infinity,distance=Infinity;
        for(const other of hosts){
          if(other===label)continue;
          const dx=Math.abs(other.x-label.x),dy=Math.abs(other.y-label.y);
          if(dy<24)horizontal=Math.min(horizontal,dx);
          if(dx<43)vertical=Math.min(vertical,dy);
          distance=Math.min(distance,Math.hypot(dx,dy));
        }
        label.width=Math.max(48,Math.min(140,horizontal-7));
        // Keep readable text at dense scales; every host still has an icon,
        // full accessible label and picker entry, and captions return on zoom.
        label.caption=scene==='team'||size.width<=0||size.height<=0||(horizontal>=42&&vertical>=40);
        label.glyphSize=scene==='zone'?30:Math.max(17,Math.min(30,distance-5));
      }
      instance.edges().forEach(edge=>{
        const label=String(edge.data('label')??'');
        if(!label||scene==='devices'&&hosts.length>18&&instance.zoom()<.9)return;
        const a=edge.source().renderedPosition(),b=edge.target().renderedPosition(),length=Math.hypot(b.x-a.x,b.y-a.y)||1;
        const x=(a.x+b.x)/2-(b.y-a.y)/length*12,y=(a.y+b.y)/2+(b.x-a.x)/length*12;
        if(Number.isFinite(x)&&Number.isFinite(y))next.push({id:edge.id(),label,x,y,width:180,nodeSize:0,kind:'edge'});
      });
      setLabels({frame,key:sceneKey,labels:next});
    };
    instance.on('pan zoom position select unselect',updateLabels);
    const applyGeometry=()=>{
      if(scene==='team')return;
      instance.batch(()=>{
        for(const cell of geometry.cells)instance.getElementById(groupId(cell.id)).data({zoneWidth:Math.max(1,cell.width-24),zoneHeight:Math.max(1,cell.height-24)});
        geometry.positions.forEach((position,id)=>instance.getElementById(overview?groupId(id):id).position(position));
      });
    };
    const fit=()=>{
      instance.fit(undefined,overview?42:40);
      if(instance.zoom()>1.2){instance.zoom(1.2);instance.center();}
      fitted=true;manual=false;automaticCamera={zoom:instance.zoom(),pan:{...instance.pan()}};setZoom(instance.zoom());updateLabels();
    };
    fitCommand.current=()=>{instance.resize();fit();};
    touchCamera.current=()=>{manual=true;};
    const resize=()=>{
      if(instance.destroyed())return;
      instance.resize();
      const rect=canvas.getBoundingClientRect();
      if(automaticCamera&&(Math.abs(instance.zoom()-automaticCamera.zoom)>1e-6||Math.abs(instance.pan().x-automaticCamera.pan.x)>.1||Math.abs(instance.pan().y-automaticCamera.pan.y)>.1))manual=true;
      if(rect.width>0&&rect.height>0&&(!fitted||(!manual&&(Math.abs(rect.width-size.width)>1||Math.abs(rect.height-size.height)>1)))){
        size={width:rect.width,height:rect.height};geometry=geometryFor(size.width,size.height);applyGeometry();fit();
      }else updateLabels();
    };
    const observer=typeof ResizeObserver==='undefined'?null:new ResizeObserver(resize);
    const userCamera=()=>{fitted=true;manual=true;};
    canvas.addEventListener('wheel',userCamera,{passive:true});canvas.addEventListener('pointerdown',userCamera);
    resize();const layoutFrame=requestAnimationFrame(resize);observer?.observe(canvas);
    return ()=>{
      alive=false;observer?.disconnect();cancelAnimationFrame(layoutFrame);
      canvas.removeEventListener('wheel',userCamera);canvas.removeEventListener('pointerdown',userCamera);
      const positions=new Map<string,cytoscape.Position>();
      instance.nodes().forEach(node=>{if(!node.hasClass('zone'))positions.set(node.id(),{...node.position()});});
      cameras.current.delete(key);cameras.current.set(key,{fitted,manual,size,zoom:instance.zoom(),pan:{...instance.pan()},positions});
      if(cameras.current.size>24)cameras.current.delete(cameras.current.keys().next().value!);
      fitCommand.current=null;touchCamera.current=null;instance.destroy();cy.current=null;
    };
    // Focus and record choice recolor this scene without rebuilding its graph or camera.
  },[frame,projection,relations,actors,hierarchy,run.id,run.architecture,view,scene,sceneKey,scope,overview,focusedZone,onSelect,onSelectActor]);

  useLayoutEffect(()=>{
    const instance=cy.current;
    if(!instance)return;
    instance.nodes().unselect();
    if(selectedIndex>=0&&selected)instance.getElementById(selected).select();
  },[selected,selectedIndex,frame,sceneKey]);
  useLayoutEffect(()=>{
    const instance=cy.current;
    if(mode!=='network'||!instance||overview)return;
    instance.batch(()=>projection.hosts.forEach(host=>instance.getElementById(host.id).data('color',access.get(host.id)?.color??host.color)));
  },[access,projection,mode,overview,sceneKey]);

  const changeZoom=(factor:number)=>{
    const instance=cy.current;if(!instance)return;
    touchCamera.current?.();
    instance.zoom({level:Math.max(.05,Math.min(3,instance.zoom()*factor)),renderedPosition:{x:instance.width()/2,y:instance.height()/2}});
  };
  const choose=(id:string|null)=>{
    const host=id?hostsById.get(id):null;
    if(mode==='network'&&host&&zonesById.has(host.subnet)&&(overview||focusedZone&&focusedZone.id!==host.subnet))openZone(host.subnet);
    if(id)selectNode(id);else onSelect(null);
  };
  return <>
    <div className="graph-tools" role="group" aria-label="Graph controls">
      <div className="graph-camera">
        <button type="button" className="secondary" aria-label="Zoom out" disabled={!choices.length||zoom<=.05} onClick={()=>changeZoom(1/1.25)}>−</button>
        <span className="graph-zoom" aria-label="Graph zoom">{Math.round(zoom*100)}%</span>
        <button type="button" className="secondary" aria-label="Zoom in" disabled={!choices.length||zoom>=3} onClick={()=>changeZoom(1.25)}>+</button>
        <button type="button" className="secondary" disabled={!choices.length} onClick={()=>fitCommand.current?.()}>Fit graph</button>
      </div>
      <label className="graph-node-picker"><span>Inspect node</span><select value={selectedIndex<0?'':String(selectedIndex)} onChange={event=>choose(event.target.value===''?null:choices[Number(event.target.value)].id)}><option value="">Choose a visible node</option>{choices.map((choice,index)=><option key={choice.id} value={index}>{choice.label}</option>)}</select></label>
      <button type="button" className="secondary graph-clear" title="Clear selection" disabled={selectedIndex<0&&!focus} onClick={()=>onSelect(null)}>Clear selection</button>
    </div>
    <div className="graph-selection" role="status">{selectedIndex>=0?`Selected: ${choices[selectedIndex].label} · details in Inspector`:'Choose a node in the graph or the list to inspect it.'}</div>
    {mode==='network'&&focus&&<div className="r4-map-focus">
      <strong>{agentName(focus)} focus</strong>
      {access.size?<span>{overview?'Badges count hosts with this agent’s recorded access':'Colors show this agent’s recorded access'}</span>:<span>Access for this agent is not available in this lens</span>}
      {targetText&&<span title={targetText}>{actionTarget||actionZone?'Recorded target: '+targetText:'Target not resolved in this lens: '+targetText}</span>}
      {targetZone&&focusedZone?.id!==targetZone&&<button type="button" className="record-link" onClick={()=>openZone(targetZone)}>Open target zone</button>}
    </div>}
    <div className="graph-stage" data-topology-level={scene}>
      <div className="graph" style={{visibility:labelsReady?'visible':'hidden'}} ref={container} aria-label={mode==='network'?'CybORG network graph':'Agent communication graph'}/>
      {mode==='network'&&!!projection.hosts.length&&<ZoneOverview zones={projection.zones} hosts={zoneHostCount} relations={relations} truth={view==='truth'} level={availableLevel} focused={focusedZone} canExpand={canExpand} onLevel={next=>setPreference({scope,level:next})} onBack={()=>setZoneFocus(null)}/>}
      <div className="r4-map-labels">{labels.map(label=>{
        if(label.kind==='aggregate'){
          const zone=zonesById.get(label.zoneId!),summary=summaries.get(label.zoneId!);
          return zone&&summary?<ZoneNode key={label.id} zone={zone} x={label.x} y={label.y} {...summary} target={targetZone===zone.id} open={()=>openZone(zone.id)}/>:null;
        }
        if(label.kind==='group'){
          const isTarget=!actionTarget&&targetZone===label.zoneId;
          return <button type="button" className="r4-map-annotation zone" key={label.id} data-proposal-target={isTarget||undefined} style={{left:label.x,top:label.y,maxWidth:label.width}} title={label.label} aria-label={`Open zone ${label.label}${isTarget?', recorded proposal target':''}`} onClick={()=>{if(label.zoneId)openZone(label.zoneId);}}>{shortZoneLabel(label.label)}</button>;
        }
        if(label.kind==='edge')return <span key={label.id} className="r4-map-annotation edge" style={{left:label.x,top:label.y,maxWidth:label.width}} title={label.label}>{label.label}</span>;
        const state=access.get(label.id),host=hostsById.get(label.id),full=label.label.replaceAll('\n',' · ');
        const knownHostname=mode==='network'&&(view==='truth'||frame.private_views[view]?.native.known.hostname.includes(label.id));
        const title=full+(knownHostname&&full!==label.id?' · '+label.id:'')+(state?' · '+state.label:'');
        const Icon=label.router?Router:/^SERVER\b/.test(label.label)?Server:Monitor;
        return <span key={label.id}>
          {mode==='network'&&<button type="button" aria-label={`Select ${full} on network`} title={title} onClick={()=>selectNode(label.id)} className={'r4-node-icon'+(label.router?' router':'')+(selected===label.id?' selected':'')} data-access={state?.label} style={{left:label.x,top:label.y,width:label.glyphSize,height:label.glyphSize,background:state?.color??host?.color??label.color}}><Icon size={Math.max(12,Math.min(18,(label.glyphSize??30)-7))} aria-hidden="true"/></button>}
          {mode==='network'&&actionTarget===label.id&&<span className="r4-target-ring" aria-label="Recorded action target; access state unchanged" style={{left:label.x,top:label.y,width:Math.max(label.nodeSize,label.glyphSize??0)+12,height:Math.max(label.nodeSize,label.glyphSize??0)+12}}/>}
          {(mode==='team'||label.caption||selected===label.id||actionTarget===label.id)&&<button type="button" className="r4-map-label" aria-label={`Inspect ${full}`} title={title} onClick={()=>selectNode(label.id)} style={{left:label.x,top:label.y+Math.max(label.glyphSize??30,label.nodeSize)/2+5,maxWidth:label.width}}><span>{label.label.split('\n')[0]}</span>{selected===label.id&&label.label.includes('\n')&&<small>{label.label.split('\n').slice(1).join(' · ')}</small>}</button>}
        </span>;
      })}</div>
      {!choices.length&&<p className="graph-empty">No nodes are available in this view at this tick.</p>}
    </div>
    {mode==='network'&&(targetZone||actionTarget&&hostsById.has(actionTarget))&&<p className="r4-target-note">Dashed outline: recorded proposal target · access state unchanged.</p>}
  </>;
}
