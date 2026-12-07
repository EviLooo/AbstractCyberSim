import test from 'node:test';
import assert from 'node:assert/strict';
import {watchRefresh} from '../src/liveRefresh.ts';
import {pricedDollars} from '../src/formatMetrics.ts';
const flush=()=>new Promise(resolve=>setImmediate(resolve));
test('finished views notice an externally resumed run without manual reload',async()=>{
  const target=new EventTarget(),surface=new EventTarget();let status='finished';const seen=[];
  const stop=watchRefresh(async()=>status,value=>seen.push(value),error=>{throw error;},{target,surface,interval:10});
  try {await flush();assert.equal(seen.at(-1),'finished');status='running';await new Promise(r=>setTimeout(r,25));assert.equal(seen.at(-1),'running');status='paused';target.dispatchEvent(new Event('focus'));await flush();assert.equal(seen.at(-1),'paused');}
  finally{stop();}
});
test('responses from an old selection cannot replace the new selection',async()=>{
  const target=new EventTarget(),surface=new EventTarget();let finish;const seen=[];
  const stop=watchRefresh(()=>new Promise(resolve=>{finish=resolve;}),value=>seen.push(value),()=>{},{target,surface});
  stop();finish('old test');await flush();assert.deepEqual(seen,[]);
});
test('unknown charges show known subtotal, never a fabricated complete total',()=>{
  assert.equal(pricedDollars(null,.123),'≥$0.123000');assert.equal(pricedDollars(.123,.123),'$0.123000');assert.equal(pricedDollars(undefined,undefined),'--');
});
