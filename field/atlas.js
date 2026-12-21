// Shared scientific readout and comparison tools. No browser storage is used. Point estimates are calculated by the backend.
let threeD=false,split=false,markers=true,sceneId=0,hitMap,terrain,satellite,shade,texture;
const sites=[];
const decimal=(n,d=1)=>n.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
function inspectCell(r){
 const c=r.cell;
 $('coordNote').textContent='Grid centre: '+r.lat.toFixed(6)+', '+r.lon.toFixed(6)+(c.snap_m===null?'':' / input: '+exportData.inputs.lat+', '+exportData.inputs.lon+' / offset '+decimal(c.snap_m)+' m');
 $('screen').parentElement.dataset.limited=String(!c.supported);
 $('screen').textContent=c.supported?'R06 · passes coverage screen':'Limited evidence · '+c.flags.join(' · ');
 const names={ndvi:'NDVI',ndbi:'NDBI',mndwi:'MNDWI',nbr:'NBR',bsi:'Bare soil index'};
 $('variables').replaceChildren(...Object.entries(c.features).flatMap(([k,v])=>{
  const label=document.createElement('dt'),value=document.createElement('dd');
  label.textContent=names[k]||k.replace(/_(m|deg|share)$/,'').replace(/^./,l=>l.toUpperCase());
  value.textContent=k.endsWith('_share')?decimal(v*100)+'%':k.endsWith('_m')?decimal(v)+' m':k.endsWith('_deg')?decimal(v)+'°':decimal(v,3);
  return [label,value];
 }));
 $('evidence').hidden=false;
 $('refValue').textContent='Map reference · '+c.zone+' 500 m² · '+decimal(c.reference,2)+' TL/m² · index '+decimal(100*c.reference/current.median)+' (100 = '+decimal(current.median,2)+' TL/m²).';
 $('terrainValue').textContent='E '+c.easting+' · N '+c.northing+' m (EPSG:32636)'+(c.snap_m===null?' · cell selected':' · centre offset '+decimal(c.snap_m)+' m')+' · surface '+decimal(c.elevation_m)+' m EGM2008 · slope '+decimal(c.slope_deg)+'°';
 updatePin();
}
function identity(){
 return JSON.stringify([current.version,selected.col,selected.row,exportData.inputs.zone,exportData.inputs.area,exportData.inputs.emsal,exportData.inputs.height,exportData.inputs.ask,exportData.inputs.park,exportData.inputs.transit]);
}
function updatePin(){
 const duplicate=selected&&exportData&&sites.some(s=>s.key===identity());
 $('pin').disabled=!!duplicate||sites.length>=3;
 $('pin').textContent=duplicate?'Already added':sites.length>=3?'Remove a site first':'Add to comparison';
}
function listSites(){
 $('pinned').hidden=!sites.length;
 $('sites').replaceChildren(...sites.map(({r,d},i)=>{
  const div=document.createElement('div'),btn=document.createElement('button');
  div.textContent=String.fromCharCode(65+i)+' · '+d.zone+' · '+d.area+' m²\n'+r.lat.toFixed(5)+', '+r.lon.toFixed(5)+'\nEmsal '+d.emsal+' · '+d.height+' m\n'+fmt(r.unit)+' TL/m² · '+fmt(r.total)+' TL'+
    (i?'\n'+decimal((r.unit/sites[0].r.unit-1)*100)+'% vs A per m²':'')+
    (r.verdict?'\n'+r.verdict+' '+decimal(r.gap)+'%':'')+
    (d.park!=null||d.transit!=null?'\nScenario '+fmt(r.scenario)+' TL/m²':'')+
    '\n'+(r.cell.supported?'Passes screen':'Limited evidence')+(r.warnings.length?' · review warnings':'');
  btn.textContent='Remove '+String.fromCharCode(65+i);
  btn.onclick=()=>{sites.splice(i,1);listSites()};
  div.append(btn);return div;
 }));
 updatePin();
}
function clearSites(){sites.length=0;listSites()}
$('clearSites').onclick=clearSites;
$('pin').onclick=()=>{
 if(!exportData||sites.length>=3||sites.some(s=>s.key===identity()))return;
 sites.push({key:identity(),r:selected,d:exportData.inputs});listSites();
};
$('geo').onclick=()=>{
 if(!exportData)return;
 const c=selected.cell;
 const feature={type:'Feature',geometry:{type:'Polygon',coordinates:[c.ring]},properties:{
  model:current.version,date:current.date,grid:'EPSG:32636',cell_m:160,
  row:selected.row,col:selected.col,zone:c.zone,area_m2:500,emsal:1,height_m:9.5,
  TRY_m2:c.reference,median_TRY_m2:current.median,index:100*c.reference/current.median,
  support_R06:c.supported,flags:c.flags,elevation_m_EGM2008:c.elevation_m,slope_deg:c.slope_deg,
  scope:'Reference cell only. No cadastral boundary or appraisal.',
  sources:'https://github.com/DR50N/cme434-parcel-atlas/blob/main/docs/SOURCES.md'}};
 saveFile(URL.createObjectURL(new Blob([JSON.stringify(feature)],{type:'application/geo+json'})),'Atlas-cell.geojson');
};
function buffer(w,h){
 const out=document.createElement('canvas');out.width=w;out.height=h;return out;
}
function pixels(img){
 const c=buffer(m.width,m.height).getContext('2d');c.drawImage(img,0,0);
 return c.getImageData(0,0,m.width,m.height).data;
}
async function imageAt(url){
 const image=new Image();image.src=url;await image.decode();return image;
}
function makeRelief(img){
 const data=pixels(img),w=m.width,h=m.height,z=new Float32Array(w*h);
 const relief=buffer(w,h),g=relief.getContext('2d'),r=g.createImageData(w,h);
 for(let i=0;i<z.length;i++)z[i]=(256*data[i*4]+data[i*4+1])/10;
 for(let i=0;i<z.length;i++){
  if(!z[i])continue;
  const x=i%w;
  const dx=((x<w-1&&z[i+1]||z[i])-(x&&z[i-1]||z[i]))/(2*m.step);
  const dy=((z[i+w]||z[i])-(z[i-w]||z[i]))/(2*m.step);
  const light=(.5*(dx+dy)+Math.SQRT1_2)/Math.hypot(dx,dy,1);
  const v=Math.max(48,Math.min(247,50+176*light));
  r.data.set([v*.96,v,v*.98,255],i*4);
 }
 g.putImageData(r,0,0);terrain=z;shade=relief;
}
async function setView(kind){
 const id=++sceneId;
 $('layerState').textContent=kind==='flat'?'':'Loading local geographic layer…';
 try{
  if(kind==='split'&&$('backdrop').value==='sat'){
   if(!satellite)satellite=await imageAt('/sentinel.jpg');
  }else if(kind!=='flat'&&!terrain)makeRelief(await imageAt('/terrain.png'));
  if(id!==sceneId)return;
  threeD=kind==='terrain';split=kind==='split';
  $('layerState').textContent='';
 }catch{
  if(id!==sceneId)return;
  threeD=split=false;
  $('layerState').textContent='Optional layer unavailable. The 2D map is still active. Retry using the view button.';
 }
 $('frameOptions').hidden=threeD;
 $('splitTools').hidden=!split;$('orbitTools').hidden=!threeD;
 $('mapHelp').hidden=threeD;
 for(const [key,on] of [['flat',!split&&!threeD],['oblique',threeD],['compare',split]])$(key).setAttribute('aria-pressed',String(on));
 $('markers').disabled=threeD||coverage;
 paint();
}
$('flat').onclick=()=>setView('flat');
$('oblique').onclick=()=>setView('terrain');
$('compare').onclick=()=>setView(split?'flat':'split');
$('backdrop').onchange=()=>setView('split');
$('markers').onclick=()=>{markers=!markers;$('markers').setAttribute('aria-pressed',String(markers));paint()};
for(const k of ['swipe','bearing','tilt','exag'])$(k).oninput=paint;
function drawSplit(w,h,ox,oy,scale){
 const cut=view.rect.left+(view.rect.right-view.rect.left)*Number($('swipe').value)/100;
 const img=$('backdrop').value==='sat'?satellite:shade;
 if(!img)return;
 ctx.save();ctx.beginPath();ctx.rect(0,0,cut,h);ctx.clip();
 ctx.clearRect(0,0,w,h);ctx.imageSmoothingEnabled=true;
 ctx.drawImage(img,ox,oy,m.width*scale,m.height*scale);ctx.restore();
 ctx.fillStyle='white';ctx.fillRect(cut-4,0,8,h);
 ctx.fillStyle='#163243';ctx.fillRect(cut-1,0,2,h);
}
// Orthographic height field. Traverse each screen column from back to front.
// Bilinear height interpolation affects display only. Classes and picks use the source cell.
function renderTerrain(w,h,scale){
 const width=m.width,height=m.height,angle=+$('bearing').value*Math.PI/180;
 const tilt=+$('tilt').value*Math.PI/180,exag=+$('exag').value;
 const ca=Math.cos(angle),sa=Math.sin(angle),ct=Math.cos(tilt),st=Math.sin(tilt);
 const layer=layers[+coverage];
 if(texture?.layer!==layer)texture={layer,colors:pixels(layer),light:pixels(shade)};
 const {colors,light}=texture;
 const frame=ctx.createImageData(w,h),out=frame.data;
 hitMap=new Int32Array(w*h).fill(-1);
 const centre=Math.min(height-1,Math.floor(focus[1]))*width+Math.min(width-1,Math.floor(focus[0]));
 const mid=terrain[centre]||945;
 const range=Math.min(Math.hypot(width,height),h/(2*scale*ct)+Math.tan(tilt)*exag*13+2);
 const step=Math.max(.04,Math.min(.75,1.3/scale));

 for(let sx=0;sx<w;sx++){
  const u=(sx-w/2)/scale,ax=focus[0]+u*ca,ay=focus[1]-u*sa;
  let last=-1,previous=0;
  for(let v=-range;v<range;v+=step){
   const x=ax+v*sa,y=ay+v*ca;
   if(x<0||y<0||x>=width||y>=height){last=-1;continue}
   const i=Math.floor(y)*width+Math.floor(x),z=terrain[i],k=i*4;
   if(!z||!colors[k+3]){last=-1;continue}
   const xx=Math.max(0,x-.5),yy=Math.max(0,y-.5),col=Math.floor(xx),row=Math.floor(yy);
   const a=row*width+col,b=col+1<width?a+1:a,fx=xx-col,fy=yy-row;
   const top=(terrain[a]||z)*(1-fx)+(terrain[b]||z)*fx;
   const bottom=(terrain[a+width]||z)*(1-fx)+(terrain[b+width]||z)*fx;
   const elev=top*(1-fy)+bottom*fy;
   const sy=Math.round((h-54)/2+scale*(v*ct-(elev-mid)*exag*st/m.step));
   const factor=.45+light[k+1]/310;
   const start=Math.max(0,last<0?sy:Math.min(previous,sy)),end=Math.min(h-55,last<0?sy:Math.max(previous,sy));
   for(let j=start;j<=end;j++){
    const pos=j*w+sx,p=pos*4;
    out[p]=colors[k]*factor;out[p+1]=colors[k+1]*factor;out[p+2]=colors[k+2]*factor;out[p+3]=255;
    hitMap[pos]=i;
   }
   previous=sy;last=i;
  }
 }
 ctx.putImageData(frame,0,0);
 ctx.textAlign='left';ctx.font='bold 22px Arial';ctx.fillStyle='#122f40';
 ctx.fillText('3D  ·  '+exag+'× vertical  ·  '+$('tilt').value+'° tilt  ·  '+$('bearing').value+'° rotation',20,h-18);
 if(selected){
  const dx=selected.col+.5-focus[0],dy=selected.row+.5-focus[1];
  const x=Math.round(w/2+(dx*ca-dy*sa)*scale);
  const y=Math.round((h-54)/2+((dx*sa+dy*ca)*ct-(selected.cell.elevation_m-mid)*exag*st/m.step)*scale);
  if(x>=0&&x<w&&y>=0&&y<h-55&&hitMap[y*w+x]===selected.row*width+selected.col){
   ctx.beginPath();ctx.arc(x,y,9,0,Math.PI*2);ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=4;ctx.stroke();
  }
 }
}
function pickSurface(x,y){
 const i=hitMap?.[Math.floor(y)*canvas.width+Math.floor(x)];
 if(!(i>=0)){$('layerState').textContent='Select a coloured surface cell.';return}
 $('layerState').textContent='';unpick();quote({col:i%m.width,row:Math.floor(i/m.width)});
}
function exportPlate(){
 const width=Math.max(1080,canvas.width),out=buffer(width,canvas.height+352),g=out.getContext('2d');
 g.fillStyle='#fff';g.fillRect(0,0,out.width,out.height);
 g.fillStyle='#122f40';g.font='bold 34px Georgia';
 g.fillText('Karabük  /  '+$('mapTitle').textContent,32,50);
 g.font='22px Arial';
 const label=threeD?'3D · vertical '+$('exag').value+'×':split?'Split · left '+$('backdrop').selectedOptions[0].text:'2D · grid north';
 g.fillText(current.version+'  /  '+current.date+'  /  '+label+(threeD?'':'  /  '+$('frameUnits').selectedOptions[0].text),32,90,width-64);
 g.fillStyle='#e5ecea';g.fillRect(0,110,width,canvas.height);
 g.drawImage(canvas,Math.floor((width-canvas.width)/2),110);
 g.fillStyle='#122f40';g.font='20px Arial';
 const lines=[
  coverage?'R06 support screen · teal passes / grey limited · '+m.support_pct+'% pass. Not a probability.':
  current.zone+' · 500 m² · Emsal 1 · 9.5 m · median '+decimal(current.median,2)+' TL/m² · '+$('band').selectedOptions[0].text,
  coverage?'≥5 study sites per 10 km block · water ≤50% · no elevation edge':
   (mode==='rates'?'TL/m² · <400 | 400 | 800 | 1,500 | 3,000 | ≥6,000':'Index · <40 | 40 | 70 | 100 | 150 | ≥250')+' · lower bounds, blue to red',
  'WGS 84 / UTM 36N · EPSG:32636 · 160 m cells · '+(threeD?'Shaded terrain':markers&&!coverage?'Markers: generated or submitted examples':'No offer markers'),
  'Research guidance only · asking prices · no cadastral or official appraisal authority',
  '© OpenStreetMap contributors · modified Copernicus Sentinel data 2026 · GLO-30 · ESA WorldCover 2021',
  'Sources & notices: github.com/DR50N/cme434-parcel-atlas/blob/main/docs/SOURCES.md'
 ];
 lines.forEach((s,i)=>g.fillText(s,32,canvas.height+148+i*34,width-64));
 saveFile(out.toDataURL('image/png'),'Atlas-'+current.version+'-'+current.zone+'-'+mode+'.png');
}
$('capture').onclick=exportPlate;

