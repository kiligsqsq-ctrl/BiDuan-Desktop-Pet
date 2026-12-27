// Private two-slot transport for the desktop client. No message decryption or account directory.
import { createServer } from 'node:http';
import { createHash, randomBytes } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { pathToFileURL } from 'node:url';

const DAY = 86400;
const KEEP_PACKETS = 512;
// Permit one entire bounded replay plus framing before dropping a stalled stream.
const MAX_PENDING = KEEP_PACKETS * 4352;
const HEX = /^[0-9a-f]{64}$/;
const fingerprint = text => createHash('sha256').update(text).digest('hex');
const nowSeconds = () => Math.floor(Date.now() / 1000);

export function createRelay({
  database = ':memory:', now = nowSeconds, trustProxy = false, maxRooms = 10000,
  maxStreams = 10000, maxPackets = 500000, limit = 240,
} = {}) {
  const db = new DatabaseSync(database);
  db.exec(`
    PRAGMA foreign_keys = ON;
    PRAGMA journal_mode = WAL;
    PRAGMA synchronous = NORMAL;
    PRAGMA busy_timeout = 3000;
    CREATE TABLE IF NOT EXISTS rooms(
      topic TEXT PRIMARY KEY, ticket TEXT NOT NULL, owner TEXT NOT NULL, guest TEXT,
      until_at INTEGER NOT NULL, invite_end INTEGER NOT NULL, verified INTEGER DEFAULT 0,
      closed INTEGER DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS expiration ON rooms(until_at);
    CREATE TABLE IF NOT EXISTS packets(
      seq INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL REFERENCES rooms(topic) ON DELETE CASCADE,
      ident TEXT UNIQUE NOT NULL, posted INTEGER NOT NULL, payload TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS packet_room ON packets(topic,seq);
    CREATE INDEX IF NOT EXISTS packet_time ON packets(posted);
  `);
  const room = db.prepare('SELECT * FROM rooms WHERE topic=?');
  const reserve = db.prepare('INSERT INTO rooms(topic,ticket,owner,until_at,invite_end) VALUES(?,?,?,?,?)');
  const claim = db.prepare('UPDATE rooms SET guest=? WHERE topic=? AND guest IS NULL');
  const verify = db.prepare('UPDATE rooms SET verified=verified | ? WHERE topic=?');
  const extend = db.prepare('UPDATE rooms SET until_at=? WHERE topic=? AND closed=0 AND verified=3');
  const retire = db.prepare('UPDATE rooms SET until_at=?,closed=1 WHERE topic=?');
  const write = db.prepare('INSERT INTO packets(topic,ident,posted,payload) VALUES(?,?,?,?)');
  const seek = db.prepare('SELECT seq FROM packets WHERE topic=? AND ident=?');
  const history = db.prepare('SELECT * FROM packets WHERE topic=? AND seq>? AND posted>? ORDER BY seq');
  const cleanPackets = db.prepare('DELETE FROM packets WHERE posted<=?');
  const cleanRooms = db.prepare('DELETE FROM rooms WHERE until_at<=?');
  const roomLimit = db.prepare('SELECT count(*) AS n FROM rooms');
  const packetLimit = db.prepare('SELECT count(*) AS n FROM packets');
  const trim = db.prepare(`DELETE FROM packets WHERE topic=? AND seq <=
    (SELECT seq FROM packets WHERE topic=? ORDER BY seq DESC LIMIT 1 OFFSET ${KEEP_PACKETS})`);
  const streams = new Map();
  const buckets = new Map();
  let active=0;

  function allow(ip, weight=1) {
    const time=now();
    if (!buckets.has(ip) && buckets.size>=50000) return false;
    const b=buckets.get(ip) ?? {left:limit,time};
    b.left=Math.min(limit,b.left+Math.max(0,time-b.time)*limit/60);
    b.time=time;
    buckets.set(ip,b);
    if(b.left<weight) return false;
    b.left-=weight;
    return true;
  }

  function authorize(req,topic,ip,leaving) {
    const headers=req.headers;
    const device = /^Bearer ([0-9a-f]{64})$/.exec(headers.authorization ?? '')?.[1];
    const ticket=headers['x-biduan-invite'];
    const side=headers['x-biduan-side'];
    const expiry=Number(headers['x-biduan-expiry']);
    const matched=headers['x-biduan-matched']==='1';
    if (!device || !HEX.test(ticket) || !['0','1'].includes(side) || !Number.isSafeInteger(expiry)) return 401;
    const user=fingerprint(device), gate=fingerprint(ticket), t=now();
    let r=room.get(topic);
    if(!r) {
      if(side!=='0'||leaving) return 404;
      if(expiry<=t || expiry>t+1020 || matched) return 410;
      if(!allow(ip,4)||roomLimit.get().n>=maxRooms) return 429;
      reserve.run(topic,gate,user,expiry,expiry);
      r=room.get(topic);
    }
    if(r.ticket!==gate || r.invite_end!==expiry) return 403;
    if(r.until_at<=t || (r.closed && req.method!=='GET')) return 410;
    if(side==='1' && !r.guest) {
      if(user===r.owner || t>=r.invite_end || leaving || r.closed) return 403;
      claim.run(user,topic);
      r=room.get(topic);
    }
    if(user!==(side==='0'?r.owner:r.guest)) return 409;
    if(!r.closed && matched && r.guest) {
      verify.run(1<<Number(side),topic);
      extend.run(t+90*DAY,topic);
    }
    if(leaving && (!r.guest || !matched)) return 403;
    return 200;
  }

  const packetLine = row => JSON.stringify({event:'message',topic:row.topic,
    id:row.ident, time:row.posted, message:row.payload})+'\n';
  const signal = (topic,event) => JSON.stringify({event,topic})+'\n';
  const send = (res,code,obj) => {
    res.writeHead(code,{'Content-Type':'application/json; charset=utf-8'});
    res.end(JSON.stringify(obj));
  };
  const error = (res,code) => send(res,code,{error:code});
  function push(res,line) {
    if(res.destroyed || res.writableEnded) return;
    if(res.writableLength>MAX_PENDING) return res.destroy();
    res.write(line);
  }

  function subscribe(res,topic,since,poll) {
    if(!poll && (active>=maxStreams || (streams.get(topic)?.size??0)>=4)) return error(res,429);
    const cursor=since==='all'?0:seek.get(topic,since)?.seq??0;
    res.writeHead(200,{'Content-Type':'application/x-ndjson; charset=utf-8','X-Accel-Buffering':'no'});
    if(!poll) push(res,signal(topic,'open'));
    for (const row of history.iterate(topic,cursor,now()-7*DAY)) {
      if(res.destroyed) return;
      push(res,packetLine(row));
    }
    if(poll||res.destroyed) return res.end();
    if(!streams.has(topic)) streams.set(topic,new Set());
    const set=streams.get(topic);
    set.add(res);
    active++;
    res.on('close',()=>{
      if(set.delete(res)) active--;
      if(!set.size && streams.get(topic)===set) streams.delete(topic);
    });
  }
  function publish(res,topic,payload,leaving) {
    if(packetLimit.get().n>=maxPackets) return error(res,429);
    const id=randomBytes(12).toString('hex'), t=now();
    db.exec('BEGIN IMMEDIATE');
    try {
      write.run(topic,id,t,payload);
      trim.run(topic,topic);
      if(leaving) retire.run(t+7*DAY,topic);
      db.exec('COMMIT');
    } catch (e) {
      db.exec('ROLLBACK');
      throw e;
    }
    const line=packetLine({topic,ident:id,posted:t,payload});
    for(const peer of streams.get(topic)??[]) push(peer,line);
    send(res,200,{event:'message',topic,id});
  }

  async function handle(req,res) {
    res.setHeader('Cache-Control','no-store');
    res.setHeader('X-Content-Type-Options','nosniff');
    const ip=trustProxy && req.headers['x-real-ip'] ? req.headers['x-real-ip'] : req.socket.remoteAddress;
    if(!allow(ip)) return error(res,429);
    if(req.url==='/health' && req.method==='GET') return send(res,200,{status:'ok'});
    const url=new URL(req.url,'http://localhost');
    const match=/^\/pair\/(bd1[0-9a-f]{42})(\/json)?$/.exec(url.pathname);
    if(!match) return error(res,404);
    const topic=match[1];
    if((match[2]?'GET':'POST')!==req.method) return error(res,405);
    const leaving=req.headers['x-biduan-leave']==='1';
    if(leaving && req.method!=='POST') return error(res,400);
    const since=url.searchParams.get('since')??'all';
    if(!/^(?:all|[0-9a-f]{24})$/.test(since)) return error(res,400);
    let payload='';
    if(req.method==='POST') {
      if(Number(req.headers['content-length'])>4000) return error(res,413);
      for await(const buf of req) {
        if(payload.length+buf.length>4000) return error(res,413);
        payload+=buf.toString('latin1');
      }
      if(!/^[HW][a-zA-Z0-9_=-]{50,3999}$/.test(payload) || (leaving && !payload.startsWith('W'))) return error(res,400);
    }
    const code=authorize(req,topic,ip,leaving);
    if(code!==200) return error(res,code);
    if(req.method==='POST') return publish(res,topic,payload,leaving);
    subscribe(res,topic,since,url.searchParams.get('poll')==='1');
  }

  function sweep() {
    const t=now();
    cleanPackets.run(t-7*DAY);
    cleanRooms.run(t);
    for(const [ip,b] of buckets) if(t-b.time>120) buckets.delete(ip);
    for(const [topic,clients] of streams) {
      const current=room.get(topic);
      if(current?.verified===3 && !current.closed && current.until_at<t+89*DAY) extend.run(t+90*DAY,topic);
      for(const res of clients) {
        if(!current) res.end();
        else push(res,signal(topic,'keepalive'));
      }
    }
  }

  const server=createServer({requestTimeout:15000,headersTimeout:10000,maxHeaderSize:8192},(req,res)=>{
    handle(req,res).catch(()=>{
      if(res.headersSent) res.destroy();
      else if(!res.destroyed) error(res,500);
    });
  });
  server.maxConnections=maxStreams+500;
  sweep();
  const timer=setInterval(sweep,25000);
  timer.unref();
  return {server,sweep,close:async()=>{
    clearInterval(timer);
    const closed=new Promise(resolve=>server.close(resolve));
    server.closeAllConnections();
    await closed;
    db.close();
  }};
}

if(process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  const app=createRelay({database:process.env.BIDUAN_DB||'biduan-relay.sqlite',
      trustProxy:process.env.BIDUAN_BEHIND_PROXY==='1'});
  app.server.listen(Number(process.env.PORT??8787),'127.0.0.1',()=>{
    console.log('READY '+app.server.address().port);
  });
  let stopping=false;
  async function finish(){
    if(!stopping){stopping=true;await app.close();}
  }
  process.once('SIGINT',finish);
  process.once('SIGTERM',finish);
  if(process.argv.includes('--test-stdin')) {
    process.stdin.resume();
    process.stdin.on('end',finish);
  }
}
