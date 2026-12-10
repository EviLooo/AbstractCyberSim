import type {Frame,Message} from '../types';

// A focus only narrows the current knowledge lens. Never use it as a lens.
export function includesActor(actor:string,view:string,focus?:string|null) {
  return (view==='truth'||view===actor)&&(!focus||focus===actor);
}

export function indexedMessages(frame:Frame|null,view:string,focus?:string|null):{message:Message;index:number}[]|null {
  const source=view==='truth'?frame?.messages:frame?.private_views[view]?.inbox;
  if(!Array.isArray(source))return null;
  return source.map((message,index)=>({message,index})).filter(({message})=>
    (view==='truth'||message.recipient===view)&&
    (!focus||((view==='truth'||focus===view)&&(message.sender===focus||message.recipient===focus))));
}
