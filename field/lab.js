'use strict';
let uploads={},current,mode='price',visible=[],requestId=0;
const filterKeys=['zone','class','budget','low','high'];
function drawOffers(ox,oy,scale){
 if(coverage||!markers)return;
 for(const r of visible){
  const x=ox+(r.col+.5)*scale,y=oy+(r.row+.5)*scale;
  ctx.beginPath();
  if(r.verdict==='Fair')ctx.arc(x,y,8,0,Math.PI*2);
  else{const direction=r.verdict==='Underpriced'?1:-1;ctx.moveTo(x-10,y-7*direction);ctx.lineTo(x+10,y-7*direction);ctx.lineTo(x,y+10*direction);ctx.closePath()}
  ctx.fillStyle={Underpriced:'#006958',Fair:'#244364',Overpriced:'#ad3e21'}[r.verdict];
  ctx.fill();ctx.lineWidth=3;ctx.strokeStyle='white';ctx.stroke();
 }
}
function unpick(){$('picked').textContent=''}
function choose(r){
 if(zoom>1){focus=[r.col+.5,r.row+.5];paint()}
 for(const k of ['lon','lat','zone','area','emsal','height','ask'])form.elements[k].value=r[k];
 form.elements.park.value=form.elements.transit.value='';
 $('picked').textContent=r.id+' · '+(r.id.startsWith('S')?'Generated example':'Your upload')+' · '+r.verdict;
 quote();$('picked').scrollIntoView({block:'nearest'});
}
function pickMarker(x,y){
 if(coverage||!markers)return false;
 const {ox,oy,scale}=view;
 let best,dist=20;
 for(const r of visible){
  const d=Math.hypot(x-ox-(r.col+.5)*scale,y-oy-(r.row+.5)*scale);
  if(d<dist){dist=d;best=r}
 }
 if(best)choose(best);
 return !!best;
}
function filter(){
 if(!current)return;
 const val=(k,fallback)=>$(k).value===''?fallback:Number($(k).value);
 visible=current.items.filter(r=>(!$('zone').value||r.zone===$('zone').value)
  &&(!$('class').value||r.verdict===$('class').value)
  &&r.area>=val('low',0)&&r.area<=val('high',Infinity)&&r.ask<=val('budget',Infinity))
  .sort((a,b)=>a.gap-b.gap);
 $('count').textContent=visible.length?visible.length+' matches · ▼ below / ● fair / ▲ above':'No matches. Clear filters or widen your range.';
 $('offers').replaceChildren(...visible.map(r=>{
  const b=document.createElement('button');
  b.textContent=r.id+' · '+r.zone+' · '+fmt(r.area)+' m² · '+fmt(r.ask)+' TL  /  '+r.verdict+' '+r.gap.toFixed(1)+'%';
  b.onclick=()=>choose(r);return b;
 }));
 $('exportList').disabled=!visible.length;
 paint();
}
function ratesView(){
 if(!current)return;
 show(false);mode='rates';$('mapTitle').textContent='Estimated TL/m²';layers[0]=current.priceImg;
 $('price').setAttribute('aria-pressed','false');$('rates').setAttribute('aria-pressed','true');
 $('legend').textContent='TL/m² · fixed price breaks across zones and versions. k = thousand.';paint();
}
function renderScores(r){
 const score=x=>'R² '+(x.r2===null?'undefined (constant rates)':x.r2.toFixed(5))+' · RMSE '+x.rmse.toFixed(4)+' · MAE '+x.mae.toFixed(2)+' TL/m²';
 $('scores').textContent='Synthetic benchmark · 36 examples\nR06 · 2026-12-21   '+score(r.before)
  +(r.training?'\n'+r.version+' · '+r.date+'   '+score(r.after)+' · '+r.training+' update labels':'');
 if(r.evaluation){
  const e=r.evaluation;
  $('scores').textContent+='\nEvaluation only · '+e.n+' rows · '+e.blocks+' blocks'
   +'\nR06 before   '+score(e.before)+'\nFinal fit   '+score(e.after);
 }
 if(r.cv){
  const v=r.cv;
  $('scores').textContent+='\nUploaded examples · '+v.n+' rows · '+v.blocks+' spatial blocks · '+v.folds+' folds'
   +'\nR06 before   '+score(v.before)+'\nRefitted on other blocks   '+score(v.after);
 }else if(r.training){
  $('scores').textContent+='\nUpload labels in at least three different 8 km blocks for spatial validation.';
 }
}
async function refresh(next,initial=null){
 const id=++requestId;
 $('status').textContent='Checking inputs and computing the map…';
 for(const k of ['train','demo','restore','zone','band','clearFilters'])$(k).disabled=true;
 try{
  let r=initial?.grid;
  if(!initial){
   const res=await fetch('/lab',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({uploads:next,band:$('band').value,zone:$('zone').value||'Konut'})});
   r=await res.json();
   if(!res.ok)throw new Error(r.error);
  }
  await Promise.all(['index','price'].map(async k=>{
   const img=new Image();
   img.src=initial&&k==='index'?$('preview').src:'data:image/png;base64,'+r[k];
   await img.decode();r[k+'Img']=img;
  }));
  if(id!==requestId)return;
  r.band=$('band').value;
  r.filterZone=$('zone').value;
  if(current&&current.version!==r.version)clearSites();
  current=r;uploads=next;m.median=r.median;
  $('active').textContent=r.version+' · '+(r.training?'TEMPORARY UPDATE':'FIELD MODEL')+' · '+r.date;
  $('reference').textContent='Map · 500 m² '+r.zone+' · Emsal 1 · height 9.5 m · median '+fmt(r.median)+' TL/m². Grid filter affects both value maps only. Offer filters apply to dots. The lot form estimates a single site.';
  $('status').textContent=r.training?'Update active for this tab. Restore R06 to discard it.':'R06 baseline active.';
  if(initial)$('preview').hidden=true;
  renderScores(r);filter();unpick();
  if(mode==='rates')ratesView();else show(coverage&&!!layers[1].naturalWidth);
  await quote(null,initial);
 }catch(err){
  if(initial)throw err;
  $('band').value=current?.band||'';
  $('zone').value=current?.filterZone||'';
  $('status').textContent=err.message+' No changes applied.';
  if(!current)$('legend').textContent='Unable to load examples. Reload to try again.';
 }finally{
  if(!initial&&id===requestId)for(const k of ['train','demo','restore','zone','band','clearFilters'])$(k).disabled=false;
 }
}
for(const k of filterKeys.slice(1))$(k).oninput=filter;
$('band').onchange=$('zone').onchange=()=>refresh(uploads);
$('clearFilters').onclick=()=>{for(const k of [...filterKeys,'band'])$(k).value='';refresh(uploads)};
$('rates').onclick=ratesView;
$('restore').onclick=()=>{
 for(const k of [...filterKeys,'band','listings','features','evaluation'])$(k).value='';
 form.reset();reset();show(false);refresh({});
};
async function upload(demo){
 try{
  const next={};
  for(const k of ['listings','features','evaluation']){
   const f=$(k).files[0];
   if(demo){
    if(k==='evaluation')continue;
    const response=await fetch('/'+k+(k==='features'?'.geojson':'.csv'));
    if(!response.ok)throw new Error('Template unavailable.');
    next[k]=await response.text();
   }else if(f){
    if(f.size>60000)throw new Error('Maximum file size is 60 KB.');
    const text=await f.text();
    const allowed=k==='features'?['park','transit']:['area','zone','emsal','height','ask'];
    const same=(actual,keys)=>actual.slice().sort().join(',')===keys.slice().sort().join(',');
    if(text.trimStart().startsWith('{')){
     let doc;
     try{doc=JSON.parse(text)}catch{throw new Error('Invalid GeoJSON syntax.')}
     if(!same(Object.keys(doc||{}),['type','features'])||!Array.isArray(doc.features)||
       !doc.features.every(x=>same(Object.keys(x||{}),['type','geometry','properties'])&&
       same(Object.keys(x.properties||{}),allowed)&&same(Object.keys(x.geometry||{}),['type','coordinates'])))
       throw new Error('Use only the template GeoJSON fields. Remove identifiers and extra properties.');
    }else if(!same(text.trim().split(/\r?\n/)[0].split(','),['lon','lat',...allowed])){
     throw new Error('Expected CSV columns: '+['lon','lat',...allowed].join(', '));
    }
    next[k]=text;
   }
  }
  if(!Object.keys(next).length)throw new Error('Select a CSV or GeoJSON file first.');
  await refresh(next);
 }catch(e){$('status').textContent=e.message}
}
$('demo').onclick=()=>upload(true);
$('train').onclick=()=>upload(false);
$('metrics').onclick=()=>{
 if(!current)return;
 const {version,date,zone,training,before,after,cv,evaluation}=current;
 const report={version,date,zone,original:184,training,syntheticBenchmark:{before,after},uploadBlockCV:cv,evaluation};
 const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
 saveFile(url,'Atlas-validation.json');setTimeout(()=>URL.revokeObjectURL(url),1000);
};
function saveFile(href,name){
 const a=document.createElement('a');a.download=name;a.href=href;a.click();if(href.startsWith('blob:'))setTimeout(()=>URL.revokeObjectURL(href),30000);
}
$('exportMap').onclick=()=>{if(current)exportPlate()};
$('exportList').onclick=()=>{
 const keys=['id','zone','lon','lat','area','emsal','height','ask','unit','gap','verdict'];
 const csv=['model,'+keys.join(','),...visible.map(r=>[current.version,...keys.map(k=>r[k])].join(','))].join('\r\n');
 const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
 saveFile(url,'Atlas-offers.csv');setTimeout(()=>URL.revokeObjectURL(url),1000);
};
