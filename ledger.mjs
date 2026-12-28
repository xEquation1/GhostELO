const base='https://api.chess.com/pub/player/'
const key=p=>p.username.toLowerCase()
const cmp=(a,b)=>a.end_time-b.end_time||a.url.localeCompare(b.url)
const side=(g,u)=>[g.white,g.black].find(p=>key(p)===u)
const other=(g,u)=>key(g.white)===u?key(g.black):key(g.white)
const month=t=>new Date(t*1000).toISOString().slice(0,7).replace('-','/')
export async function trace(user,pool,count,epsilon,limit,progress,saved=null,request=fetch){
 const root=user.toLowerCase(),cache=new Map(),indexes=new Map(),until=saved?.cutoff??Math.floor(Date.now()/1000)
 let used=0,stop='',missing=0
 async function get(path){
  if(used>=limit)throw Error('Request budget reached')
  progress(++used)
  const response=await request(base+path,{credentials:'omit',signal:AbortSignal.timeout(25000)})
  if(response.status===429)throw Error('Chess.com rate limit reached. Wait before retrying.')
  if(!response.ok)throw Error('Chess.com returned HTTP '+response.status+' for '+path.split('/')[0])
  return response.json()
 }
 async function months(u){
  if(!indexes.has(u)){
   const list=saved?['2026/12']:(await get(u+'/games/archives')).archives.map(s=>s.slice(-7)).sort()
   if(list.some(m=>!/^\d{4}\/\d\d$/.test(m)))throw Error('Invalid monthly index')
   indexes.set(u,list)
  }
  return indexes.get(u)
 }
 async function page(u,m){
  const path=u+'/games/'+m
  if(cache.has(path))return cache.get(path)
  let games
  if(saved){
   if(!saved.pages[u])throw Error('End of replay coverage')
   const player=s=>({username:s.player.name,rating:s.post,uuid:s.player.uid})
   games=saved.pages[u].map(id=>{const g=saved.games[id];return {url:g.url,end_time:g.end,white:player(g.white),black:player(g.black)}})
  }else games=(await get(path)).games.filter(g=>g.rated===true&&g.rules==='chess'&&g.time_class===pool&&g.end_time<=until)
  for(const g of games){
   if(!/^https:\/\/www\.chess\.com\/game\/(live|daily)\/[\w-]+$/.test(g.url)||month(g.end_time)!==m||
    ![g.white,g.black].every(p=>/^[\w-]+$/.test(p.username)&&Number.isInteger(p.rating)&&p.rating>0)||!side(g,u))throw Error('Inconsistent player or game record')
  }
  games=Array.from(new Map(games.map(g=>[g.url,g])).values()).sort(cmp)
  cache.set(path,games);return games
 }
 async function prior(u,g){
  let m=month(g.end_time),list=await page(u,m),i=list.findIndex(x=>x.url===g.url)
  if(i<0||side(list[i],u).rating!==side(g,u).rating)throw Error('Shared game missing or inconsistent')
  if(i)return side(list[i-1],u).rating
  if(saved)throw Error('Outside saved history')
  for(const prev of [...await months(u)].reverse())if(prev<m){
   const a=await page(u,prev);if(a.length)return side(a.at(-1),u).rating
  }
  return null
 }
 let home=[]
 for(const m of [...await months(root)].reverse()){
  home=(await page(root,m)).concat(home)
  if(home.length>count)break
 }
 if(home.length<2)throw Error('Need two rated standard games in this class')
 const anchor=home.slice(-count-1)[0],start=side(anchor,root).rating,held=new Map([[root,start]]),ratings=new Map([[root,start]])
 let queue=[],seen=new Set(),log=[],burn=0,unknown=0,last=anchor
 async function activate(u,g){
  const first=month(g.end_time)
  const list=first===month(until)?[first]:[...new Set([first,...await months(u)])]
  for(const m of list)if(m>=first)for(const x of await page(u,m))if(cmp(x,g)>0&&!seen.has(x.url)){seen.add(x.url);queue.push(x)}
  queue.sort((a,b)=>cmp(b,a))
 }
 try{
  await activate(root,anchor)
  while(queue.length){
   const g=queue.pop(),active=[key(g.white),key(g.black)].filter(u=>held.has(u))
   let moves=[],next
   for(const u of active){
    const pre=ratings.get(u),d=pre-side(g,u).rating
    if(d<=0)continue
    const v=other(g,u),priorV=ratings.get(v)??await prior(v,g),debit=d*held.get(u)/pre
    const credit=priorV===null?0:Math.min(d,Math.max(0,side(g,v).rating-priorV))*held.get(u)/pre
    const drop=!held.has(v)&&credit<epsilon
    moves.push({u,v,debit,sent:drop?0:credit,burn:priorV===null?0:debit-credit,unknown:priorV===null?debit:drop?credit:0})
   }
   const pre=active.includes(root)?ratings.get(root):null
   for(const u of active)ratings.set(u,side(g,u).rating)
   for(const a of moves){
    held.set(a.u,held.get(a.u)-a.debit);burn+=a.burn;unknown+=a.unknown
    if(a.sent){if(!held.has(a.v))next=a.v
     held.set(a.v,(held.get(a.v)||0)+a.sent);ratings.set(a.v,side(g,a.v).rating)}
   }
   last=g;log.push({g,moves,pre,post:ratings.get(root),balance:held.get(root)})
   if(next)await activate(next,g)
  }
 }catch(e){stop=e.message}
 const own=log.filter(x=>x.pre!==null),sources=new Map()
 const add=(k,v)=>{if(v>0)sources.set(k,(sources.get(k)||0)+v)}
 let remaining=ratings.get(root)
 for(const x of [...own].reverse()){
  const gain=x.post-x.pre
  if(gain<=0)continue
  const amount=remaining*gain/x.post,v=other(x.g,root)
  remaining-=amount
  let before=null
  if(!stop)try{before=await prior(v,x.g)}catch(e){missing=e.message}
  if(before===null){add('Unexplored',amount);x.pending=true;continue}
  const fraction=Math.min(gain,Math.max(0,before-side(x.g,v).rating))/gain
  add(v,amount*fraction);add('Minted',amount*(1-fraction));x.minted=fraction<1
 }
 add('Opening',remaining)
 if(Math.abs([...held.values()].reduce((a,b)=>a+b,0)+burn+unknown-start)>1e-6)throw Error('Ledger did not balance')
 return {root,pool,start,anchor,held,burn,unknown,log,own,last,stop,sources,missing,used,until,post:ratings.get(root),saved:!!saved}
}
