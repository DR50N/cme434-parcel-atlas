'use strict';
const $=id=>document.getElementById(id),canvas=$('map'),ctx=canvas.getContext('2d'),form=$('form'),answer=$('answer');
let m,selected,exportData,version=0,zoom=1,focus,view,coverage=false;
const fmt=v=>Math.round(v).toLocaleString('en-US');
const layers=[new Image(),new Image()];
function paint(){
 if(!m||!focus||!layers[+coverage].naturalWidth)return;
 const w=canvas.width=Math.round(canvas.clientWidth*2),h=canvas.height=Math.round(canvas.clientHeight*2);
 const rect={left:44,right:w-44,top:44,bottom:h-104};
 const scale=Math.max(.01,Math.min((w-112)/m.width,(h-172)/m.height))*zoom;
 const ox=w/2-focus[0]*scale,oy=(rect.top+rect.bottom)/2-focus[1]*scale;
 view={scale,ox,oy,rect};ctx.imageSmoothingEnabled=false;
 $('magnification').textContent=Number(zoom.toFixed(1))+'×';
 if(threeD){renderTerrain(w,h,scale);return}
 ctx.save();ctx.beginPath();ctx.rect(rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top);ctx.clip();
 ctx.drawImage(layers[+coverage],ox,oy,m.width*scale,m.height*scale);
 if(split)drawSplit(w,h,ox,oy,scale);
 if(scale>=42){
  ctx.strokeStyle='rgba(15,36,48,.32)';ctx.lineWidth=1;ctx.beginPath();
  for(let x=ox%scale;x<w;x+=scale){ctx.moveTo(x,0);ctx.lineTo(x,h)}
  for(let y=oy%scale;y<h;y+=scale){ctx.moveTo(0,y);ctx.lineTo(w,y)}
  ctx.stroke();
 }
 ctx.font='bold 24px Arial';ctx.textAlign='center';ctx.lineWidth=6;ctx.strokeStyle='white';ctx.fillStyle='#142f42';
 for(const [name,u,v] of m.towns){
  const x=ox+u*scale,y=oy+v*scale;
  ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();
  ctx.strokeText(name,x,y-12);ctx.fillText(name,x,y-12);
 }
 drawOffers(ox,oy,scale);
 if(selected){
  if(scale>=26){
   ctx.strokeStyle='white';ctx.lineWidth=7;ctx.strokeRect(ox+selected.col*scale,oy+selected.row*scale,scale,scale);
   ctx.strokeStyle='#122638';ctx.lineWidth=3;ctx.strokeRect(ox+selected.col*scale,oy+selected.row*scale,scale,scale);
  }
  ctx.strokeStyle='white';ctx.lineWidth=4;
  ctx.beginPath();ctx.arc(ox+(selected.col+.5)*scale,oy+(selected.row+.5)*scale,scale>=26?7:13,0,Math.PI*2);
  ctx.fillStyle='#122638';ctx.fill();ctx.stroke();
 }
 ctx.restore();drawFrame(w,h,rect);
 ctx.textAlign='left';ctx.fillStyle='#142f42';ctx.font='bold 22px Arial';
 const metres=[20000,10000,5000,2000,1000,500,200,100,50,20,10,5,2,1].find(n=>scale*n/m.step<=100)||1;
 ctx.fillStyle='rgba(255,255,255,.9)';ctx.fillRect(0,h-57,w,57);
 ctx.fillStyle='#142f42';ctx.fillRect(22,h-22,scale*metres/m.step,4);
 ctx.fillText(metres>=1000?metres/1000+' km':metres+' m',22,h-30);
 if(coverage){ctx.font='bold 21px Arial';ctx.fillText('Teal: supported   /   Grey: limited',145,h-21)}else{
  const labels=mode==='rates'?['<400','400','800','1.5k','3k','6k+']:['<40','40','70','100','150','250+'];const dx=(w-165)/6;
  ctx.font='bold 21px Arial';ctx.textAlign='center';
  m.palette.forEach((c,i)=>{ctx.fillStyle=c;ctx.fillRect(145+i*dx,h-26,dx+1,14);ctx.fillStyle='#142f42';ctx.fillText(labels[i],145+dx*(i+.5),h-32)});
 }
}
function show(flag){
 mode=flag?"support":"price";$("rates").setAttribute("aria-pressed","false");if(current)layers[0]=current.indexImg;
 $('mapTitle').textContent=flag?'Coverage':'Land price index';
 coverage=flag;$('markers').disabled=threeD||coverage;$('price').setAttribute('aria-pressed',String(!flag));$('support').setAttribute('aria-pressed',String(flag));
 $('legend').textContent=flag?'Teal covers '+m.support_pct+'% of cells. These have at least five training sites in the 10 km block and pass water and terrain checks. Grey indicates limited evidence.':'100 = '+fmt(m.median)+' TL/m². Dark blue marks lower rates and red marks higher rates. Legend values are lower bounds.';
 paint()
}
function clear(){$('coordNote').textContent='Use a hypothetical location only. The server receives the coordinates.';$('screen').textContent='';$('evidence').hidden=true;$('screen').parentElement.dataset.limited='false';$('cellInfo').textContent='';version++;exportData=null;$('save').hidden=true;answer.textContent='';selected=null;paint()}
async function quote(cell,initial){
 if(!m||!current)return;
 if(!form.reportValidity()){clear();$('cellInfo').textContent='Check the highlighted parcel input.';return}
 const data={};
 for(const [k,v] of new FormData(form))if(v!=='')data[k]=k==='zone'?v:Number(v);
 if(cell){delete data.lon;delete data.lat;Object.assign(data,cell)}
 clear();const seq=version;answer.textContent=$('cellInfo').textContent='Calculating…';
 try{
  let r;
  if(initial && JSON.stringify(data)===JSON.stringify(initial.point)){
   r=initial.estimate;
  }else{
   const resp=await fetch('/lab',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({point:data,uploads,zone:current.zone})});
   if(!resp.headers.get('content-type')?.includes('application/json'))throw Error('Estimate service unavailable. Try again.');
   r=await resp.json();if(seq!==version)return;
   if(!resp.ok)throw new Error(r.error);
  }
  selected=r;
  $('cellInfo').textContent='Cell centre · '+r.lat.toFixed(6)+', '+r.lon.toFixed(6)+' · '+data.zone+' · '+data.area+' m² · '+fmt(r.unit)+' TL/m²'+(r.warnings.length?' · Check warnings below.':'');
  if(!cell&&!initial&&zoom>1)focus=[r.col+.5,r.row+.5];
  if(cell){form.elements.lat.value=r.lat.toFixed(6);form.elements.lon.value=r.lon.toFixed(6)}
  const rate=document.createElement('strong');rate.textContent=fmt(r.unit)+' TL/m²';answer.replaceChildren(rate);
  answer.append(fmt(r.total)+' TL total · Konut index '+fmt(r.index));
  if(r.verdict)answer.append('\n'+r.verdict+' · '+r.gap.toFixed(1)+'% against estimate');
  if('park' in data||'transit' in data)answer.append('\nScenario: '+fmt(r.scenario)+' TL/m² ('+((r.scenario/r.unit-1)*100).toFixed(1)+'%)');
  for(const s of r.warnings){const e=document.createElement('em');e.textContent=s;answer.append(e)}
  exportData={model:current?.version||'R06',layers:'public 160 m',inputs:data,estimate:r,notice:'Research guidance only. This is not an appraisal.'};
  inspectCell(r);$('save').hidden=false;paint();return r
 }catch(e){if(seq===version){
  answer.textContent=e instanceof TypeError?'Cannot reach the estimate service. Check your connection and try again.':e.message||'Estimate unavailable. Please try again.';
  $('cellInfo').textContent=answer.textContent;
 }}
}
form.addEventListener('submit',e=>{e.preventDefault();quote()});form.addEventListener('input',()=>{unpick();clear()});
// Pointer coordinates and rendering use the same backing-store pixels.
const pointers=new Map();
let moved=false,origin;
function screenPoint(e){
 const box=canvas.getBoundingClientRect();
 return [(e.clientX-box.left)*canvas.width/box.width,(e.clientY-box.top)*canvas.height/box.height];
}
function limit(v,max){return Math.max(0,Math.min(max,v))}
function navigate(factor,from,to=from){
 if(!view)return;
 if(threeD){zoom=Math.max(1,Math.min(128,zoom*factor));paint();return}
 const next=Math.min(128,Math.max(1,zoom*factor));
 if(next===1){reset();return}
 focus=focus.map((v,i)=>{
  const mid=i?(view.rect.top+view.rect.bottom)/2:canvas.width/2;
  return limit(v+(from[i]-mid-(to[i]-mid)*zoom/next)/view.scale,i?m.height:m.width);
 });
 zoom=next;paint();
}
function gesture(){
 const [a,b=a]=pointers.values();
 return {at:[(a[0]+b[0])/2,(a[1]+b[1])/2],span:Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1]))};
}
canvas.onpointerdown=e=>{
 if(!view||e.button!==0||pointers.size>=2)return;
 canvas.setPointerCapture(e.pointerId);
 const pos=screenPoint(e);
 if(!pointers.size){origin=pos;moved=false}else moved=true;
 pointers.set(e.pointerId,pos);
};
canvas.onpointermove=e=>{
 if(!pointers.has(e.pointerId))return;
 const pos=screenPoint(e);
 if(!moved&&Math.hypot(pos[0]-origin[0],pos[1]-origin[1])<12)return;
 moved=true;
 const old=gesture();pointers.set(e.pointerId,pos);
 if(threeD&&pointers.size===1){
  $('bearing').value=(((+$('bearing').value+(pos[0]-old.at[0])*.3+540)%360)-180);
  $('tilt').value=+$('tilt').value+(pos[1]-old.at[1])*.15;paint();return;
 }
 const now=gesture();navigate(now.span/old.span,old.at,now.at);
};
canvas.onpointercancel=canvas.onlostpointercapture=e=>{if(pointers.delete(e.pointerId))moved=true};
canvas.onpointerup=e=>{
 if(!pointers.delete(e.pointerId)||moved||!view)return;
 const [x,y]=screenPoint(e);
 if(y>=canvas.height-57||x<0||x>=canvas.width||y<0)return;
 if(threeD){pickSurface(x,y);return}
 const {left,right,top,bottom}=view.rect;
 if(x<left||x>=right||y<top||y>=bottom){clear();$('cellInfo').textContent='Choose a cell inside the map frame.';return}
 if(pickMarker(x,y))return;
 unpick();const {ox,oy,scale}=view;
 const col=Math.floor((x-ox)/scale),row=Math.floor((y-oy)/scale);
 if(col<0||row<0||col>=m.width||row>=m.height){clear();$('cellInfo').textContent='Choose a cell inside Karabük.';return}
 quote({col,row});
};
canvas.addEventListener('wheel',e=>{
 if(!view||!e.deltaY)return;
 if(e.deltaY>0&&zoom===1&&!e.ctrlKey)return;
 e.preventDefault();
 navigate(Math.exp(-Math.sign(e.deltaY)*Math.min(.7,Math.abs(e.deltaY)*(e.deltaMode ? .12 : .003))),screenPoint(e));
},{passive:false});
canvas.onkeydown=e=>{
 const delta={ArrowLeft:[100,0],ArrowRight:[-100,0],ArrowUp:[0,100],ArrowDown:[0,-100]}[e.key];
 if(!view||e.ctrlKey||e.metaKey||e.altKey)return;
 if(delta){e.preventDefault();navigate(1,[0,0],delta)}
 if(e.key==='+'||e.key==='=')$('plus').click();
 if(e.key==='-')$('minus').click();
 if(e.key==='Home'){e.preventDefault();reset()}
};
$('save').onclick=()=>{if(!exportData)return;const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(exportData,null,2)],{type:'application/json'}));a.download='ParcelAtlas-estimate.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
$('town').onchange=()=>{
 const key=$('town').value;
 if(!m||key==='')return;
 focus=m.towns[Number(key)].slice(1);zoom=16;paint();
 $('town').value='';
};
function reset(){$('bearing').value=0;$('tilt').value=45;zoom=1;focus=[m.width/2,m.height/2];paint()}
$('reset').onclick=()=>m&&reset();
$('plus').onclick=()=>{if(!m)return;if(zoom===1&&selected)focus=[selected.col+.5,selected.row+.5];zoom=Math.min(128,zoom*2);paint()};
$('minus').onclick=()=>{if(!m)return;zoom=Math.max(1,zoom/2);if(zoom===1)reset();else paint()};
$('price').onclick=()=>m&&show(false);
window.addEventListener('resize',paint);
const startupControls=['coords','flat','oblique','markers','compare','capture','town','price','rates','support','reset','plus','minus','zone','band','train','demo','restore','clearFilters','exportMap','exportList'];
function lockStartup(locked){
 for(const key of startupControls)$(key).disabled=locked;
 form.querySelector('button.primary').disabled=locked;
}
lockStartup(true);
async function loadCoverage(src){
 $('support').disabled=true;
 try{
  const img=new Image();img.src=src;await img.decode();
  layers[1]=img;$('coverageStatus').textContent='';
 }catch{
  $('coverageStatus').textContent='Coverage unavailable. Select Coverage to retry.';
 }finally{$('support').disabled=false}
}
$('support').onclick=async()=>{
 if(!layers[1].naturalWidth)await loadCoverage('/support.png');
 if(layers[1].naturalWidth)show(true);
};
async function startMap(){
 $('retryMap').hidden=true;
 try{
  const initial=JSON.parse($('atlas-data').textContent);
  m=initial.meta;
  for(const row of initial.study){
   const tr=$('studyScores').insertRow();
   for(const value of [row.method,decimal(row.r2,3),fmt(row.rmse),fmt(row.mae)])tr.insertCell().textContent=value;
  }
  $('distribution').textContent=fmt(m.support_cells)+' of '+fmt(m.cells)+' grid centres pass the R06 screen ('+m.support_pct+'%). The remaining '+fmt(m.cells-m.support_cells)+' have limited evidence. This fraction measures coverage, not accuracy.';
  m.towns.forEach(([name],i)=>$('town').add(new Option(name,String(i))));
  $('zone').value=$('band').value='';
  reset();
  await refresh({},initial);
  lockStartup(false);
  $('exportList').disabled=!visible.length;
  loadCoverage('data:image/png;base64,'+initial.coverage);
 }catch(error){
  console.warn('Map initialization failed',error.name,error.message);
  m=null;view=null;lockStartup(true);
  $('preview').hidden=false;
  $('legend').textContent='Static Konut index (blue to red). Interactive map could not start.';
  $('status').textContent='Reload to restore interactive estimates.';
  $('retryMap').hidden=false;
 }
}
$('retryMap').onclick=()=>location.reload();
document.addEventListener('DOMContentLoaded',startMap,{once:true});
