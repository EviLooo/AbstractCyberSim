// Geometry only: callers pass hosts, zones and edges from the active projection.
export type LayoutHost = {id:string;subnet:string;router?:boolean};
export type LayoutZone = {id:string;label:string};
export type CanvasSize = {width:number;height:number};
type Point = {x:number;y:number};
type Link = {source:string;target:string};

export function defaultTopologyLevel(hosts:LayoutHost[],zones:LayoutZone[]) {
  return zones.length>1&&(zones.length>4||hosts.length>18) ? 'overview' as const : 'devices' as const;
}

// Stable breadth-first placement within connected components. The tree is only
// a way to place nodes; non-tree links still render, and no tree edges are created.
export function topologyPositions(zones:LayoutZone[],links:Link[],size:CanvasSize,footprint:CanvasSize={width:146,height:46}) {
  const neighbors=new Map(zones.map(z=>[z.id,new Set<string>()]));
  const order=new Map(zones.map((zone,index)=>[zone.id,index]));
  for(const {source,target} of links){
    if(source===target||!neighbors.has(source)||!neighbors.has(target))continue;
    neighbors.get(source)!.add(target);neighbors.get(target)!.add(source);
  }
  const nearbyDegrees=new Map(zones.map(zone=>[zone.id,[...neighbors.get(zone.id)!].reduce((sum,id)=>sum+neighbors.get(id)!.size,0)]));
  const byDegree=(a:string,b:string)=>neighbors.get(b)!.size-neighbors.get(a)!.size||nearbyDegrees.get(b)!-nearbyDegrees.get(a)!||order.get(a)!-order.get(b)!;
  const seen=new Set<string>(),ranks=new Map<string,{depth:number;slot:number}>();
  const unlinked:string[]=[];
  let slots=0,maxDepth=0;
  for(const root of zones.map(z=>z.id).sort(byDegree)){
    if(seen.has(root))continue;
    seen.add(root);
    if(!neighbors.get(root)!.size){unlinked.push(root);continue;}
    const queue=[root],depths=new Map([[root,0]]),children=new Map<string,string[]>();
    for(let j=0;j<queue.length;j++){
      const id=queue[j],depth=depths.get(id)!;
      maxDepth=Math.max(maxDepth,depth);
      const direct:string[]=[];
      for(const next of [...neighbors.get(id)!].sort(byDegree)){
        if(seen.has(next))continue;
        seen.add(next);queue.push(next);depths.set(next,depth+1);direct.push(next);
      }
      children.set(id,direct);
    }
    // Allocate leaves in sibling order before taking the midpoint of each branch.
    // An explicit stack avoids recursion for a long recorded chain.
    const visit:{id:string;expanded:boolean}[]=[{id:root,expanded:false}];
    while(visit.length){
      const {id,expanded}=visit.pop()!,direct=children.get(id)!;
      if(direct.length&&!expanded){
        visit.push({id,expanded:true});
        for(let i=direct.length-1;i>=0;i--)visit.push({id:direct[i],expanded:false});
        continue;
      }
      const slot=direct.length?(ranks.get(direct[0])!.slot+ranks.get(direct.at(-1)!)!.slot)/2:slots++;
      ranks.set(id,{depth:depths.get(id)!,slot});
    }
  }
  const positions=new Map<string,Point>();
  const minX=footprint.width+28,minY=footprint.height+12;
  const freeWidth=Math.max(minX,size.width-120-footprint.width);
  const columns=Math.min(unlinked.length,Math.max(1,Math.floor((size.width-50)/minX)));
  const unlinkedRows=columns?Math.ceil(unlinked.length/columns):0;
  const depthGap=Math.max(minX,freeWidth/Math.max(1,maxDepth));
  const rowGap=Math.max(minY,(size.height-78-footprint.height)/Math.max(1,slots+unlinkedRows-1));
  for(const [id,{depth,slot}] of ranks)positions.set(id,{x:depth*depthGap,y:slot*rowGap});
  const center=maxDepth*depthGap/2;
  unlinked.forEach((id,i)=>{
    const row=Math.floor(i/columns),n=Math.min(columns,unlinked.length-row*columns);
    const gap=Math.max(minX,freeWidth/Math.max(1,n-1));
    positions.set(id,{x:center+(i%columns-(n-1)/2)*gap,y:(slots+row)*rowGap});
  });
  // Leave room for cell corners and use the same origin for hosts and groups.
  const x0=Math.min(0,...Array.from(positions.values(),p=>p.x))-footprint.width/2;
  positions.forEach(point=>{point.x-=x0;point.y+=footprint.height/2;});
  return positions;
}