$('coords').onclick=()=>{
 const box=$('coordBox');box.hidden=!box.hidden;
 $('coords').setAttribute('aria-expanded',String(!box.hidden));
 if(!box.hidden)$('locationPair').focus();
};
$('locationPair').onkeydown=e=>{if(e.key==='Enter')$('locate').click()};
$('locate').onclick=async()=>{
 const pair=$('locationPair').value.trim().split(/\s*,\s*|\s+/);
 const [lat,lon]=pair.map(Number);
 if(pair.length!==2||!pair.every(x=>/^\d+(\.\d+)?$/.test(x))||lat<40||lat>42||lon<31||lon>34){
  $('coordNote').textContent='Enter latitude first, then longitude near Karabük. Example: 41.19554, 32.623115.';return;
 }
 form.elements.lat.value=lat;form.elements.lon.value=lon;unpick();
 const r=await quote();
 if(r&&selected===r){
  zoom=Math.max(16,zoom);focus=[r.col+.5,r.row+.5];paint();
  canvas.scrollIntoView({block:'center'});
 }else if(!selected)$('coordNote').textContent=$('cellInfo').textContent;
};
$('copyPoint').onclick=async()=>{
 if(!selected){$('coordNote').textContent='Select a valid location first.';return}
 const pair=selected.lat.toFixed(6)+', '+selected.lon.toFixed(6);
 try{await navigator.clipboard.writeText(pair);$('coordNote').textContent='Copied grid centre: '+pair}
 catch{$('locationPair').value=pair;$('locationPair').select();$('coordNote').textContent='Copy the selected grid centre manually.'}
};
