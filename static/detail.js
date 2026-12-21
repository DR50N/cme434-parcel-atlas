"use strict";
// WGS84 transverse Mercator on this province only, central meridian 33° E.
// The backend remains authoritative for containment, reference cells and predictions.
const rad=Math.PI/180, e2=0.0066943799901413165, k0=.9996, axis=6378137;
function projectSite(lat,lon){
  const f=lat*rad,c=Math.cos(f),t=Math.tan(f),T=t*t,C=e2/(1-e2)*c*c;
  const A=c*(lon-33)*rad,N=axis/Math.sqrt(1-e2*Math.sin(f)**2);
  const M=axis*((1-e2/4-3*e2**2/64-5*e2**3/256)*f-(3*e2/8+3*e2**2/32+45*e2**3/1024)*Math.sin(2*f)
    +(15*e2**2/256+45*e2**3/1024)*Math.sin(4*f)-(35*e2**3/3072)*Math.sin(6*f));
  return {x:500000+k0*N*(A+(1-T+C)*A**3/6+(5-18*T+T*T+72*C-58*e2/(1-e2))*A**5/120),
    y:k0*(M+N*t*(A*A/2+(5-T+9*C+4*C*C)*A**4/24+(61-58*T+T*T+600*C-330*e2/(1-e2))*A**6/720))};
}
function fromSite(x,y){
  let lat=41.2+(y-4561100)/111040,lng=33+(x-500000)/83900;
  for(let i=0;i<4;i++){
    const p=projectSite(lat,lng);
    lng+=(x-p.x)/(111450*Math.cos(lat*rad));lat+=(y-p.y)/111040;
  }
  return L.latLng(lat,lng);
}
const detail={seq:0,tint:null,cache:null,loaded:null,focus:null,gridKey:null,stored:null};
const isClass=()=>["index","unit","support"].includes(state.layer);
function tintAmount(){
  if(!isClass())return 1;
  if(detail.tint!=null)return detail.tint;
  if(scene.active)return Math.min(.79,.32+.47*scene.camera.span/44000);
  const z=map.getZoom();
  return z<10.5?.97:z<12?.73:z<13?.57:z<14?.43:z<15?.32:z<17?.23:.16;
}
function syncTint(){
  const amount=tintAmount();
  $("autoTint").setAttribute("aria-pressed",String(detail.tint==null));
  $("tint").value=Math.round(amount*100);
  $("tintLabel").textContent=`${$("tint").value}%`;
  $("tint").parentElement.parentElement.hidden=!isClass();
  layer?.setOpacity(amount);
  if(detail.loaded)detail.loaded.paint.style.opacity=amount;
  if(scene.active)queueScene();
}
async function bytes(path,signal){
  const r=await fetch("/api/display/"+path,{signal});
  if(!r.ok)throw Error("Local layer unavailable");
  return new Uint8Array(await r.arrayBuffer());
}
async function classGrid(){
  const key=new URLSearchParams({zone:state.zone,group:state.group,v:db.summary.version,rev:db.revision}).toString();
  if(detail.gridKey!==key){
    detail.gridKey=key;
    detail.stored=fetch("/api/display/cells?"+key).then(async r=>{
      if(!r.ok||r.headers.get("X-Model-Version")!==db.summary.version||Number(r.headers.get("X-Model-Revision"))!==db.revision)throw Error("Model revision changed.");
      const data=new Uint8Array(await r.arrayBuffer());
      if(data.length!==563*550)throw Error("Incomplete model grid.");
      return data;
    }).catch(e=>{if(detail.gridKey===key)detail.gridKey=null;throw e;});
  }
  return detail.stored;
}
function canvasLayer(pane,bounds,size){
  const el=document.createElement("canvas");
  const scale=Math.min(devicePixelRatio,2,3000/size.x,2300/size.y);
  el.width=Math.round(size.x*scale);el.height=Math.round(size.y*scale);
  el.style.width=size.x+"px";el.style.height=size.y+"px";
  el.className="leaflet-layer close-sheet";el.setAttribute("aria-hidden","true");
  const c=el.getContext("2d");c.scale(el.width/size.x,el.height/size.y);
  const origin=map.latLngToLayerPoint(bounds.getNorthWest());
  L.DomUtil.setPosition(el,origin);
  map.getPane(pane).append(el);
  return [el,c];
}
function hideDetail(){
  if(detail.loaded){for(const el of detail.loaded.elements)el.remove();detail.loaded=null;}
  $("zoomKey").hidden=true;
  $("retryDetail").hidden=true;
}
function clearDetail(){
  clearTimeout(detail.timer);detail.seq++;detail.ctrl?.abort();
  hideDetail();$("mapCanvas").dataset.detail="off";
}
function scheduleDetail(delay=45){
  if(scene.active||!view.ready||map.getZoom()<10.5||$("explore").hidden){clearDetail();return;}
  const id=++detail.seq;
  detail.ctrl?.abort();clearTimeout(detail.timer);
  $("mapCanvas").dataset.detail="pending";
  $("level").textContent=`z${+map.getZoom().toFixed(1)}`;
  $("basis").textContent="Drawing detail…";$("zoomKey").hidden=view.compare;
  detail.timer=setTimeout(()=>loadDetail(id),delay);
}
function detailClip(){
  if(!detail.loaded?.split)return;
  const el=detail.loaded.split,b=el.getBoundingClientRect(),a=$("mapCanvas").getBoundingClientRect();
  const pos=a.left+a.width*view.x/100-b.left;
  el.style.clipPath=`inset(0 0 0 ${Math.max(0,pos)}px)`;
}
async function localImage(kind,args,signal){
  const r=await fetch(`/api/display/raster/${kind}.jpg?${args}`,{signal});
  if(!r.ok)throw Error("Raster unavailable");
  return createImageBitmap(await r.blob());
}
async function loadDetail(id){
  const z=map.getZoom(),bounds=map.getBounds(),size=map.getSize();
  const sw=L.CRS.EPSG3857.project(bounds.getSouthWest()),ne=L.CRS.EPSG3857.project(bounds.getNorthEast());
  const factor=Math.min(1.25,2500/size.x,2100/size.y,Math.sqrt(3900000/size.x/size.y));
  const args=new URLSearchParams({l:sw.x,b:sw.y,r:ne.x,t:ne.y,w:Math.round(size.x*factor),h:Math.round(size.y*factor)});
  const ext=new URLSearchParams({west:bounds.getWest(),south:bounds.getSouth(),east:bounds.getEast(),north:bounds.getNorth(),zoom:z});
  const signal=(detail.ctrl=new AbortController()).signal;
  const ref=["satellite","terrain"].includes(state.layer),kind=ref?state.layer:"paper";
  const street=$("streetMap").checked;
  const vectors=street?fetch("/api/display/vectors?"+ext,{signal}).then(r=>r.ok?r.json():null).catch(()=>null):null;
  const ras=(k)=>localImage(k,args,signal).catch(()=>null);
  try{
    const [bg,other,features,data]=await Promise.all([ras(kind),view.compare?ras(kind==="satellite"?"terrain":"satellite"):null,vectors,isClass()?classGrid():null]);
    if(signal.aborted||detail.seq!==id){bg?.close();other?.close();return;}
    hideDetail();
    const missing=(street&&!features)||!bg||(view.compare&&!other);
    const elements=[];
    const add=(pane="detail")=>{const pair=canvasLayer(pane,bounds,size);elements.push(pair[0]);return pair;};
    const [paper,g]=add(),[paint,t]=add(),[streets,s]=add(),[over,h]=add("highlight");
    detail.loaded={paper,paint,streets,over,h,elements,features:features?.features||[],z,bounds,size};
    const show=(c,im)=>{
      if(im){c.drawImage(im,0,0,size.x,size.y);im.close();}
      else{c.fillStyle="#eeefe9";c.fillRect(0,0,size.x,size.y);}
    };
    if(!bg&&ref)throw Error("Missing image");
    show(g,bg);
    if(data)drawClasses(t,s,data,z,bounds);
    drawStreetContext(g,s,detail.loaded,kind);
    detail.codes=data;
    paint.style.opacity=tintAmount();
    if(view.compare){
      const [split,d]=add();detail.loaded.split=split;
      if(!other)throw Error("Missing comparison");
      show(d,other);detailClip();
    }
    $("mapCanvas").dataset.detail=missing?"partial":"ready";
    $("retryDetail").hidden=!missing;
    $("level").textContent=`z${+z.toFixed(1)}`;
    $("basis").textContent=kind==="satellite"?"Sentinel-2 · 10 m":kind==="terrain"?"GLO-30 DSM · 80 m":
      isClass()?`160 m cells${z>=15&&street&&$("footprints").checked?" · ML footprints":""}`:"Local clusters";
    $("zoomKey").hidden=view.compare;
    if(missing)$("retryDetail").textContent="Some detail unavailable · retry";
    detailFocus();renderPins();
  }catch(e){
    if(detail.seq!==id||signal.aborted)return;
    hideDetail();$("mapCanvas").dataset.detail="error";$("retryDetail").hidden=false;
    $("retryDetail").textContent="Detail unavailable · retry";toast("Preview only. Retry detail or return to full extent.");
  }
}
function provinceClip(c){
  c.beginPath();
  const ring=coords=>coords.forEach(([x,y],i)=>{const p=map.latLngToContainerPoint([y,x]);if(i)c.lineTo(p.x,p.y);else c.moveTo(p.x,p.y);});
  for(const f of ctx.border.features){
    const g=f.geometry;
    if(g.type==="MultiPolygon")g.coordinates.forEach(poly=>poly.forEach(ring));else g.coordinates.forEach(ring);
  }
  c.clip("evenodd");
}
function localPoint(x,y){
  return map.project(fromSite(x,y)).subtract(map.getPixelOrigin()).add(L.DomUtil.getPosition(map.getPane("mapPane")));
}
function cellPath(c,col,row){
  const x=423360+160*col,y=4604160-160*row;
  for(const [i,[dx,dy]] of [[0,0],[160,0],[160,-160],[0,-160]].entries()){
    const p=localPoint(x+dx,y+dy);if(!i)c.moveTo(p.x,p.y);else c.lineTo(p.x,p.y);
  }
  c.closePath();
}
function drawClasses(c,s,gridData,z,bounds){
  const corners=[bounds.getNorthEast(),bounds.getSouthEast(),bounds.getNorthWest(),bounds.getSouthWest()].map(ll=>projectSite(ll.lat,ll.lng));
  const cols=corners.map(p=>Math.floor((p.x-423360)/160)),rows=corners.map(p=>Math.floor((4604160-p.y)/160));
  const left=Math.max(0,Math.min(...cols)-1),right=Math.min(562,Math.max(...cols)+1);
  const top=Math.max(0,Math.min(...rows)-1),end=Math.min(549,Math.max(...rows)+1);
  c.save();s.save();provinceClip(c);provinceClip(s);
  const lines=new Path2D(),paths=Array.from({length:8},()=>new Path2D());
  const edge=r=>Array.from({length:Math.max(0,right-left+2)},(_,i)=>localPoint(423360+(i+left)*160,4604160-r*160));
  let upper=edge(top);
  for(let r=top;r<=end;r++){
    const lower=edge(r+1);
    for(let col=left;col<=right;col++){
      const code=gridData[r*563+col];if(!code||code&16)continue;
      const idx=state.layer==="support"?(code&8?2:1):code&7;
      const p=paths[idx],j=col-left,a=upper[j],b=upper[j+1],d=lower[j],e=lower[j+1];
      p.moveTo(a.x,a.y);p.lineTo(b.x,b.y);p.lineTo(e.x,e.y);p.lineTo(d.x,d.y);p.closePath();
      if(z>=14){lines.moveTo(b.x,b.y);lines.lineTo(a.x,a.y);lines.lineTo(d.x,d.y);}
    }
    upper=lower;
  }
  const pal=state.layer==="support"?ctx.support:ctx.palette;
  pal.forEach((fill,i)=>{c.fillStyle=fill;c.fill(paths[i+1]);});
  const gridLines=lines;
  if(z>=14){s.strokeStyle="#29455785";s.lineWidth=z>=16?1.15:.75;s.setLineDash([4,4]);s.stroke(gridLines);}
  c.restore();s.restore();
}
function detailFocus(ll){
  const d=detail.loaded;
  if(!d)return;
  const {h,size,z}=d;h.clearRect(0,0,size.x,size.y);
  if(z<13||!isClass()||view.compare||!detail.codes)return;
  const target=state.selectedMarker?.getLatLng()||ll;
  if(!target||!map.getBounds().contains(target))return;
  const p=projectSite(target.lat,target.lng),c=Math.floor((p.x-423360)/160),r=Math.floor((4604160-p.y)/160);
  if(c<0||c>=563||r<0||r>=550||!(detail.codes[r*563+c]&7)||detail.codes[r*563+c]&16)return;
  h.save();provinceClip(h);h.beginPath();cellPath(h,c,r);
  h.strokeStyle="#fff";h.lineWidth=4;h.stroke();h.strokeStyle="#14374b";h.lineWidth=2;h.stroke();h.restore();
}

