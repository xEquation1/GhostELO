import {trace} from '../docs/ledger.mjs'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const sample=JSON.parse(fs.readFileSync(new URL('../docs/rapid.json',import.meta.url)))
const replay=await trace('xEquation','rapid',10,1,40,()=>{},sample)
assert.equal(replay.log.length,67)
assert.equal(replay.post,833)
assert.equal(replay.held.size,7)
assert.equal(replay.sources.size,5)
assert.ok(Math.abs(replay.unknown-1.69803488808656)<1e-9)
const request=async url=>{
 const u=url.split('/')[5]
 if(url.endsWith('archives'))return Response.json({archives:['2026/12']})
 const player=x=>({username:x.player.name,rating:x.post})
 return Response.json({games:sample.pages[u].map(id=>{
 const g=sample.games[id]
 return {url:g.url,rules:'chess',rated:true,end_time:g.end,time_class:g.pool,white:player(g.white),black:player(g.black)}
 })})
}
for(const limit of [3,40]){
 const r=await trace('xequation','rapid',10,1,limit,()=>{},null,request)
 assert.ok(r.used<=limit)
 if(limit===3)assert.ok(r.stop)
 else assert.deepEqual(r.held,replay.held)
}
console.log('Browser ledger OK')