export function networkLayout(hosts:LayoutHost[],zones:LayoutZone[],size:CanvasSize,links:Link[]=[],compact=false) {
  const members=new Map(zones.map(z=>[z.id,[] as LayoutHost[]]));
  const zoneByHost=new Map<string,string>();
  for(const host of hosts){members.get(host.subnet)?.push(host);zoneByHost.set(host.id,host.subnet);}
  const relations=links.flatMap(({source,target})=>{
    const left=zoneByHost.get(source),right=zoneByHost.get(target);
    return left&&right&&left!==right?[{source:left,target:right}]:[];
  });
  const maxHosts=Math.max(1,...Array.from(members.values(),items=>items.length));
  const single=zones.length===1;
  const columns=Math.min(single?5:4,Math.max(1,Math.ceil(Math.sqrt(maxHosts))));
  const rows=Math.ceil(maxHosts/columns);
  const width=single?Math.max(size.width-94,columns*78+30):Math.max(120,columns*66+34);
  const height=single?Math.max(size.height-94,rows*64+42):Math.max(90,rows*61+36);
  const anchors=topologyPositions(zones,relations,size,{width,height});
  if(compact&&zones.length>1){
    const shape=(size.width||800)/(size.height||500);
    const columns=Math.min(zones.length,Math.max(1,Math.round(Math.sqrt(zones.length*shape*height/width))));
    const order=[...anchors].sort(([,a],[,b])=>a.y-b.y||a.x-b.x);
    order.forEach(([id],index)=>anchors.set(id,{x:width/2+index%columns*(width+26),y:height/2+Math.floor(index/columns)*(height+32)}));
  }
  const cells=zones.map(zone=>{const point=anchors.get(zone.id)!;return{id:zone.id,label:zone.label,x:point.x-width/2,y:point.y-height/2,width,height};});
  const positions=new Map<string,Point>();
  const actualNeighbors=new Map<string,Set<string>>();
  for(const {source,target} of links){
    if(!actualNeighbors.has(source))actualNeighbors.set(source,new Set());
    if(!actualNeighbors.has(target))actualNeighbors.set(target,new Set());
    actualNeighbors.get(source)!.add(target);actualNeighbors.get(target)!.add(source);
  }
  for(const cell of cells){
    const local=members.get(cell.id)!;
    const routers=local.filter(h=>h.router);
    const router=routers.length===1?routers[0]:null;
    const linked=router?actualNeighbors.get(router.id):null;
    if(router&&linked&&local.length>=3&&local.length<=9&&local.some(host=>host!==router&&linked.has(host.id))){
      const x=cell.x+cell.width/2,y=cell.y+cell.height/2;
      positions.set(router.id,{x,y});
      const others=local.filter(host=>host!==router).sort((a,b)=>Number(linked.has(b.id))-Number(linked.has(a.id)));
      others.forEach((host,i)=>{
        const angle=-Math.PI/2+2*Math.PI*i/others.length;
        positions.set(host.id,{x:x+Math.cos(angle)*Math.min(230,cell.width*.35),y:y+Math.sin(angle)*Math.min(150,cell.height*.34)});
      });
      continue;
    }
    const cols=Math.min(columns,Math.max(1,local.length)),nRows=Math.ceil(local.length/cols);
    local.forEach((host,i)=>{
      const row=Math.floor(i/cols),n=Math.min(cols,local.length-row*cols),col=i%cols;
      const step=Math.min(174,(cell.width-22)/cols);
      positions.set(host.id,{x:cell.x+cell.width/2+(col-(n-1)/2)*step,y:cell.y+16+(row+.5)*(cell.height-24)/nRows});
    });
  }
  // Keep recorded hosts visible if an older frame lacks matching subnet
  // metadata, without adding a fictitious zone or a link.
  const ungrouped=hosts.filter(host=>!members.has(host.subnet));
  const lastRow=cells.length?Math.max(...cells.map(cell=>cell.y+cell.height))+52:55;
  const looseColumns=Math.max(1,Math.floor((size.width-80)/80));
  ungrouped.forEach((host,i)=>positions.set(host.id,{x:42+i%looseColumns*80,y:lastRow+Math.floor(i/looseColumns)*64}));
  return {cells,positions};
}