function drawStreetContext(base,top,d,kind){
  const z=d.z,W=d.size.x,H=d.size.y,paper=kind==="paper";
  const buckets={},labels=[];
  const pt=([x,y])=>map.project([y,x]).subtract(map.getPixelOrigin()).add(L.DomUtil.getPosition(map.getPane("mapPane")));
  const fill={forest:"#b1cdb582",grass:"#d6e7be91",residential:"#e1dcd7ad",industrial:"#cbc6cfac",park:"#acd2abe0",water:"#87bed3",building:"#a19d97"};
  const levels=["path","track","service","street","tertiary","secondary","primary","major"];
  const names=[];
  for(const f of d.features){
    const p=f.properties,k=p.kind,co=f.geometry.coordinates;
    if(f.geometry.type==="Point"){if(p.name)names.push({point:pt(co),k,name:p.name});continue;}
    if(k==="building"&&(!$("footprints").checked||!paper))continue;
    const key=k+(p.tunnel?"_t":"");
    const path=buckets[key]??=new Path2D();
    if(f.geometry.type==="Polygon"){
      for(const ring of co){
        for(let i=0;i<ring.length;i++){const q=pt(ring[i]);if(i)path.lineTo(q.x,q.y);else path.moveTo(q.x,q.y);}
        path.closePath();
      }
    }else{
      const points=co.map(pt);
      for(const [i,q] of points.entries()){if(i)path.lineTo(q.x,q.y);else path.moveTo(q.x,q.y);}
      const name=(z<14?p.ref:p.name)||p.ref||(k==="river"&&p.name);
      if(name&&levels.indexOf(k)>=0||name&&k==="river")labels.push({k,name,points,rank:levels.indexOf(k)});
    }
  }
  if(paper)for(const [k,col] of Object.entries(fill)){
    if(!buckets[k])continue;
    const c=k==="building"||k==="water"?top:base;
    c.fillStyle=col;c.fill(buckets[k],"evenodd");
    if(k==="building"){c.strokeStyle="#6f706e";c.lineWidth=.65;c.stroke(buckets[k]);}
  }
  top.lineCap="round";top.lineJoin="round";
  const stroke=(k,w,col,dash=[])=>{
    if(!buckets[k]||w<=0)return;
    top.strokeStyle=col;top.lineWidth=w;top.setLineDash(dash);top.stroke(buckets[k]);top.setLineDash([]);
  };
  const gain=Math.max(.65,Math.min(3.4,Math.pow(2,(z-14)/3.1)));
  if(paper||$("roads").checked){
    stroke("river",Math.max(1.9,3.5*gain),"#5dabc8");
    stroke("stream",Math.max(.85,1.3*gain),"#72b3cb");
    stroke("rail",1.6*gain,"#64686a");stroke("rail",.87*gain,"#fff",[3*gain,4*gain]);
    const widths=[.8,1.15,1.45,2.4,3.1,3.7,4.1,4.5];
    const colors=["#8c7867","#978d78","#fff","#fff","#fffdf6","#ffefca","#f9d296","#efbd76"];
    for(let i=0;i<levels.length;i++)stroke(levels[i]+"_t",widths[i]*gain,"#838079a9",[4,4]);
    for(let i=2;i<levels.length;i++)stroke(levels[i],widths[i]*gain+1.45,i>4?"#9c805e":"#a5a19e");
    for(let i=0;i<levels.length;i++)stroke(levels[i],widths[i]*gain,colors[i],i<2?[4,3]:[]);
  }
  if(!$("places").checked)return;
  const rect=getBox($("mapCanvas"));
  const busy=[...mapObstacles(),...all(".rankPin,.selectedPin,.place span").filter(e=>getComputedStyle(e).visibility==="visible").map(getBox)].map(a=>({left:a.left-rect.left,top:a.top-rect.top,right:a.right-rect.left,bottom:a.bottom-rect.top}));
  const seen=new Set();
  function label(q,name,angle,font,col,margin){
    if(q.x<16||q.y<28||q.x>W-12||q.y>H-26||seen.has(name))return false;
    top.font=font;
    const a=(top.measureText(name).width+7)/2,m=Math.abs(Math.sin(angle)),n=Math.abs(Math.cos(angle));
    const w=a*n+9*m,h=a*m+9*n;
    const box={left:q.x-w,right:q.x+w,top:q.y-h,bottom:q.y+h};
    if(box.left<10||box.top<18||box.right>W-5||box.bottom>H-15||busy.some(b=>intersects(b,box,margin)))return false;
    busy.push(box);seen.add(name);
    top.save();top.translate(q.x,q.y);top.rotate(angle);top.textAlign="center";top.textBaseline="middle";
    top.lineWidth=3.4;top.strokeStyle="#fcfcfaf5";top.fillStyle=col;top.strokeText(name,0,0);top.fillText(name,0,0);top.restore();return true;
  }
  const order=["village","suburb","neighbourhood","hamlet","poi"];
  names.sort((a,b)=>order.indexOf(a.k)-order.indexOf(b.k));
  for(const {point,k,name} of names){
    const town=k==="village"||k==="suburb";
    const shown=label(L.point(point.x,point.y-10),name,0,`${town?600:500} ${town?13:12}px 'Segoe UI',sans-serif`,town?"#1b3544":"#344e56",z<13?32:13);
    if(shown){top.fillStyle="#223f50";top.beginPath();top.arc(point.x,point.y+2,2.35,0,2*Math.PI);top.fill();}
  }
  if(!paper&&!$("roads").checked)return;
  labels.sort((a,b)=>b.rank-a.rank||b.points.length-a.points.length);
  for(const {points,k,name} of labels){
    if(seen.has(name))continue;
    const length=Math.min(175,Math.max(34,name.length*6));
    for(let i=0;i<points.length-1;i++){
      let j=i+1;
      while(j<points.length-1&&points[i].distanceTo(points[j])<length)j++;
      const a=points[i],b=points[j];if(a.distanceTo(b)<length*.77)continue;
      const angle=Math.atan((a.y-b.y)/(a.x-b.x));
      const done=label(L.point((a.x+b.x)/2,(a.y+b.y)/2),name,angle,`${k==="river"?"italic ": ""}${z<14?600:500} ${z>=16?12:11}px 'Segoe UI',sans-serif`,k==="river"?"#104d77":"#343f48",z>=16?7:18);
      if(done)break;
    }
  }
}
function jumpResults(){
  const q=$("placeQuery").value.trim(),norm=x=>x.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/ı/g,"i");
  const match=s=>norm(s).includes(norm(q));
  const target=$("jumpResults");target.replaceChildren();
  const add=(title,desc,action)=>{
    const b=document.createElement("button");
    b.innerHTML=`<b>${esc(title)}</b><span>${esc(desc)}</span>${icon("chevright")}`;
    b.onclick=()=>{$("jump").close();action();};target.append(b);
  };
  const centre=(lat,lon)=>{
    if(scene.active)focusScene(lat,lon,mobile()?2900:4800);
    else map.setView([lat,lon],15,{animate:false});
  };
  const pair=q.split(/[\s,]+/).map(Number);
  if(pair.length===2&&pair.every(Number.isFinite)){
    if(ctx.bounds[0][0]<=pair[0]&&pair[0]<=ctx.bounds[1][0]&&ctx.bounds[0][1]<=pair[1]&&pair[1]<=ctx.bounds[1][1]){
      add("Inspect coordinates",q,()=>{centre(...pair);pickLocation(L.latLng(...pair));});
    }else target.textContent="Enter coordinates near Karabük Province, latitude first.";
    return;
  }
  for(const f of ctx.towns.features){
    const [x,y]=f.geometry.coordinates;
    if(match(f.properties.place))add(f.properties.place,`${y.toFixed(4)}° N   ${x.toFixed(4)}° E`,()=>centre(y,x));
  }
  if(q)for(const p of state.rows.filter(p=>match(p.sample_id)).slice(0,10))add(p.sample_id,`${p.imar_durumu} · ${fmt(p.area_m2)} m²`,()=>pickListing(p));
  if(!target.childElementCount)target.textContent="No matching town or listing. Check the active filters.";
}
function bindDetail(){
  on("locate","click",()=>{$("placeQuery").value="";jumpResults();$("jump").showModal();$("placeQuery").focus();});
  on("placeQuery","input",jumpResults);
  on("placeQuery","keydown",e=>{if(e.key==="Enter"){e.preventDefault();e.stopPropagation();$("jumpResults").querySelector("button")?.click();}});
  on("closeJump","click",()=>$("jump").close());
  on("tint","input",()=>{detail.tint=+$("tint").value/100;syncTint();});
  on("autoTint","click",()=>{detail.tint=null;syncTint();});
  for(const id of ["places","streetMap","footprints","roads"])on(id,"change",()=>{scheduleDetail();if(scene.active)queueScene();});
  on("retryDetail","click",()=>scheduleDetail(0));
  map.on("movestart",()=>{detail.seq++;clearTimeout(detail.timer);detail.ctrl?.abort();});
  map.on("zoomstart",clearDetail);
  map.on("moveend",()=>{syncTint();scheduleDetail();});
  map.on("mouseout",()=>detailFocus());
  map.on("mousemove",e=>detailFocus(e.latlng));
}
