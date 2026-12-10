import {Check} from 'lucide-react';
import KnowledgeInspector from '../KnowledgeInspector';
import {agentName} from '../language';
import type {ActorView,Host} from '../types';
import {nodeLabel} from './nodeLabels';

export default function HostInspector({host,identity,actorView,focus,truth}:{
  host:Host;identity:ReturnType<typeof nodeLabel>;actorView?:ActorView;focus?:string|null;truth:boolean;
}) {
  const truthSessions=truth?host.sessions?.filter(s=>s.agent.startsWith('Red_')&&(!focus||s.agent===focus)):undefined;
  const sessions=truth?truthSessions:!focus||focus===actorView?.actor?actorView?.native.sessions?.filter(s=>s.active===true&&s.hostname===host.id):undefined;
  const access=!Array.isArray(sessions)?'Not recorded':sessions.some(s=>s.privileged===true)?'Administrator access':sessions.length?'Basic access':'No recorded active session';
  const role=truth?(host.router?'Router':host.target?'Mission target':'Network host'):actorView?.native.known.hostname.includes(host.id)&&host.id.endsWith('_router')?'Router':'Observed host';
  return <>
    <h3 className="r4-inspected-name">{identity.name}</h3>
    <dl className="r4-inspected-fields"><dt>Zone</dt><dd>{identity.zone??'Not recorded'}</dd>
      <dt>Address</dt><dd>{identity.addresses.join(', ')||'Not recorded'}</dd>
      <dt>Role</dt><dd>{role}</dd>
      <dt>Recorded access</dt><dd>{access}</dd>
      {truth&&<><dt>{focus?'Focused agent’s recorded sessions':'Agent sessions'}</dt><dd>{sessions?.length??'Not recorded'}</dd></>}
    </dl>
    {truth?<><details><summary>Services and sessions</summary><h3>Services on this computer</h3><pre>{JSON.stringify(host.services,null,2)}</pre><h3>Owned sessions</h3>{truthSessions?.map(s=><div key={s.agent+s.id} className="session-row"><span>{agentName(s.agent)} · {s.agent}</span><strong>{s.username}</strong>{s.privileged&&<Check size={13}/>}</div>)}</details>
      <details><summary>Saved host ID, system and interfaces</summary><pre>{JSON.stringify({id:identity.id,subnet:host.subnet,system:host.system,interfaces:host.interfaces},null,2)}</pre></details></>:actorView&&<KnowledgeInspector actor={actorView} host={host}/>}
    <details><summary>About host records</summary><p>Selection does not infer a link to an action, actor or evidence record.</p>{!truth&&identity.id&&<p>Saved host ID: <code>{identity.id}</code></p>}</details>
  </>;
}
