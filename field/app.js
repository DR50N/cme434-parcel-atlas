'use strict';
const $=id=>document.getElementById(id),canvas=$('map'),ctx=canvas.getContext('2d'),form=$('form'),answer=$('answer');
let m,selected,exportData,version=0,zoom=1,focus,view,coverage=false;
const fmt=v=>Math.round(v).toLocaleString('en-US');
const layers=[new Image(),new Image()];
function paint(){
 if(!m||!focus||!layers[+coverage].naturalWidth)return;
 const w=canvas.width=Math.round(canvas.clientWidth*2),h=canvas.height=Math.round(canvas.clientHeight*2);
 const scale=Math.min((w-60)/m.width,(h-72)/m.height)*zoom;
 const ox=w/2-focus[0]*scale,oy=h/2-focus[1]*scale;
 view={scale,ox,oy};ctx.imageSmoothingEnabled=false;
 ctx.drawImage(layers[+coverage],ox,oy,m.width*scale,m.height*scale);
 ctx.font='bold 24px Arial';ctx.textAlign='center';ctx.lineWidth=6;ctx.strokeStyle='white';ctx.fillStyle='#142f42';
 for(const [name,u,v] of m.towns){
  const x=ox+u*scale,y=oy+v*scale;
  ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);ctx.fill();
  ctx.strokeText(name,x,y-12);ctx.fillText(name,x,y-12);
 }
 drawOffers(ox,oy,scale);
 if(selected){
  ctx.beginPath();ctx.arc(ox+(selected.col+.5)*scale,oy+(selected.row+.5)*scale,13,0,Math.PI*2);
  ctx.fillStyle='#122638';ctx.fill();ctx.stroke();
 }
 ctx.textAlign='left';ctx.fillStyle='#142f42';ctx.fillText('N ↑',20,36);
 const km=zoom>2?5:10;ctx.fillRect(22,h-22,scale*km*1000/m.step,4);ctx.fillText(km+' km',22,h-30);
 if(!coverage){
  const labels=mode==='rates'?['<400','400','800','1.5k','3k','6k+']:['<40','40','70','100','150','250+'];const dx=(w-165)/6;
  ctx.font='bold 21px Arial';ctx.textAlign='center';
  m.palette.forEach((c,i)=>{ctx.fillStyle=c;ctx.fillRect(145+i*dx,h-26,dx+1,14);ctx.fillStyle='#142f42';ctx.fillText(labels[i],145+dx*(i+.5),h-32)});
 }
}
function show(flag){
 mode=flag?"support":"price";$("rates").setAttribute("aria-pressed","false");if(current)layers[0]=current.indexImg;
 $('mapTitle').textContent=flag?'Coverage':'Land price index';
 coverage=flag;$('price').setAttribute('aria-pressed',String(!flag));$('support').setAttribute('aria-pressed',String(flag));
 $('legend').textContent=flag?'Teal covers '+m.support_pct+'% of cells. These have at least five training sites in the 10 km block and pass water and terrain checks. Grey indicates limited evidence.':'100 = '+fmt(m.median)+' TL/m². Dark blue marks lower rates and red marks higher rates. Legend values are lower bounds.';
 paint()
}
function clear(){version++;exportData=null;$('save').hidden=true;answer.textContent='';selected=null;paint()}
async function quote(cell,initial){
 if(!m||!form.reportValidity())return;
 const data={};
 for(const [k,v] of new FormData(form))if(v!=='')data[k]=k==='zone'?v:Number(v);
 if(cell){delete data.lon;delete data.lat;Object.assign(data,cell)}
 clear();const seq=version;answer.textContent='Calculating…';
 try{
  let r;
  if(initial && JSON.stringify(data)===JSON.stringify(initial.point)){
   r=initial.estimate;
  }else{
   const resp=await fetch('/lab',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({point:data,uploads})});
   r=await resp.json();if(seq!==version)return;
   if(!resp.ok)throw new Error(r.error);
  }
  selected=r;
  if(cell){form.elements.lat.value=r.lat.toFixed(6);form.elements.lon.value=r.lon.toFixed(6)}
  const rate=document.createElement('strong');rate.textContent=fmt(r.unit)+' TL/m²';answer.replaceChildren(rate);
  answer.append(fmt(r.total)+' TL total · Konut index '+fmt(r.index));
  if(r.verdict)answer.append('\n'+r.verdict+' · '+r.gap.toFixed(1)+'% against estimate');
  if('park' in data||'transit' in data)answer.append('\nScenario: '+fmt(r.scenario)+' TL/m² ('+((r.scenario/r.unit-1)*100).toFixed(1)+'%)');
  for(const s of r.warnings){const e=document.createElement('em');e.textContent=s;answer.append(e)}
  exportData={model:current?.version||'R06',layers:'public 160 m',inputs:data,estimate:r,notice:'Research guidance only. This is not an appraisal.'};
  $('save').hidden=false;paint()
 }catch(e){if(seq===version)answer.textContent=e.message||'Estimate unavailable. Please try again.'}
}
form.addEventListener('submit',e=>{e.preventDefault();quote()});form.addEventListener('input',()=>{unpick();clear()});
canvas.onclick=e=>{if(!view||pickMarker(e))return;unpick();const {ox,oy,scale}=view;quote({col:Math.floor((e.offsetX*2-ox)/scale),row:Math.floor((e.offsetY*2-oy)/scale)})};
$('save').onclick=()=>{if(!exportData)return;const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(exportData,null,2)],{type:'application/json'}));a.download='ParcelAtlas-estimate.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
function reset(){zoom=1;focus=[m.width/2,m.height/2];paint()}
$('reset').onclick=()=>m&&reset();
$('plus').onclick=()=>{if(!m)return;if(selected)focus=[selected.col+.5,selected.row+.5];zoom=Math.min(8,zoom*2);paint()};
$('minus').onclick=()=>{if(!m)return;zoom=Math.max(1,zoom/2);if(zoom===1)reset();else paint()};
$('price').onclick=()=>m&&show(false);
window.addEventListener('resize',paint);
const startupControls=['price','rates','support','reset','plus','minus','zone','band','train','demo','restore','clearFilters','exportMap','exportList'];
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
