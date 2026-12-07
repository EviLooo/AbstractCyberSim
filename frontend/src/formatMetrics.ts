export function seconds(value:number|null|undefined) {
  return value == null ? '--' : `${value.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})} s`;
}
export function dollars(value:number|null|undefined) {
  return value == null ? '--' : `$${value.toFixed(6)}`;
}

export function pricedDollars(value:number|null|undefined, known:number|null|undefined) {
  return value != null ? dollars(value) : known != null ? `≥${dollars(known)}` : '--';
}
export function actorDollars(summary:{cost_usd?:number|null;cost_usd_known?:number;per_actor_usage?:Record<string,{cost_usd?:number|null;cost_usd_known?:number}>}|undefined, actor:string) {
  const usage=summary?.per_actor_usage?.[actor];
  return usage ? pricedDollars(usage.cost_usd,usage.cost_usd_known) : dollars(summary?.cost_usd !== undefined ? 0 : null);
}
