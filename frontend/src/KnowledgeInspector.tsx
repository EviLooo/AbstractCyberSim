import type { ActorView, Host } from './types';

export default function KnowledgeInspector({ actor, host }: {actor: ActorView;host: Host}) {
  const addresses = host.interfaces.map(i => String(i['IP Address'])).filter(ip => actor.native.known.ip_address.includes(ip));
  const matching = (records: ActorView['hosts']) => Object.fromEntries(Object.entries(records).filter(([id,record]) => id === host.id || (record.fields['System info'] as {Hostname?:string}|undefined)?.Hostname === host.id || addresses.includes(id)));
  return <><p>Only this agent’s observations and received reports are shown. A received report is not automatically confirmed.</p><details><summary>What this agent observed</summary><pre>{JSON.stringify(matching(actor.hosts),null,2)}</pre></details><details><summary>Reports received from other agents</summary><pre>{JSON.stringify(matching(actor.reported_hosts || {}),null,2)}</pre></details></>;
}
