// Loopback only. No desktop data, no production addresses, no persistent stores.
import test from 'node:test';
import { strict as assert } from 'node:assert';
import { once } from 'node:events';
import { createRelay } from './relay.mjs';

const start = 1800000000;
const day = 86400;
const opaque = 'W' + 'a'.repeat(98);

function identity(device, matched = false) {
  return {
    Authorization: 'Bearer ' + String(device).repeat(64),
    'X-Biduan-Side': device === 1 ? '0' : '1',
    'X-Biduan-Invite': 'f'.repeat(64),
    'X-Biduan-Expiry': String(start + 900),
    'X-Biduan-Matched': matched ? '1' : '0',
  };
}

async function setup(t, config = {}) {
  let clock = start;
  const app = createRelay({now: () => clock, ...config});
  t.after(() => app.close());
  app.server.listen(0, '127.0.0.1');
  await once(app.server, 'listening');
  const base = 'http://127.0.0.1:' + app.server.address().port + '/pair/bd1';
  const channel = (digit='1') => base + digit.repeat(42);
  const poll = (headers, since='all', digit) => fetch(
    channel(digit) + '/json?poll=1&since=' + since, {headers});
  const send = (headers, body=opaque, digit) => fetch(
    channel(digit), {method:'POST', headers, body});
  async function connect() {
    for (const matched of [false,true]) {
      for (const side of [1,2]) {
        const res = await poll(identity(side,matched));
        assert.equal(res.status,200);
        await res.text();
      }
    }
  }
  return {poll,send,connect,channel,advance(seconds) {clock += seconds;app.sweep();}};
}

test('invalid input cannot use a slot; neither side can be replaced', async t => {
  const {poll,send,advance} = await setup(t);
  const a=identity(1), b=identity(2);
  assert.equal((await poll({})).status,401);
  assert.equal((await poll(b)).status,404);
  assert.equal((await send(a,'plain text')).status,400);
  assert.equal((await send(a,'W'.repeat(4001))).status,413);
  assert.equal((await poll(a)).status,200);
  assert.equal((await poll({...b,'X-Biduan-Invite':'e'.repeat(64)})).status,403);
  assert.equal((await poll(identity(3),'bad')).status,400);
  assert.equal((await poll(b)).status,200);
  assert.equal((await poll(identity(3))).status,409);
  assert.equal((await poll({...b,'X-Biduan-Side':'0'})).status,409);
  assert.equal((await poll({...a,'X-Biduan-Leave':'1'})).status,400);
  advance(901);
  assert.equal((await poll(a)).status,410);
  assert.equal((await poll(b)).status,404);
});

test('both confirmations extend the room, leave blocks publishing, 7-day replay expires',async t=>{
  const {poll,send,advance,connect}=await setup(t);
  const a=identity(1,true), b=identity(2,true);
  await connect();
  advance(day);
  const id=(await (await send(a)).json()).id;
  assert.equal((await poll(b,id)).status,200);
  assert.equal((await (await poll(b,id)).text()),'');
  assert.equal(JSON.parse(await (await poll(b)).text()).message,opaque);
  assert.equal((await poll(identity(3,true))).status,409);
  advance(7*day+1);
  assert.equal((await (await poll(b)).text()),'');
  assert.equal((await send({...a,'X-Biduan-Leave':'1'})).status,200);
  assert.equal((await send(b)).status,410);
  assert.equal(JSON.parse(await (await poll(b)).text()).message,opaque);
  advance(7*day+1);
  assert.equal((await poll(b)).status,404);
  assert.equal((await poll(a)).status,410);
});

test('room, packet and connection limits fail without leaking other channels',async t=>{
  const {poll,send,channel,connect}=await setup(t,{maxRooms:1,maxPackets:1,maxStreams:1});
  await connect();
  assert.equal((await poll(identity(1),'all','2')).status,429);
  assert.equal((await send(identity(1,true))).status,200);
  assert.equal((await send(identity(2,true))).status,429);
  const controller = new AbortController();
  const url=channel()+'/json';
  const stream=await fetch(url,{headers:identity(1,true),signal:controller.signal});
  try {
    assert.equal(stream.status,200);
    assert.equal((await fetch(url,{headers:identity(2,true)})).status,429);
  } finally {controller.abort();}
});

test('a full 512-packet replay is readable without truncation and excludes oldest packets',async t=>{
  const {poll,send,connect}=await setup(t,{limit:2048});
  await connect();
  const ids=[];
  const big='W'+'b'.repeat(3999);
  for(let i=0;i<514;i++) {
    const res=await send(identity(1,true),big);
    assert.equal(res.status,200);
    ids.push((await res.json()).id);
  }
  const lines=(await (await poll(identity(2,true))).text()).trim().split('\n').map(s=>JSON.parse(s));
  assert.equal(lines.length,512);
  assert.deepEqual(lines.map(r=>r.id),ids.slice(2));
  assert.ok(lines.every(row=>row.message===big));
  const recent=await (await poll(identity(2,true),ids[512])).text();
  assert.equal(JSON.parse(recent).id,ids[513]);
});

test('rate limit replenishes by time without penalizing a different allowed request forever',async t=>{
  const {poll,advance}=await setup(t,{limit:6});
  assert.equal((await poll(identity(1))).status,200);
  assert.equal((await poll(identity(2))).status,200);
  assert.equal((await poll(identity(2))).status,429);
  advance(11);
  assert.equal((await poll(identity(2))).status,200);
});
