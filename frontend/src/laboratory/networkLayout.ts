// Presentation geometry only. Inputs must already be projected for the current lens.
export type LayoutHost = {id:string;subnet:string;router?:boolean};
export type LayoutZone = {id:string;label:string};
export type CanvasSize = {width:number;height:number};
export function networkLayout(hosts:LayoutHost[], zones:LayoutZone[], size:CanvasSize, links:{source:string;target:string}[]=[]) {
  const columns=zones.length<=2?Math.max(1,zones.length):zones.length<=4?2:zones.length<=9?3:4;
  const rows=Math.max(1,Math.ceil(zones.length/columns));
  const width=Math.max(240,size.width-80),height=Math.max(180,size.height-90);
  const gapX=24,gapY=30,cellWidth=(width-gapX*(columns-1))/columns,cellHeight=(height-gapY*(rows-1))/rows;
  const counts=zones.map(z=>hosts.filter(h=>h.subnet===z.id).length);
  const summary=hosts.length>40||zones.length>9||zones.some((_,i)=>{
    const cols=counts[i]>4?3:Math.min(2,Math.max(1,counts[i]));
    return cellWidth/cols<70 || (cellHeight-28)/Math.max(1,Math.ceil(counts[i]/cols))<52;
  });
  const cells=zones.map((zone,i)=>({id:zone.id,label:zone.label,x:(i%columns)*(cellWidth+gapX)+(zones.length%columns===1&&i===zones.length-1?(columns-1)*(cellWidth+gapX)/2:0),y:Math.floor(i/columns)*(cellHeight+gapY),width:cellWidth,height:cellHeight}));
  const positions=new Map<string,{x:number;y:number}>();
  for(const cell of cells){
    const members=hosts.filter(h=>h.subnet===cell.id);
    const routers=members.filter(h=>h.router);
    if(zones.length===1&&routers.length===1&&members.length>=3&&members.length<=9&&cell.width>=250&&cell.height>=155){
      const router=routers[0];
      const linked=new Set(links.flatMap(e=>e.source===router.id?[e.target]:e.target===router.id?[e.source]:[]));
      if(members.some(host=>linked.has(host.id))){
        const x=cell.x+cell.width/2,y=cell.y+cell.height/2;
        const others=members.filter(host=>host!==router).sort((a,b)=>Number(linked.has(b.id))-Number(linked.has(a.id)));
        positions.set(router.id,{x,y});
        others.forEach((host,i)=>{
          const angle=-Math.PI/2+2*Math.PI*i/others.length;
          positions.set(host.id,{x:x+Math.cos(angle)*Math.min(220,cell.width*.35),y:y+Math.sin(angle)*Math.min(140,cell.height*.34)});
        });
        continue;
      }
    }
    const cols=members.length>4?3:Math.min(2,Math.max(1,members.length)),rows=Math.max(1,Math.ceil(members.length/cols));
    members.forEach((host,i)=>{
      const row=Math.floor(i/cols),n=Math.min(cols,members.length-row*cols),col=i%cols;
      const step=Math.min(170,(cell.width-28)/Math.max(1,cols));
      positions.set(host.id,{x:cell.x+cell.width/2+(col-(n-1)/2)*step,y:cell.y+20+(row+.5)*(cell.height-28)/rows});
    });
  }
  return {columns,rows,cells,positions,summary};
}
