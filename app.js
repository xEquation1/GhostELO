import {trace} from './ledger.mjs'
import draw from './flow.js'
const $=id=>document.getElementById(id),fmt=n=>n>0&&n<.005?'<0.01':n.toFixed(2),date=t=>new Date(t*1000).toISOString().slice(0,19).replace('T',' ')
let report,view=0,dispose
const tabs=[...document.querySelectorAll('nav button')]
tabs.forEach((b,i)=>b.onclick=()=>show(i))
function el(type,text,parent){const e=document.createElement(type);e.textContent=text;parent.append(e);return e}
function show(i){
 view=i;tabs.forEach((b,j)=>b.classList.toggle('active',i===j))
 const r=report,filter=$('filter'),chart=$('chart')
 dispose?.();document.querySelector('.frame').replaceChildren();chart.replaceChildren();filter.replaceChildren()
 $('heading').textContent=['Points outside your wallet','Where your rating came from','Your points over time','All traced games'][i]
 $('hint').textContent=['Select a ribbon to inspect the games. Shares use points outside your wallet as the denominator.',
 'Surviving contributions through the last traced game. Unverified gains remain unexplored.',
 'Green shows original points held. Purple shows your rating. Both start at the recorded opening.',
 'White and Black show published post-game ratings. Sent counts traced credits only.'][i]
 filter.hidden=i>1
 el('option','All games',filter)
 if(i<2){
  const items=i?new Map(r.sources):new Map(r.held)
  if(!i){items.delete(r.root);items.set('Burned',r.burn);items.set('Unresolved',r.unknown)}
  const list=[...items].filter(a=>a[1]>0).sort((a,b)=>b[1]-a[1])
  for(const [label,amount] of list)el('option',label+' · '+fmt(amount),filter).value=label
  if(list.length>8){list.push(['Other players',list.splice(7).reduce((a,b)=>a+b[1],0)]);el('option','Other players',filter)}
  const colors=['#098364','#479980','#3482a1','#6665b0','#9384c1','#8ba050','#bc8247','#628882']
  const rows=list.map(([label,amount],j)=>({label,amount,color:colors[j]}))
  if(rows.length)dispose=draw({parentElement:document,data:{rows,title:i?'Rating':'Outside',heading:i?'ORIGIN':'DESTINATION'},setTriggerValue:(_,s)=>{filter.value=s;games()}})
  else el('p','No points left the opening wallet.',chart)
 }else if(i===2){
  const pts=[{balance:r.start,post:r.start},...r.own],values=pts.flatMap(x=>[x.balance,x.post])
  const low=Math.min(...values)-1,high=Math.max(...values)+1
  const line=(k,c)=>'<polyline stroke="'+c+'" stroke-width="3" fill="none" points="'+pts.map((x,j)=>[15+j*770/Math.max(1,pts.length-1),185-170*(x[k]-low)/(high-low)].join(',')).join(' ')+'"/>'
  chart.innerHTML='<svg class="chart" viewBox="0 0 800 200">'+line('post','#6665b0')+line('balance','#098364')+'</svg>'
  el('p','Opening '+r.start+' → held '+fmt(r.held.get(r.root))+' · rating '+r.post,chart)
 }
 games()
}
function games(){
 const r=report,f=$('filter'),s=f.value
 const matches=x=>[x.g.white.username.toLowerCase(),x.g.black.username.toLowerCase()]
 let list=view===1||view===2?r.own:r.log
 if(f.selectedIndex>0)list=list.filter(x=>{
  if(s==='Burned')return x.moves.some(m=>m.burn)
  if(s==='Unresolved')return x.moves.some(m=>m.unknown)
  if(s==='Minted')return x.minted
  if(s==='Unexplored')return x.pending
  if(s==='Opening')return true
  if(s==='Other players')return matches(x).some(n=>n!==r.root&&[...f.options].slice(8).some(o=>o.value===n))||x.moves.some(m=>m.unknown||m.burn)
  return matches(x).includes(s)
 })
 for(const id of ['rows','columns'])$(id).replaceChildren()
 const tr=el('tr','',$('columns'))
 for(const h of ['Game · UTC','White','Black','Sent','Burned','Unresolved','Held at home'])el('th',h,tr)
 for(const x of [...list].reverse()){
  const row=el('tr','',$('rows')),a=el('a',date(x.g.end_time),el('td','',row))
  a.href=x.g.url;a.target='_blank';a.rel='noopener noreferrer'
  for(const p of [x.g.white,x.g.black])el('td',p.username+' · '+p.rating,row)
  for(const k of ['sent','burn','unknown'])el('td',fmt(x.moves.reduce((n,m)=>n+m[k],0)),row)
  el('td',fmt(x.balance),row)
 }
}
$('filter').onchange=games
async function load(saved){
 $('demo').disabled=$('run').disabled=true
 $('report').hidden=true;$('msg').textContent='Loading games…'
 try{
  const data=saved?await (await fetch('./rapid.json')).json():null
  const r=await trace(saved?'xEquation':$('user').value,saved?'rapid':$('pool').value,saved?10:+$('count').value,saved?1:+$('epsilon').value,saved?40:+$('budget').value,n=>$('msg').textContent='Reading public archives · request '+n,data)
  report=r
  $('tag').textContent=(saved?'Saved replay':'Chess.com')+' / '+r.pool+' / '+r.own.length+' personal games'
  $('name').textContent=r.root+'’s point trail'
  $('summary').textContent='Opening '+r.start+' → '+r.post+' · '+date(r.anchor.end_time)+' to '+date(r.stop?r.last.end_time:r.until)+' UTC · '+r.log.length+' traced games'
  $('cards').replaceChildren()
  const home=r.held.get(r.root)
  for(const [label,value] of [['Still with you',home],['Other holders',Math.max(0,r.start-home-r.burn-r.unknown)],['Burned',r.burn],['Unresolved',r.unknown]])el('b',fmt(value),el('article',label,$('cards')))
  $('msg').textContent=(r.stop?'Partial trace · '+r.stop+'. ':saved?'Saved xEquation example. ':'Trace complete. ')+(r.missing?'Ancestry incomplete · '+r.missing:!saved?r.used+' API requests.':'')
  $('report').hidden=false;show(0)
 }catch(e){$('msg').textContent='Unable to trace · '+e.message+'. Check the username or try the saved replay.'}
 finally{$('demo').disabled=$('run').disabled=false}
}
$('form').onsubmit=e=>{e.preventDefault();load(false)}
$('demo').onclick=()=>load(true)
load(true)
