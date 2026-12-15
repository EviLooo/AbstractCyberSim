import type {Frame} from '../types';
import {resolveHostReference} from './nodeLabels';

// Render only a reference already present in the record and identity fields allowed by its lens.
export default function RecordedHostFields({frame,view,reference,label='Host',map}:{
  frame:Frame;view:string;reference:string|null|undefined;label?:string;map?:Parameters<typeof resolveHostReference>[3];
}) {
  if(!reference)return null;
  const identity=resolveHostReference(frame,view,reference,map);
  return <>
    <small>{label} reference: <code>{reference}</code></small>
    {identity?.id&&identity.id!==reference&&<small>Saved host ID: <code>{identity.id}</code></small>}
    {!!identity?.addresses.length&&!(identity.addresses.length===1&&identity.addresses[0]===reference)&&<small>Recorded addresses: <code>{identity.addresses.join(', ')}</code></small>}
  </>;
}