// The zone captions are HTML and do not shrink with Cytoscape's canvas.
// Fit their screen-space footprint as well as the graph nodes.
export function overviewLayout(zones:LayoutZone[],links:Link[],size:CanvasSize,footprint:CanvasSize={width:118,height:58}) {
  const positions=topologyPositions(zones,links,size,footprint);
  const points=[...positions.values()];
  if(!points.length)return positions;
  const margin=12,top=46;
  const left=footprint.width/2+margin,right=Math.max(left,size.width-left);
  const bottom=Math.max(top,size.height-footprint.height-margin);
  const x0=Math.min(...points.map(p=>p.x)),x1=Math.max(...points.map(p=>p.x));
  const y0=Math.min(...points.map(p=>p.y)),y1=Math.max(...points.map(p=>p.y));
  const place=(v:number,min:number,max:number,from:number,to:number)=>max===min?(from+to)/2:from+(v-min)/(max-min)*(to-from);
  const fitted=new Map([...positions].map(([id,p])=>[id,{x:place(p.x,x0,x1,left,right),y:place(p.y,y0,y1,top,bottom)}]));
  const coords=[...fitted.values()];
  if(coords.every((p,i)=>coords.slice(i+1).every(q=>Math.abs(p.x-q.x)>=footprint.width+8||Math.abs(p.y-q.y)>=footprint.height+6)))return fitted;
  // Use a compact arrangement for broad fan-outs on small canvases. Follow
  // the topology's traversal order and keep rendering every recorded edge.
  const columns=Math.min(zones.length,Math.max(1,Math.floor((size.width-2*margin+8)/(footprint.width+8))));
  const rows=Math.ceil(zones.length/columns),rowGap=Math.max(footprint.height+6,(bottom-top)/Math.max(1,rows-1));
  return new Map([...positions].sort(([,a],[,b])=>a.y-b.y||a.x-b.x).map(([id],index)=>{
    const row=Math.floor(index/columns),count=Math.min(columns,zones.length-row*columns);
    return [id,{x:place(index%columns,0,count-1,left,right),y:rows===1?(top+bottom)/2:top+rowGap*row}];
  }));
}

export function organizationPositions(actors:string[],coordinator:boolean,size:CanvasSize) {
  const positions=new Map<string,Point>();
  const center=size.width/2;
  if(coordinator||actors.length<=2){
    // A single worker row avoids peers sitting on a coordinator spoke.
    const gap=actors.length>1?Math.max(84,Math.min(160,(size.width-74)/(actors.length-1))):0;
    const row=coordinator?Math.max(155,Math.min(250,size.height*.68)):size.height/2;
    if(coordinator)positions.set('Coordinator',{x:center,y:52});
    actors.forEach((actor,i)=>positions.set(actor,{x:center+(i-(actors.length-1)/2)*gap,y:row}));
  }else{
    // A convex peer ring leaves no unrelated peer on a straight connection.
    const radius=Math.max(100,Math.min(size.width,size.height)*.34);
    actors.forEach((actor,i)=>{
      const angle=-Math.PI/2+2*Math.PI*i/actors.length;
      positions.set(actor,{x:center+Math.cos(angle)*radius,y:size.height/2+Math.sin(angle)*radius});
    });
  }
  return positions;
}
