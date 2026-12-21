"use strict";
const $=id=>document.getElementById(id);
const hosted=document.body.dataset.hosted==="true";
if(hosted && window.self!==window.top)$("directSession").hidden=false;
const all=q=>Array.from(document.querySelectorAll(q));
const on=(id,event,fn)=>$(id).addEventListener(event,fn);
const fmt=(v,n=0)=>Number(v).toLocaleString("en-GB",{minimumFractionDigits:n,maximumFractionDigits:n});
const tl=v=>"₺"+fmt(v);
const pct=v=>(v>0?"+":"")+fmt(v,1)+"%";
const esc=x=>String(x??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
const icon=n=>`<svg class="ico" aria-hidden="true"><use href="/static/icons.svg#${n}"></use></svg>`;
const opt=(v,name=v)=>new Option(name,v);
const motion=!matchMedia("(prefers-reduced-motion: reduce)").matches;
const mobile=()=>matchMedia("(max-width:850px)").matches;
const state={tab:"listings",layer:"unit",limit:12,selection:null,zone:"Konut",group:"all",request:0,quoteId:0,markers:new Map(),selectedMarker:null};
let ctx,db,map,grid,layer,baseLayer,roads,places,pins,cloud,outline,currentQuote,toastTimer,pollTimer;
async function api(path,data){
  const options=data===undefined?{}:{method:"POST",headers:{"X-Atlas-Request":"local"}};
  if(data!==undefined){
    if(data instanceof FormData) options.body=data;
    else{options.headers["Content-Type"]="application/json";options.body=JSON.stringify(data);}
  }
  let resp;
  try{resp=await fetch("/api/"+path,options);}
  catch{throw Error("Local service unavailable. Check that the Parcel Atlas window is running.");}
  const value=await resp.json().catch(()=>({error:"Invalid server response."}));
  if(!resp.ok) throw Error(value.error||"The request failed.");
  return value;
}
function warn(node,msg){
  const item=$(node);
  item.hidden=!msg;item.textContent=msg||"";
}
function toast(msg){
  warn("mapStatus",msg);clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>warn("mapStatus",""),4800);
}
function showPage(name){
  for(const el of all(".page"))el.hidden=el.id!==name;
  for(const btn of all("[data-page]")){
    if(btn.dataset.page===name)btn.setAttribute("aria-current","page");
    else btn.removeAttribute("aria-current");
  }
  if(name==="explore")requestAnimationFrame(()=>{map.invalidateSize({pan:true,animate:false});drawFrame();if(state.rows)renderPins();scheduleDetail();});
  if(name==="update")refreshProgress();
  if(mobile())window.scrollTo(0,0);
  if(name!=="explore")$(name).scrollTop=0;
}
function setTab(name,scroll=false){
  state.tab=name;
  for(const btn of all("[data-tab]"))btn.setAttribute("aria-pressed",String(btn.dataset.tab===name));
  $("listings").hidden=name!=="listings";$("check").hidden=name!=="check";
  $("sideScroll").scrollTop=0;
  $("sideScroll").setAttribute("aria-label",name==="check"?"Price check and analysis":"Filters and results");
  if(state.rows)renderPins();
  if(name==="listings"&&state.selectedMarker){
    state.selectedMarker.remove();state.selectedMarker=null;detailFocus();queueScene();
  }
  if(name==="check"&&!scroll&&db&&("zone" in $("siteReadout").dataset)&&!$("siteReadout").hidden){
    const lat=+$("lat").value,lon=+$("lon").value;
    if($("siteReadout").dataset.zone!==state.zone)inspectSelected(lat,lon);
    pointOnMap(lat,lon);
  }
  if(scroll)focusCheck();
}
// Display geometry is separate from the 160 m UTM analysis grid.
const mapNames={unit:"Value · TL/m²",index:"Price index",support:"Coverage",lisa:"LISA",terrain:"Elevation",satellite:"Sentinel-2"};
const view={x:50,compare:false,split:null,compareId:0,hoverId:0,siteId:0,fit:true,grip:false,overlay:null,ready:false};
const getBox=el=>el.getBoundingClientRect();
const intersects=(a,b,g=4)=>a.left<b.right+g&&a.right>b.left-g&&a.top<b.bottom+g&&a.bottom>b.top-g;
const decimal=ll=>`${ll.lat.toFixed(4)}° N  ${ll.lng.toFixed(4)}° E`;
const isWideKey=() => getComputedStyle($("legend")).position==="absolute";
const smallSheet=()=>map.getSize().x<620||map.getSize().y<350;
function buildMap(){
  map=L.map("map",{attributionControl:false,zoomControl:false,preferCanvas:true,zoomSnap:.1,zoomDelta:1,minZoom:7,maxZoom:19,wheelPxPerZoomLevel:95,
    zoomAnimation:false,fadeAnimation:false,markerZoomAnimation:false,maxBounds:L.latLngBounds(ctx.bounds).pad(.72),maxBoundsViscosity:.8});
  for(const [name,depth] of [["neighbours",207],["imagery",225],["comparison",235],["detail",245],["highlight",248],["labels",520],["leaders",560]]){
    const pane=map.createPane(name);pane.style.zIndex=depth;pane.style.pointerEvents="none";
  }
  baseLayer=L.imageOverlay("/api/layer/neutral.png",ctx.bounds,{pane:"imagery",interactive:false,alt:""}).addTo(map);
  baseLayer.on("error",()=>toast("Neutral relief unavailable. Try reloading the workspace."));
  outline=L.geoJSON(ctx.border,{interactive:false,style:{fill:false,weight:1.45,color:"#193b46",opacity:.94}}).addTo(map);
  roads=L.geoJSON(ctx.context,{interactive:false,style:f=>({weight:f.properties.kind==="road"?1.4:1.75,
    color:f.properties.kind==="road"?"#fff3d2":"#3d91ce",opacity:.94})});
  places=L.layerGroup().addTo(map);addLabels(ctx.towns,false);
  cloud=L.layerGroup().addTo(map);pins=L.layerGroup().addTo(map);
  view.leaders=L.svg({pane:"leaders",padding:.2}).addTo(map);
  L.control.scale({imperial:false,maxWidth:106,position:"bottomright"}).addTo(map);
  map.on("click",e=>{if(db&&grid)pickLocation(e.latlng);});
  map.on("mousemove",e=>moveReadout(e.latlng));
  map.on("mouseout movestart",resetReadout);
  map.on("dragstart zoomstart",()=>{if(!view.fitting)view.fit=false;});
  map.on("move zoom",drawFrame);
  map.on("moveend",()=>{drawFrame();resetReadout();if(state.rows)renderPins();});
  fitMap();loadSurroundings();
  let lastWidth=0,lastHeight=0;
  new ResizeObserver(()=>{
    const current=getBox($("mapCanvas"));
    if($("explore").hidden||!current.width||!current.height||(lastWidth===current.width&&lastHeight===current.height))return;
    const changed=Math.abs(current.width-lastWidth)>110;
    lastWidth=current.width;lastHeight=current.height;
    // A redundant invalidateSize clears Leaflet's subpixel centre after a 3D switch.
    const size=map.getSize(),container=map.getContainer();
    if(size.x!==container.clientWidth||size.y!==container.clientHeight)map.invalidateSize({pan:true,animate:false});
    if(scene.active){queueScene();return;}
    if(view.fit||changed&&!state.selectedMarker)fitMap();
    else {drawFrame();if(state.rows)renderPins();scheduleDetail();}
  }).observe($("mapCanvas"));
}
function addLabels(collection,external){
  for(const f of collection.features){
    const [lng,lat]=f.geometry.coordinates,name=f.properties.place;
    const marker=L.divIcon({className:"place"+(external?" external":name==="Karabük"?" capital":""),iconSize:[0,0],iconAnchor:[0,0],html:`<span>${esc(name)}</span>`});
    L.marker([lat,lng],{icon:marker,interactive:false,keyboard:false,pane:"labels"}).addTo(places);
  }
}
async function loadSurroundings(){
  try{
    const geo=await api("cartography");
    const renderer=L.canvas({pane:"neighbours",padding:.12}).addTo(map);
    L.geoJSON(geo.contextLines,{pane:"neighbours",interactive:false,renderer,
      style:f=>f.properties.kind==="river"?{color:"#6e9fae",weight:1.15,opacity:.49}:{color:"#ac9276",weight:1.1,opacity:.36}
    }).addTo(map);
    addLabels(geo.surroundings,true);
    const xy=([x,y])=>[(x-25.5)*8.65+2,(42.4-y)*11+2];
    let d="";
    for(const f of geo.locator.features){
      const g=f.geometry;
      const polygons=g.type==="MultiPolygon"?g.coordinates:[g.coordinates];
      for(const poly of polygons)for(const ring of poly){
        d+="M"+ring.map(p=>xy(p).map(v=>v.toFixed(1)).join(" ")).join("L")+"Z";
      }
    }
    const c=outline.getBounds().getCenter(),[x,y]=xy([c.lng,c.lat]);
    $("locator").querySelector("svg").innerHTML=`<path d="${d}" fill="#bdcbc3" fill-rule="evenodd" stroke="#63817b" stroke-width="0.75"/>
      <path d="M${x} 0V${y+10}M${x-10} ${y}h20" stroke="#8f4024" stroke-width="1"/>
      <circle cx="${x}" cy="${y}" r="3.75" stroke="#fff" stroke-width="1.25" fill="#a13c21"/>`;
    $("locator").hidden=false;
    if(state.rows)renderPins();else arrangeLabels();
  }catch(e){toast("Regional context unavailable. Reload to restore the locator and surrounding roads.");}
}
function fitMap(){
  if(scene.active){resetScene();return;}
  view.fit=true;view.fitting=true;
  const size=map.getSize(),wide=isWideKey();
  const left=wide?Math.min(176,size.x*.17):size.x>600?57:16;
  map.fitBounds(outline.getBounds(),{paddingTopLeft:[left,size.y>480?34:18],
    paddingBottomRight:[smallSheet()?44:64,size.y>480?39:24],animate:false});
  view.fitting=false;drawFrame();resetReadout();
  if(state.rows)renderPins();
}
function drawFrame(){
  if(!map||!map.getZoom()||$("explore").hidden)return;
  if(scene.active){queueScene();return;}
  $("plus").disabled=map.getZoom()>=19;$("minus").disabled=map.getZoom()<=7;
  $("mapCanvas").classList.toggle("detail",map.getZoom()>=10.5);
  positionCurtain();
  if(!$("lines").checked){$("graticule").innerHTML="";return;}
  const w=map.getSize().x,h=map.getSize().y,ext=map.getBounds(),compact=w<590;
  const choose=(span,px)=>[1/6000,1/3000,1/1200,1/600,1/300,1/120,1/60,1/30,1/20,1/10,1/6,.25,.5,1,2,5].find(m=>m*px/span>=(compact?80:110))||5;
  const dx=choose(ext.getEast()-ext.getWest(),w),dy=choose(ext.getNorth()-ext.getSouth(),h);
  const tick=(v,dir,step)=>{
    const minutes=+(v*60%60).toFixed(step<1/600?2:step<1/60?1:0);
    const deg=Math.floor(v)+(minutes>=60?1:0);
    return `${deg}°${minutes>0&&minutes<60?String(minutes).padStart(2,"0")+"′":""}${dir}`;
  };
  let path="",ticks="",labels="";
  for(let i=Math.ceil(ext.getWest()/dx);i<=Math.floor(ext.getEast()/dx);i++){
    const lon=i*dx,x=map.latLngToContainerPoint([ext.getNorth(),lon]).x+.5;
    path+=`M${x} 0V${h}`;ticks+=`M${x} 0v5M${x} ${h}v-5`;
    if(x>30&&x<w-48)labels+=`<text x="${x}" y="16" text-anchor="middle">${tick(lon,"E",dx)}</text>`;
  }
  for(let j=Math.ceil(ext.getSouth()/dy);j<=Math.floor(ext.getNorth()/dy);j++){
    const lat=j*dy,y=map.latLngToContainerPoint([lat,ext.getWest()]).y+.5;
    path+=`M0 ${y}H${w}`;ticks+=`M0 ${y}h5M${w} ${y}h-5`;
    if(y>35&&y<h-36)labels+=`<text transform="translate(15 ${y}) rotate(-90)" text-anchor="middle">${tick(lat,"N",dy)}</text>`;
  }
  $("graticule").innerHTML=`<path class="lines" d="${path}"/><path class="ticks" d="${ticks}"/>${labels}`;
}
function resetMenu(){
  $("layerMenu").hidden=true;$("moreLayers").setAttribute("aria-expanded","false");
}
function loadOverlay(url,pane){
  return new Promise((resolve,reject)=>{
    const next=L.imageOverlay(url,ctx.bounds,{pane,opacity:0,interactive:false,alt:""});
    const cleanup=()=>{clearTimeout(timer);next.off("load",loaded);next.off("error",failed);};
    const loaded=()=>{cleanup();resolve(next);};
    const failed=()=>{cleanup();next.remove();reject(Error("Map image unavailable."));};
    const timer=setTimeout(failed,25000);
    next.once("load",loaded).once("error",failed).addTo(map);
  });
}

async function setLayer(name){
  if(!db)return;
  const focusMenu=$("layerMenu").contains(document.activeElement);
  state.layer=name;
  resetMenu();if(focusMenu)$("moreLayers").focus();
  const compareAgain=view.compare;
  stopComparison();
  for(const b of all("[data-layer]"))b.setAttribute("aria-pressed",String(b.dataset.layer===name));
  $("moreLayers").classList.toggle("chosen",["terrain","satellite"].includes(name));
  const key=++state.request;
  const args=new URLSearchParams({zone:state.zone,group:state.group,v:db.summary.version,rev:db.revision});
  const msg=`Preparing ${mapNames[name].toLowerCase()}…`;
  if(scene.busy)toPlan(false);
  clearDetail();view.ready=false;
  $("mapLoading").textContent=msg;$("mapLoading").hidden=false;
  $("mapFailure").hidden=true;$("compare").disabled=true;
  $("mapCanvas").setAttribute("aria-busy","true");
  if(layer){layer.remove();layer=null;}
  $("legend").innerHTML=`<span class="loading-key">${msg}</span>`;
  pins.clearLayers();cloud.clearLayers();
  try{
    const descriptor=await api("grid?"+args);
    if(state.request!==key)return;
    grid=descriptor;
    renderRows();
    const next=name==="lisa"?null:await loadOverlay(`/api/layer/${name}.png?${args}`,"imagery");
    if(state.request!==key){next?.remove();return;}
    layer=next;
    if(layer)layer.setOpacity(1);
    if(scene.active){
      try{const codes=await classGrid();if(state.request!==key)return;scene.renderer.updateGrid(codes);}
      catch{failScene("3D grid unavailable. Continue with the 2D map.");}
    }
    view.ready=true;$("compare").disabled=scene.active;
    syncTint();scheduleDetail();
    renderLegend();plotPoints();resetReadout();
    if(compareAgain)startComparison();
  }catch(e){
    if(key!==state.request)return;
    if(scene.active)toPlan(false);
    $("mapFailure").hidden=false;$("layerError").textContent=e.message;
    $("legend").innerHTML='<b>Layer unavailable</b><span>Showing the reference background.</span>';
    if(!grid||grid.profile.imar_durumu!==state.zone){
      grid=null;state.rows=[];$("results").replaceChildren();$("resultCount").textContent="Results unavailable";
      $("loadMore").hidden=true;
    }
  }finally{
    if(key===state.request){$("mapLoading").hidden=true;$("mapCanvas").setAttribute("aria-busy","false");}
  }
}
const lisaNames={HH:"High–high",LL:"Low–low",HL:"High–low",LH:"Low–high",NS:"Not significant"};
const rangeLabel=(cuts,i)=>i===0?"< "+cuts[0]:i===cuts.length?"≥ "+cuts.at(-1):cuts[i-1]+"–<"+cuts[i];
const classOn=i=>state.group==="all"||(state.group==="low"?i<2:state.group==="middle"?i>=2&&i<4:i>=4);
const profileText=()=>`${grid.profile.imar_durumu} · ${fmt(grid.profile.area_m2)} m² · Emsal ${fmt(grid.profile.emsal,1)}`;
const filterNames={all:"All cells",low:"Index below 90",middle:"Index 90 to <115",high:"Index 115 or more"};
function renderLegend(){
  if(!view.ready||!grid)return;
  const k=state.layer,filtered=state.group!=="all";
  let title="",meta="",body="",desc="",foot="";
  function ramp(palette,cuts,counts=null){
    const max=counts?Math.max(...counts):0;
    const active=i=>!counts||classOn(i);
    const rows=palette.map((color,i)=>{
      const label=esc(rangeLabel(cuts,i));
      const bar=counts?`<span class="meter"><i style="width:${100*counts[i]/max}%;background:${color}"></i></span><span>${fmt(100*counts[i]/grid.size,1)}%</span>`:"";
      return `<li class="${active(i)?"":"masked"}" title="${label}${counts?" · "+fmt(counts[i])+" cells":""}"><i style="background:${color}"></i><span>${label}</span>${bar}</li>`;
    }).reverse().join("");
    return `<ul class="scale-list ${counts?"":"no-counts"}">${rows}</ul>
      <div class="scale-strip" aria-hidden="true">
      <div class="scale-bars">${palette.map((c,i)=>`<i class="${active(i)?"":"masked"}" style="background:${c}"></i>`).join("")}</div>
      <div class="scale-ticks">${cuts.map((v,i)=>`<span style="left:${(i+1)*100/palette.length}%">${v}</span>`).join("")}</div></div>`;
  }
  const items=(entries)=>`<ul class="classes">${entries.map(([c,s,n])=>`<li><i style="background:${c}"></i><span>${s}</span><b>${fmt(n)}</b></li>`).join("")}</ul>`;
  if(k==="index"||k==="unit"){
    const unit=k==="unit";
    title=unit?"Estimated TL/m²":"Land price index";
    meta=unit?`Median ${fmt(grid.median)}`:"Median = 100";
    body=ramp(ctx.palette,ctx.cuts.map(c=>unit?fmt(c*grid.median/100):fmt(c)),grid.counts);
    desc=profileText()+` · ${db.summary.grid.step} m`;
    foot=filtered?filterNames[state.group]+" · shares of all cells":`${fmt(grid.size)} cells`+(unit?" · rounded breaks":" · all classes");
  }else if(k==="support"){
    title="Prediction coverage";meta=fmt(grid.limited_pct,1)+"% flagged";
    body=items([[ctx.support[0],"Within checks",grid.size-grid.limited_n],[ctx.support[1],"Limited support",grid.limited_n]]);
    desc=profileText()+` · ${db.summary.grid.step} m`;
    foot="Counts cover the full grid."+(filtered?" "+filterNames[state.group]+" shown.":"");
  }else if(k==="lisa"){
    title="Local price clusters";meta="FDR q ≤ 0.05";
    const groups=state.rows.reduce((d,p)=>{d[p.lisa]=(d[p.lisa]||0)+1;return d;},{});
    body=items(Object.keys(lisaNames).map(s=>[ctx.lisa[s],lisaNames[s],groups[s]||0]));
    desc="Asking TL/m² · 8 nearest neighbours";foot="Matching points · full-sample tests";
  }else if(k==="terrain"){
    title="Elevation";meta="Metres";
    body=ramp(ctx.relief,ctx.elevCuts.map(c=>fmt(c)));
    desc="GLO-30 DSM · resampled to 80 m";foot="Shaded relief · northwest light";
  }else{
    title="Sentinel-2A";meta="9 Sep 2026";
    desc="RGB · 40 m overview / 10 m detail";foot=ctx.sources.sentinel_source;
  }
  $("legend").dataset.view=k;
  $("legend").innerHTML=`<div class="key-head"><b>${title}</b><span>${meta}</span></div>${body}<div class="key-stats">${esc(foot)}</div>
    <div class="key-desc">${esc(desc)}</div>${filtered&&["unit","index","support"].includes(k)?`<div class="key-mask">${esc(filterNames[state.group])}</div>`:""}`;
}
function positionCurtain(){
  if(!view.split||!view.compare)return;
  const rect=getBox($("mapCanvas")),img=view.split.getElement(),area=getBox(img);
  if(!area.width)return;
  const left=(rect.left+rect.width*view.x/100-area.left)/area.width*100;
  img.style.clipPath=`inset(0 0 0 ${Math.min(100,Math.max(0,left))}%)`;
  $("splitBar").style.left=view.x+"%";
  const corner=isWideKey()?getBox($("legend")).top-rect.top-34:rect.height;
  $("handle").style.top=Math.max(75,Math.min(rect.height*.43,corner))+"px";
  detailClip();
  $("handle").setAttribute("aria-valuenow",view.x);
  $("handle").setAttribute("aria-valuetext",`${mapNames[state.layer]} ${view.x} percent, ${$("rightName").textContent} ${100-view.x} percent`);
}
function setSplit(x){
  view.x=Math.max(10,Math.min(90,Math.round(x)));positionCurtain();
}
async function startComparison(){
  if(!view.ready||view.compare||scene.active)return;
  const companion=state.layer==="satellite"?"terrain":"satellite";
  const id=++view.compareId;
  view.compare=true;
  $("compare").setAttribute("aria-pressed","true");
  $("compare").setAttribute("aria-label","Close map comparison");
  $("compare").title="Close map comparison";
  $("mapLoading").textContent="Preparing comparison…";$("mapLoading").hidden=false;
  try{
    const overlay=await loadOverlay("/api/layer/"+companion+".png","comparison");
    if(!view.compare||id!==view.compareId){overlay.remove();return;}
    view.split=overlay;$("curtain").hidden=false;$("mapCanvas").classList.add("comparing");
    $("leftName").textContent=mapNames[state.layer];
    $("rightName").textContent=companion==="satellite"?"Sentinel-2 · 9 Sep 2026":"Elevation · m";
    setSplit(view.x);overlay.setOpacity(1);
    renderPins();scheduleDetail(0);$("mapLoading").hidden=true;
    if(document.activeElement===$("compare"))$("handle").focus({preventScroll:true});
  }catch(e){
    if(id!==view.compareId)return;
    stopComparison();toast("Comparison unavailable. Select Compare to retry.");
  }
}
function stopComparison(){
  view.compare=false;view.compareId++;view.grip=false;
  if(view.split)view.split.remove();
  view.split=null;$("curtain").hidden=true;$("mapCanvas").classList.remove("comparing");
  $("compare").setAttribute("aria-pressed","false");
  $("compare").setAttribute("aria-label","Compare map with satellite or terrain");
  $("compare").title="Compare with satellite or relief";
  $("mapLoading").hidden=true;
  if(view.ready){renderPins();scheduleDetail(0);}
}
function bindCompare(){
  on("compare","click",()=>view.compare?stopComparison():startComparison());
  const handle=$("handle");
  const update=e=>{
    const box=getBox($("mapCanvas"));
    setSplit(100*(e.clientX-box.left)/box.width);
  };
  handle.addEventListener("pointerdown",e=>{handle.setPointerCapture(e.pointerId);view.grip=true;update(e);});
  handle.addEventListener("pointermove",e=>{if(view.grip&&handle.hasPointerCapture(e.pointerId))update(e);});
  handle.addEventListener("lostpointercapture",()=>{view.grip=false;arrangeLabels();});
  handle.addEventListener("keydown",e=>{
    const key={ArrowLeft:-5,ArrowRight:5,ArrowDown:-5,ArrowUp:5,Home:10-view.x,End:90-view.x,PageUp:20,PageDown:-20}[e.key];
    if(key!==undefined){e.preventDefault();setSplit(view.x+key);arrangeLabels();}
  });
  document.addEventListener("keydown",e=>{
    if(!e.defaultPrevented&&e.key==="Escape"&&view.compare&&!$("explore").hidden&&!document.querySelector("dialog[open]")&&$("layerMenu").hidden){
      stopComparison();$("compare").focus();
    }
  });
}

function markerIcon(rank,active=false){
  const size=active?38:smallSheet()?31:34;
  return L.divIcon({className:active?"selectedPin":"rankPin",iconSize:[size,size],iconAnchor:[size/2,size/2],
    html:active?icon("target"):`<span>${rank}</span>`});
}
function mapObstacles(){
  return all("#legend,#locator,.map-actions,#mapSource,.leaflet-control-scale,#splitNames,#handle,#zoomKey").filter(el=>el.offsetWidth).map(getBox);
}
function arrangeLabels(){
  if(!map.hasLayer(places)||$("explore").hidden)return;
  const box=getBox($("mapCanvas"));
  const blocked=mapObstacles().concat(all(".rankPin,.selectedPin").map(getBox));
  const priority=m=>{const c=m.getElement().classList;return c.contains("capital")?0:c.contains("external")?2:1;};
  const members=places.getLayers().sort((a,b)=>priority(a)-priority(b));
  for(const marker of members){
    const outer=marker.getElement(),el=outer.firstElementChild,pt=getBox(outer);
    outer.style.visibility="hidden";
    const external=outer.classList.contains("external");
    if(pt.left<box.left+16||pt.right>box.right-12||pt.top<box.top+20||pt.bottom>box.bottom-14||external&&smallSheet())continue;
    if(blocked.some(b=>intersects(pt,b,3)))continue;
    const w=el.offsetWidth,h=el.offsetHeight;
    const candidates=[[-w/2,10],[10,-h/2],[-10-w,-h/2],[-w/2,-h-10],[9,8],[-w-9,8],[9,-h-8],[-9-w,-h-8]];
    for(const [dx,dy] of candidates){
      const rect={left:pt.left+dx,right:pt.left+dx+w,top:pt.top+dy,bottom:pt.top+dy+h};
      if(rect.left<box.left+16||rect.top<box.top+18||rect.right>box.right-6||rect.bottom>box.bottom-3||blocked.some(b=>intersects(rect,b,external?9:3)))continue;
      el.style.left=dx+"px";el.style.top=dy+"px";outer.style.visibility="visible";blocked.push(rect);blocked.push(pt);break;
    }
  }
}
function renderPins(){
  if(scene.active){queueScene();return;}
  pins.clearLayers();state.markers.clear();
  requestAnimationFrame(arrangeLabels);
  if(!state.rows||!view.ready||$("explore").hidden||!$("showPins").checked||state.layer==="lisa"||view.compare||state.tab==="check")return;
  const box=getBox($("mapCanvas")),blocked=mapObstacles(),accepted=[];
  const maxPins=smallSheet()?4:7;
  const towns=map.hasLayer(places)?ctx.towns.features.map(f=>map.latLngToContainerPoint([...f.geometry.coordinates].reverse())):[];
  const labelZones=towns.map((t,i)=>{
    const w=places.getLayers()[i].getElement().firstElementChild.offsetWidth;
    const right=ctx.towns.features[i].properties.place==="Safranbolu";
    return {left:t.x+(right?8:-w/2),right:t.x+(right?8+w:w/2),top:t.y+(right?-11:7),bottom:t.y+(right?11:26)};
  });
  const candidates=state.rows.slice(0,map.getZoom()>=11?state.rows.length:Math.max(12,state.limit)).map((p,i)=>{
    const anchor=L.latLng(p.latitude,p.longitude);
    return {p,rank:i+1,anchor,pt:map.latLngToContainerPoint(anchor)};
  }).filter(({pt})=>pt.x>=4&&pt.y>=5&&pt.x<box.width-5&&pt.y<box.height-5);
  for(const {p,rank,anchor,pt} of candidates){
    let dest=null,penalty=Infinity;
    const others=candidates.slice(0,maxPins).filter(q=>q.p!==p);
    // Reserve visible stems for coincident observations. The line begins at the true point.
    for(const radius of smallSheet()?[21,32,46,60,76]:[25,37,52,68,83,100]){
      for(const angle of [-60,-120,60,120,-30,-150,30,150,0,180,90,-90]){
        const rad=angle*Math.PI/180;
        const q=L.point(Math.round(pt.x+radius*Math.cos(rad)),Math.round(pt.y+radius*Math.sin(rad)));
        const rect={left:box.left+q.x-17,top:box.top+q.y-17,right:box.left+q.x+17,bottom:box.top+q.y+17};
        if(q.x<32||q.x>box.width-22||q.y<34||q.y>box.height-20||blocked.some(r=>intersects(rect,r,4))||accepted.some(a=>Math.max(Math.abs(q.x-a.x),Math.abs(q.y-a.y))<(smallSheet()?35:39)))continue;
        let cost=radius+Math.abs(angle+60)/180;
        for(const city of towns)if(city.distanceTo(q)<24)cost+=90;
        for(const region of labelZones)if(intersects(region,{left:q.x-16,right:q.x+16,top:q.y-16,bottom:q.y+16},4))cost+=54;
        for(const other of others)if(other.pt.distanceTo(q)<21)cost+=48;
        for(const a of accepted)if(L.LineUtil.pointToSegmentDistance(a,pt,q)<18)cost+=115;
        if(cost<penalty){penalty=cost;dest=q;}
      }
    }
    if(!dest)continue;
    const loc=map.containerPointToLatLng(dest);
    const opts={renderer:view.leaders,pane:"leaders",interactive:false};
    L.polyline([anchor,loc],{...opts,weight:3.8,color:"#fffff3"}).addTo(pins);
    L.polyline([anchor,loc],{...opts,weight:1.8,color:"#142f3e"}).addTo(pins);
    L.circleMarker(anchor,{...opts,radius:3.3,weight:1.5,color:"#fff",fillColor:"#112e3b",fillOpacity:1}).addTo(pins);
    const marker=L.marker(loc,{icon:markerIcon(rank),title:`Rank ${rank}, ${p.sample_id}, ${tl(p.fiyat_tl)}`,riseOnHover:true,autoPanOnFocus:false});
    marker.bindTooltip(`${esc(p.imar_durumu)} · ${fmt(p.area_m2)} m² · ${tl(p.fiyat_tl)}`,{offset:[0,-14],direction:"top"});
    marker.on("click",()=>pickListing(p));
    marker.addTo(pins);state.markers.set(p.sample_id,marker);
    const elm=marker.getElement();
    elm.setAttribute("aria-label",marker.options.title);
    elm.addEventListener("keydown",e=>{
      if(e.key==="Enter"||e.key===" "){
        e.preventDefault();e.stopPropagation();
        if(!e.repeat)pickListing(p);
      }
    });
    const row=document.querySelector(`[data-row="${rank-1}"]`);
    for(const evt of ["mouseenter","focus","mouseleave","blur"])elm.addEventListener(evt,()=>row?.classList.toggle("linked",["mouseenter","focus"].includes(evt)));
    accepted.push(dest);if(accepted.length===maxPins)break;
  }
}
function plotPoints(){
  cloud.clearLayers();
  if(!view.ready||!state.rows)return;
  const lisa=state.layer==="lisa";
  if($("allPoints").checked||lisa){
    const ordered=[...state.rows].sort((a,b)=>Number(a.lisa!=="NS")-Number(b.lisa!=="NS"));
    for(const p of ordered){
      const strong=lisa&&p.lisa!=="NS";
      const point=L.circleMarker([p.latitude,p.longitude],{radius:strong?5:3.5,weight:strong?1.35:.85,color:"#fff",
        fillColor:lisa?ctx.lisa[p.lisa]:"#112e3b",fillOpacity:strong?.98:.79});
      point.on("click",e=>{L.DomEvent.stopPropagation(e);pickListing(p);});
      point.options.bubblingMouseEvents=false;
      point.bindTooltip(`${p.sample_id} · ${fmt(p.unit_tl_m2)} TL/m²${lisa?" · "+p.lisa+" · q "+fmt(p.local_q,3):""}`);
      point.addTo(cloud);
    }
  }
  renderPins();
}

function visibleRows(){
  const budget=$("budget").value?+$("budget").value:Infinity;
  const lo=+$("minArea").value;const hi=$("maxArea").value?+$("maxArea").value:Infinity;
  const z=$("zone").value,group=state.group;
  return db.points.filter(p=>{
    const v=p.oof_tl_m2/grid.median*100;
    return (!z||z===p.imar_durumu)&&p.fiyat_tl<=budget&&p.area_m2>=lo&&p.area_m2<=hi&&
        (group==="all"||(group==="low"&&v<90)||(group==="middle"&&v>=90&&v<115)||(group==="high"&&v>=115));
  }).sort((a,b)=>({
    score:b.preference-a.preference,low:a.fiyat_tl-b.fiyat_tl,area:b.area_m2-a.area_m2,discount:a.gap_pct-b.gap_pct
  })[$("sort").value]||a.sample_id.localeCompare(b.sample_id));
}
function renderRows(){
  if(!grid)return;
  const rows=visibleRows();state.rows=rows;
  const chosen=all("#filters input,#filters select").filter(e=>e.value&&e.value!=="all").length;
  $("toggleFilters").querySelector("span").textContent="Filters"+(chosen?" · "+chosen:"");
  $("resultCount").textContent=fmt(rows.length)+(rows.length===1?" match":" matches");
  $("rowGuide").hidden=!rows.length;
  const reversed=$("maxArea").value&&+$("minArea").value>+$("maxArea").value;
  $("results").innerHTML=rows.length?rows.slice(0,state.limit).map((p,r)=>`<button class="list-row" data-row="${r}">
    <span class="rank">${r+1}</span>
    <span class="list-info"><b>${tl(p.fiyat_tl)}</b><span>${fmt(p.area_m2)} m² · ${esc(p.imar_durumu)}</span><span class="row-id">${esc(p.sample_id)} <i></i> ${fmt(p.unit_tl_m2)} TL/m²</span></span>
    <span class="row-right ${p.verdict}"><b>${pct(p.gap_pct)}</b><span>${p.verdict}</span>${state.layer==="lisa"?`<small>${lisaNames[p.lisa]} · q ${fmt(p.local_q,3)}</small>`:""}</span>
    ${icon("chevright")}</button>`).join(""):`<div class="empty"><h3>${reversed?"Minimum area exceeds maximum.":"No matching listings"}</h3>
      <p>${reversed?"Correct the area range to see results.":"Widen the budget or change the area, zone or index."}</p>
      <button id="resetEmpty" class="secondary">Reset filters</button></div>`;
  if(!rows.length)on("resetEmpty","click",()=>{$("clear").click();$("clear").focus();});
  $("loadMore").hidden=rows.length<=state.limit;
  for(const btn of all(".list-row")){
    const p=rows[+btn.dataset.row];
    btn.onclick=()=>pickListing(p);
    const highlight=on=>state.markers.get(p.sample_id)?.getElement()?.classList.toggle("hot",on);
    btn.onmouseenter=()=>highlight(true);btn.onmouseleave=()=>highlight(false);
    btn.onfocus=()=>highlight(true);btn.onblur=()=>highlight(false);
  }
  if(state.layer==="lisa")renderLegend();
  plotPoints();
}
function applyFilters(){
  const zone=$("zone").value||"Konut",group=$("valueClass").value;
  state.limit=12;
  if(!grid||zone!==state.zone||group!==state.group){state.zone=zone;state.group=group;setLayer(state.layer);}
  else renderRows();
}
function pointOnMap(lat,lon){
  queueScene();
  if(state.selectedMarker)state.selectedMarker.remove();
  state.selectedMarker=L.marker([lat,lon],{icon:markerIcon("✦",true),interactive:false,keyboard:false,zIndexOffset:1000}).addTo(map);detailFocus();
}
function pickListing(p){
  state.selection=p;
  $("selectionTag").textContent=p.sample_id+"  /  "+p.ilan_tarihi;
  $("checkTitle").textContent=fmt(p.area_m2)+" m² · "+p.imar_durumu;
  $("listingCard").hidden=false;
  $("listingCard").innerHTML=`<span class="eyebrow">Held-out price check</span>
    <div class="headline">${fmt(p.oof_tl_m2)} TL/m²</div>
    <div class="pricepair"><span>${tl(p.oof_tl_m2*p.area_m2)} estimated</span><span class="tag ${p.verdict}">${p.verdict} ${pct(p.gap_pct)}</span></div>
    <p class="muted">Asking ${tl(p.fiyat_tl)}. This estimate excludes fold ${p.fold}, including this parcel. Fair means within ±15%.</p>
    <details class="ranking"><summary>Parcel evidence</summary><p>Main road ${fmt(p.road_m)} m · School ${fmt(p.school_m)} m · Hospital ${fmt(p.hospital_m)} m · Slope ${fmt(p.slope_deg,1)}°</p>
    <p>Preference score ${fmt(p.preference,1)}/100. Global rank ${p.rank_lo}–${p.rank_hi} in the central 90% of weight trials. Local price cluster ${p.lisa} (q = ${fmt(p.local_q,3)}).</p>
    <p>Title ${esc(p.tapu_durumu)} · Emsal ${p.emsal??"unknown"} · Height ${p.gabari_m??"unknown"} m.</p></details>`;
  $("checkHelp").textContent="Edit the inputs to run a separate scenario with the full model. Missing planning limits use editable profile defaults.";
  $("lat").value=p.latitude;$("lon").value=p.longitude;$("area").value=p.area_m2;$("ask").value=p.fiyat_tl;
  $("qZone").value=p.imar_durumu;$("deed").value=p.tapu_durumu;$("emsal").value=p.emsal??1;$("gabari").value=p.gabari_m??9.5;
  clearQuote();
  setTab("check",true);pointOnMap(p.latitude,p.longitude);
  inspectSelected(p.latitude,p.longitude);
  if(scene.active)focusScene(p.latitude,p.longitude,Math.min(scene.camera.span,5400));
  else map.setView([p.latitude,p.longitude],Math.max(map.getZoom(),14.5),{animate:false});
}
function pickLocation(loc){
  state.selection=null;
  $("selectionTag").textContent="Map location";$("checkTitle").textContent="Price check";
  $("listingCard").hidden=true;
  $("checkHelp").textContent="Estimate for the selected point. Adjust the parcel assumptions and enter an asking price to test it.";
  $("lat").value=loc.lat.toFixed(7);$("lon").value=loc.lng.toFixed(7);$("ask").value="";
  $("qZone").value=state.zone;$("area").value=500;$("deed").value=ctx.default.tapu_durumu;
  $("emsal").value=1;$("gabari").value=9.5;
  clearQuote();setTab("check",true);estimate(false,false);
}
function clearQuote(){
  state.quoteId++;currentQuote=null;
  forgetProbe();
  $("quoteOutput").hidden=true;$("scenarioPanel").hidden=true;
  $("scenarioResult").innerHTML="";warn("checkError","");
}
function barRows(items,signed=false){
  const max=Math.max(...items.map(x=>Math.abs(x[1])),.01);
  return items.map(([name,value])=>`<div class="barline"><span>${esc(name)}</span><i><span class="${value<0?"negative":""}" style="width:${100*Math.abs(value)/max}%"></span></i><b>${signed&&value>0?"+":""}${fmt(value,1)}</b></div>`).join("");
}
function pinTest(r){
  const rings=r.position.rings;
  const n=rings.reduce((v,x)=>v+x.used,0);
  const changed=rings.reduce((v,x)=>v+(x.changed||0),0);
  const note=r.verdict ? (changed ? `The price label changes at ${changed} of ${n} nearby points. Verify the pin.` :
    `The price label holds at all ${n} nearby points.`) : "How much does pin placement matter?";
  if(!n)return '<p class="gridnote">No nearby test points fall inside the province.</p>';
  return `<details class="pin-test" id="pinTest">
    <summary>Pin sensitivity · ${note}</summary>
    <p>Move the pin in eight directions at each distance. Keep the parcel and any asking price fixed. Each row uses the full model and local layers.</p>
    <table><thead><tr><th>Offset</th><th>TL/m² range</th><th>${r.verdict?"Label changes":"Max. shift"}</th></tr></thead>
    <tbody>${rings.map(t=>`<tr><th scope="row">${t.radius_m} m</th><td>${!t.used?"Outside":fmt(t.low)===fmt(t.high)?fmt(t.low):fmt(t.low)+"–"+fmt(t.high)}</td>
      <td>${!t.used?"—":r.verdict?t.changed+" of "+t.used:fmt(t.max_change_pct,1)+"%"}</td></tr>`).join("")}</tbody></table>
    <p>${n<24?(24-n)+" points outside the province omitted. ":""}${r.position.corrected_centre?"The centre uses a point correction. Nearby estimates use the stored layers. ":""}These offsets test sensitivity. They do not measure GPS accuracy.</p></details>`;
}
async function estimate(scenario=false,jump=true){
  const id=++state.quoteId;
  const data={latitude:$("lat").value,longitude:$("lon").value,area_m2:$("area").value,
    imar_durumu:$("qZone").value,fiyat_tl:$("ask").value,emsal:$("emsal").value,gabari_m:$("gabari").value,tapu_durumu:$("deed").value};
  if(scenario)data.new_emsal=$("newEmsal").value;
  warn("checkError","");
  try{
    const r=await api("value",data);
    if(state.quoteId!==id)return;
    currentQuote={data,r};
    pointOnMap(r.location.latitude,r.location.longitude);
    const target=[r.location.latitude,r.location.longitude];
    if(scene.active){
      const p=projectSite(...target);
      if(!scene.renderer.project(p.x,p.y))focusScene(...target,4800);
    }else if(!map.getBounds().pad(-.03).contains(target))map.setView(target,Math.max(14,map.getZoom()),{animate:false});
    inspectSelected(r.location.latitude,r.location.longitude);
    if(!scene.active&&!map.getBounds().contains([r.location.latitude,r.location.longitude]))map.panTo([r.location.latitude,r.location.longitude],{animate:motion});
    const result=$("quoteOutput");result.hidden=false;
    result.innerHTML=`<span class="eyebrow">Full model · ${esc(db.summary.version)}</span>
      <div class="headline">${fmt(r.unit)} TL/m²</div>
      <div class="pricepair"><b>${tl(r.total)} total</b>${r.verdict?`<span class="tag ${r.verdict}">${r.verdict} ${pct(r.gap_pct)}</span>`:""}</div>
      <p class="gridnote">Fair range ±15% &nbsp; ${tl(.85*r.total)} – ${tl(1.15*r.total)}</p>
      ${r.nearest_m<.5?'<p class="gridnote">This point was seen in training. For an independent comparison, use the listing’s held-out check.</p>':""}
      <p class="gridnote">Nearest sample ${fmt(r.nearest_m)} m · Nested validation · 90th percentile of absolute errors ${fmt(db.summary.abs_error_p90)} TL/m². This is not a parcel-specific interval.</p>
      ${r.flags.length?`<ul class="cautions">${r.flags.map(f=>`<li>${esc(f)}</li>`).join("")}</ul>`:""}
      <details><summary>Inspect local features</summary><table><tbody>${Object.entries(ctx.names).filter(([k])=>k in r.location).map(([k,label])=>`<tr><td>${esc(label)}</td><td>${fmt(r.location[k],k.endsWith("_m")?0:3)}${k.endsWith("_m")?" m":k==="slope_deg"?"°":""}</td></tr>`).join("")}</tbody></table>
      <span class="mono">UTM 36N &nbsp; ${fmt(r.location.x,1)}, ${fmt(r.location.y,1)}</span></details>`;
    result.insertAdjacentHTML("beforeend",pinTest(r));
    $("scenarioPanel").hidden=false;
    if(!scenario){
      $("newEmsal").value=+data.emsal===1.5?"2":"1.5";$("scenarioResult").innerHTML="";
    }else{
      const a=r.scenario;
      $("scenarioResult").innerHTML=`<div class="pricepair"><b>${fmt(a.unit)} TL/m²</b><strong>${pct(a.delta_pct)}</strong></div>
        <p>At emsal ${a.emsal}, the total changes by ${tl(a.delta*data.area_m2)}. All other inputs stay fixed.</p>
        <p class="gridnote">${a.outside?"Emsal is outside training support. ":""}A model scenario does not establish planning permission or causal impact.</p>`;
    }
    $("effectPanel").innerHTML=`<h2>What moved the estimate?</h2><p class="muted">TreeSHAP assigns a contribution in TL/m² to each feature, relative to a model baseline of ${fmt(r.base,1)} TL/m².</p>
      ${barRows(r.effects.slice(0,6).map(e=>[e.name,e.tl]),true)}
      <details class="ranking"><summary>See every contribution</summary>${barRows(r.effects.slice(6).map(e=>[e.name,e.tl]),true)}</details>`;
    if(jump)focusResult(scenario?$("scenarioResult"):result);
    else{
      $("checkHelp").textContent=`${fmt(r.unit)} TL/m² at the selected point · ${tl(r.total)} for 500 m². Review assumptions below.`;
      if(r.flags.length)$("checkHelp").textContent+=" Coverage warning below.";
    }
  }catch(e){
    if(state.quoteId!==id)return;
    clearQuote();warn("checkError",e.message);toast(e.message);
    if(state.selectedMarker){state.selectedMarker.remove();state.selectedMarker=null;detailFocus();queueScene();}
  }
}
function downloadQuote(){
  if(!currentQuote)return;
  const json=JSON.stringify({version:db.summary.version,date:db.summary.created_utc,mode:db.summary.mode,
    notice:"Guidance only. No official appraisal.",...currentQuote},null,2);
  const url=URL.createObjectURL(new Blob([json],{type:"application/json"}));
  let a=document.createElement("a");a.href=url;a.download="parcel_"+db.summary.mode+"_"+db.summary.version+".json";a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}
const best=s=>s.comparison.find(r=>r.model===s.winner);
// Both readouts use persisted cells. A price check evaluates the chosen point separately.
const readCell=(lat,lng,zone)=>api("probe?"+new URLSearchParams({zone}),{latitude:lat,longitude:lng});
function resetReadout(){
  clearTimeout(view.timer);view.hoverId++;
  if(!map?.getZoom())return;
  $("coordinates").textContent=decimal(map.getCenter());
  $("coordinates").title="Map centre · WGS84 latitude, longitude";
  $("inspection").classList.remove("caution");
  $("coverageLink").textContent=grid?fmt(grid.limited_pct,1)+"% flagged":"";
  $("coverageLink").hidden=!grid;
  $("coverageLink").setAttribute("aria-label",grid?fmt(grid.limited_pct,1)+"% flagged. Show coverage for the reference grid.":"Show coverage");
  $("inspection").textContent=grid?(map.getSize().x<620?"Select a point":"Select a point to inspect"):"Preparing the local grid…";
  $("inspection").title=$("inspection").textContent;
}
function moveReadout(ll){
  if(!view.ready||mobile()||view.grip)return;
  const id=++view.hoverId;
  clearTimeout(view.timer);
  $("coordinates").textContent=decimal(ll);$("coordinates").title="Pointer · WGS84 latitude, longitude";
  $("inspection").classList.remove("caution");$("inspection").textContent="Reading grid…";
  view.timer=setTimeout(async()=>{
    try{
      const r=await readCell(ll.lat,ll.lng,state.zone);
      if(id!==view.hoverId||r.version!==db.summary.version)return;
      const label=r.status==="outside"?"Outside the study area":r.status==="edge"?"Edge fragment · no grid centre":
        `${fmt(r.unit)} TL/m² · Index ${fmt(r.index,1)} · ${r.limited?r.reasons.join(", "):"within checks"}`;
      $("inspection").textContent=label;$("inspection").title=label;
      $("inspection").classList.toggle("caution",!!r.limited);
    }catch{if(id===view.hoverId)$("inspection").textContent="Cell unavailable · move to retry";}
  },145);
}
function forgetProbe(){view.siteId++;$("siteReadout").hidden=true;$("siteReadout").replaceChildren();}
async function inspectSelected(lat,lon){
  const id=++view.siteId,zone=state.zone;
  const area=$("siteReadout");
  area.hidden=false;area.textContent="Reading the reference grid…";
  try{
    const r=await readCell(lat,lon,zone);
    if(id!==view.siteId)return;
    if(r.version!==db.summary.version||zone!==state.zone){forgetProbe();return;}
    if(r.status!=="cell"){
      area.textContent=r.status==="outside"?"Outside the study area.":"Edge fragment. No grid centre represents this location.";return;
    }
    area.dataset.zone=zone;
    area.innerHTML=`<details class="${r.limited?"warning":""}"><summary>Reference grid · ${fmt(r.unit)} TL/m² · ${r.limited?"Caution":"Within checks"}</summary>
      <p>${r.limited?"Flagged for "+esc(r.reasons.join(", "))+".":"This cell passes the four coverage checks."} Nearest sample ${fmt(r.nearest_m)} m from its centre.</p>
      <p>Index ${fmt(r.index,1)} on a ${db.summary.grid.step} m grid. The map evaluates ${esc(profileText())} at the cell centre. Parcel checks use the selected coordinates and their own attributes.</p>
      <p>GLO-30 elevation ${fmt(r.elevation_m)} m · Slope ${fmt(r.slope_deg,1)}° · NDVI ${fmt(r.ndvi,3)}.</p>
      <p class="mono">Cell centre ${r.centre[0].toFixed(5)}° N, ${r.centre[1].toFixed(5)}° E<br>Pin (UTM 36N) ${fmt(r.x,1)} m E, ${fmt(r.y,1)} m N</p></details>`;
  }catch{if(id===view.siteId)area.textContent="Grid cell unavailable. Select the point again to retry.";}
}
function focusCheck(){
  $("checkTitle").focus({preventScroll:true});
  if(mobile())document.querySelector(".side").scrollIntoView({block:"start",behavior:motion?"smooth":"auto"});
}
function focusResult(el){
  el.focus({preventScroll:true});el.scrollIntoView({block:"start",behavior:motion?"smooth":"auto"});
}
function backToResults(){
  const index=state.rows?.findIndex(p=>p.sample_id===state.selection?.sample_id)??-1;
  setTab("listings");
  const el=document.querySelector(`[data-row="${index}"]`)||document.querySelector('[data-tab="listings"]');
  el.focus({preventScroll:true});el.scrollIntoView({block:"nearest",behavior:motion?"smooth":"auto"});
}
function bindMobileMap(){
  const touchQuery=matchMedia("(pointer: coarse) and (max-width: 850px), (pointer: coarse) and (max-height: 550px)");
  const allowDrag=(enable)=>{
    if(enable)map.dragging.enable();else map.dragging.disable();
    $("dragToggle").setAttribute("aria-pressed",String(enable));
    $("map").classList.toggle("allow-scroll",!enable);
  };
  const update=()=>{
    $("dragToggle").hidden=!touchQuery.matches;
    allowDrag(!touchQuery.matches);
  };
  on("dragToggle","click",()=>{
    const enable=!map.dragging.enabled();
    allowDrag(enable);
    toast(enable?"Pan enabled. Tap the hand again to scroll the page.":"One finger scrolls the page.");
  });
  on("fit","click",()=>{
    update();clearTimeout(toastTimer);warn("mapStatus","");
  });
  touchQuery.addEventListener("change",update);update();
}
function bindAtlas(){
  bindMobileMap();bindScene();bindDetail();
  bindCompare();
  on("coverageLink","click",()=>setLayer("support"));
  on("retry","click",()=>{setLayer(state.layer);$("moreLayers").focus();});
  on("lines","change",drawFrame);
  on("closeLayers","click",()=>{resetMenu();$("moreLayers").focus();});
  on("layerMenu","focusout",e=>{
    if(e.relatedTarget&&!$("layerMenu").contains(e.relatedTarget)&&e.relatedTarget!==$("moreLayers"))resetMenu();
  });
  on("moreLayers","keydown",e=>{
    if(e.key==="ArrowDown") {e.preventDefault();if($("layerMenu").hidden)$("moreLayers").click();$("layerMenu").querySelector("[data-layer]").focus();}
  });
  on("mapReturn","click",()=>{
    $(scene.active?"scene":"map").focus({preventScroll:true});$("mapStage").scrollIntoView({block:"start",behavior:motion?"smooth":"auto"});
  });
  on("toggleFilters","click",()=>{
    $("toggleFilters").setAttribute("aria-expanded",String($("toggleFilters").getAttribute("aria-expanded")!=="true"));
    $("listings").classList.toggle("openFilters",$("toggleFilters").getAttribute("aria-expanded")==="true");
  });
  on("sources","click",()=>{if(db){renderMethods();$("methods").showModal();$("methods").querySelector(".method-content").scrollTop=0;}});
  on("methodsClose","click",()=>$("methods").close());
  on("openEvidence","click",()=>{$("methods").close();showPage("evidence");document.querySelector('[data-page="evidence"]').focus();});
  for(const el of all("dialog"))el.addEventListener("click",e=>{
    if(e.target!==el)return;
    const rect=getBox(el);
    if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)el.close();
  });
}
function renderMethods(){
  const s=db.summary,m=best(s),t=ctx.sources,sim=s.mode==="simulation";
  const dates=db.points.map(p=>p.ilan_tarihi).sort();
  const row=(k,d)=>`<dt>${k}</dt><dd>${d}</dd>`;
  const current=grid?`<h3>Reference parcel</h3>
      <p>${esc(profileText())} · ${grid.profile.gabari_m} m height · ${esc(grid.profile.tapu_durumu)} deed. The model is evaluated on ${fmt(grid.size)} centres at ${s.grid.step} m spacing. The price index equals the predicted unit price divided by ${fmt(grid.median,2)} TL/m², times 100.</p>
      <p>Breaks are at ${ctx.cuts.join(", ")} index points. The upper bound of each class belongs to the next class. Value labels are rounded. Shares use the full province, even with a filter. Price and area filters affect listings only.</p>
      <details><summary>Cell counts and class breaks</summary>
      <table><thead><tr><th>Index</th><th>TL/m²</th><th>Cells</th><th>Share</th></tr></thead><tbody>
      ${grid.counts.map((n,i)=>`<tr><td>${esc(rangeLabel(ctx.cuts,i))}</td><td>${esc(rangeLabel(ctx.cuts.map(v=>fmt(v*grid.median/100,2)),i))}</td><td>${fmt(n)}</td><td>${fmt(100*n/grid.size,1)}%</td></tr>`).join("")}
      </tbody></table></details>
      <p class="method-warning"><strong>${fmt(grid.limited_n)} cells (${fmt(grid.limited_pct,1)}%) trigger a caution.</strong> A training site is over 5 km away, a predictor is outside training support, terrain was filled, or water covers more than half the neighbourhood. These are screening rules. They give no probability of error.</p>`:"";
  $("methodData").innerHTML=`<p class="eyebrow">${esc(mapNames[state.layer])} &nbsp; / &nbsp; ${esc(s.version)}</p>
      <h3>${sim?"Simulated asking prices":"Private manual register"}</h3>
      <p>${fmt(s.n)} ${sim?"simulated":"manually recorded"} listings from ${esc(dates[0])} to ${esc(dates.at(-1))}. ${sim?"The project tests the method. Real market accuracy remains unknown.":"Asking prices may differ from completed transactions."}</p>
      <p>${esc(s.winner)} · five spatial folds · ${fmt(s.block_m/1000)} km blocks. Pooled R² ${fmt(m.r2,3)} and root mean square error ${fmt(m.rmse,2)} TL/m². The 90th percentile of absolute errors from nested model selection is ${fmt(s.abs_error_p90)} TL/m² across all sites. It cannot define an individual parcel’s uncertainty.</p>
      <p>Listings show the gap from the model that excluded the parcel’s entire fold. Within ±15% is labelled fair. Custom price checks use the full fitted model. A scenario changes one planning assumption.</p>
      ${current}
      <h3>Local clusters</h3>
      <p>LISA compares each unit asking price with its eight nearest neighbours. High–low means a high price among lower neighbours. Significance uses 9,999 conditional permutations with false discovery rate correction at 5%. Filtering retains the full set’s tests.</p>`;
  $("lineage").innerHTML=[
    row("Boundary &amp; terrain",`OSM relation 223455 · 19 Dec 2026 · ${fmt(t.area_km2,1)} km². Elevation resampled to 80 m. ${fmt(t.dem_nearest_filled_cells)} of ${fmt(t.inside_80m_cells)} interior terrain cells were nearest-filled. GLO-30 DSM · EGM2008.`),
    row("Sentinel-2A",`${esc(t.spectral_date)} · ${esc(t.sentinel_source)}. Modified Copernicus Sentinel data 2026. True colour uses red, green and blue. Source bands 10–20 m. Analysis and overview use a 40 m mosaic. Close views use a separate 10 m true-colour image of the same pass. Contains modified Copernicus Sentinel data 2026.`),
    row("Land cover",`ESA WorldCover ${t.worldcover_year} v200 · 10 m. Built, tree and water shares. The cover predates the imagery. © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.`),
    row("Access &amp; place names",`© <a rel="noopener noreferrer" target="_blank" href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> · ODbL · ${esc(t.osm_date.slice(0,10))}. Euclidean distances to mapped features. Outside lines are simplified. Missing features and time differences can affect distances.`),
    row("Street detail","© OpenStreetMap contributors via Geofabrik · ODbL · 19 Dec 2026. Microsoft Global ML Building Footprints · Feb 2026 catalogue · <a href='/licence/footprints' target='_blank' rel='noopener'>CDLA Permissive 2.0</a>. Building detections may be displaced, missing or incorrect. They have no ownership or height information."),
    row("3D and basemap","Copernicus GLO-30 surface heights · nominal 30 m · EGM2008. Includes vegetation and roofs. Terrain geometry is resampled for display. The model samples this surface on an 80 m grid. Exaggeration multiplies height for visibility. Colours use the same 160 m predictions in both views. The 2D grid shows model cells, never surveyed lot lines. <a href='/notices' target='_blank' rel='noopener'>Data credits and terms</a>."),
    row("Locator","Natural Earth · 1:50 million. The mark is the centre of the province’s bounding box.")
  ].join("");
}

function scatter(s){
  const largest=Math.max(...db.points.map(p=>Math.max(p.unit_tl_m2,p.oof_tl_m2)));
  const magnitude=10**Math.floor(Math.log10(largest/4));
  const step=([1,1.5,2,2.5,3,4,5,6,8,10].find(x=>x*magnitude*4>=largest)||10)*magnitude;
  const dim=246,limit=step*4,left=70,base=261;
  const px=v=>left+v*dim/limit,py=v=>base-v*dim/limit;
  const ticks=[0,step,step*2,step*3,step*4];
  const pointCloud=db.points.map(p=>`<circle cx="${px(p.unit_tl_m2).toFixed(2)}" cy="${py(p.oof_tl_m2).toFixed(2)}" r="2.7"/>`).join("");
  const label=v=>v>=100000?String(+v.toPrecision(3)/1000)+"k":fmt(v,step%1===0?0:1);
  const within=db.points.filter(p=>p.verdict==="Fair").length;
  return `<section class="scatter">
    <h2>Asking and predicted prices</h2>
    <p class="muted">${fmt(s.n)} out-of-fold predictions from ${esc(s.winner)}. Points on the diagonal match the asking price exactly.</p>
    <svg viewBox="0 0 350 310" role="img" aria-label="Asking versus predicted TL per square metre. ${fmt(within)} of ${fmt(s.n)} asking prices are within 15 percent of the prediction.">
      <g class="plot-grid">${ticks.map(v=>`<path d="M${left} ${py(v)} H${left+dim}M${px(v)} ${base} V${base-dim}"/>`).join("")}</g>
      <g>${ticks.map(v=>`<text x="${px(v)}" y="280" text-anchor="middle">${label(v)}</text><text x="${left-8}" y="${py(v)+4}" text-anchor="end">${label(v)}</text>`).join("")}</g>
      <path d="M${left} ${base} l${dim} -${dim}" stroke="#a64420" stroke-dasharray="5 3" stroke-width="1.6"/>
      <g class="obs">${pointCloud}</g>
      <text x="193" y="304" text-anchor="middle">Asking price · TL/m²</text>
      <text transform="translate(14 138) rotate(-90)" text-anchor="middle">Held-out estimate · TL/m²</text>
    </svg><p class="gridnote"><b>${fmt(within)} of ${fmt(s.n)} asks</b> fall within ±15% of the held-out estimate. This is a decision threshold.</p>
  </section>`;
}
function updateEdition(){
  const s=db.summary;
  $("edition").textContent=s.version;
  const dates=db.points.map(p=>p.ilan_tarihi).sort();
  const date=d=>new Date(d+"T00:00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"short",timeZone:"UTC"});
  const same=dates[0].slice(0,4)===dates.at(-1).slice(0,4);
  $("marketMeta").textContent=date(dates[0])+(same?"":" "+dates[0].slice(0,4))+" – "+date(dates.at(-1))+" "+dates.at(-1).slice(0,4);
  $("marketMeta").title="Listing dates in the active dataset";
  $("labBaseline").innerHTML=`<span class="eyebrow">Active · ${esc(s.version)}</span><strong>${esc(s.winner)} · ${fmt(s.n)} records</strong>
      <span>Spatial R² ${fmt(best(s).r2,3)} · RMSE ${fmt(best(s).rmse,2)} TL/m²</span>`;
  forgetProbe();
}
function displaySchema(type){
  const labels=type==="labels";
  $("schemaDetails").innerHTML=`<p>UTF-8 CSV or a GeoJSON collection of points. Use WGS84 degrees, longitude first. Dates use YYYY-MM-DD. Enter numbers without thousands separators.</p>
      <dl class="source-list">${labels?`<dt>Prices and planning</dt><dd>Enter total TL and land area in m². Emsal is a ratio from 0 to 20. Gabari is height in metres. Leave unknown planning numbers empty.</dd>
        <dt>Zoning</dt><dd>${ctx.zones.map(esc).join(", ")}</dd><dt>Title deed</dt><dd>${ctx.deeds.map(esc).join(", ")}</dd>`:
      `<dt>Position</dt><dd>WGS84 coordinates must identify exactly one existing point within 0.5 m.</dd><dt>Method</dt><dd>${hosted?"simulation only":"field, gee, gis or simulation"}</dd>
        <dt>Indicators</dt><dd>Indices are unitless. Shares range from zero to one. Distances, elevation and relief use metres. Slope uses degrees.</dd>`}</dl>`;
}

function renderEvidence(){
  const s=db.summary,top=best(s),nested=s.comparison.find(r=>r.model==="Nested selection");
  const metric=(label,v)=>`<div class="metric"><b>${v}</b><span>${label}</span></div>`;
  const ssim=s.mode==="simulation";
  const label=ssim?"synthetic":"private";
  const modelRows=s.comparison.map(m=>`<tr class="${m.model===s.winner?"winner":""}"><td>${esc(m.model)}</td><td>${fmt(m.r2,3)}</td><td>${fmt(m.rmse,1)}</td><td>${fmt(m.mae,1)}</td><td>${fmt(m.fold_rmse_sd,1)}</td></tr>`).join("");
  const folds=s.folds.filter(r=>r.model===s.winner);
  let gapNote="";
  if(s.buffered){
    const scores=s.buffered.scores;
    const families=Object.keys(scores).filter(k=>!["Training mean","Nested selection"].includes(k))
      .sort((a,b)=>scores[a].rmse-scores[b].rmse);
    const lead=families[0],second=families[1];
    gapNote=`<details id="bufferedCheck"><summary>What if nearby samples are excluded?</summary>
      <p class="muted">Keep the same test blocks. Exclude training sites within ${fmt(s.buffered.radius_m)} m of any validation site, including in tuning. ${esc(lead)} leads by ${fmt(scores[second].rmse-scores[lead].rmse,1)} TL/m². ${lead===s.winner?"The leading family is unchanged.":"The ranking changes under this test."}</p>
      <table aria-label="Buffered validation"><thead><tr><th>Family</th><th>R²</th><th>RMSE</th></tr></thead><tbody>
        ${families.map(k=>`<tr><td>${esc(k)}</td><td>${fmt(scores[k].r2,3)}</td><td>${fmt(scores[k].rmse,1)}</td></tr>`).join("")}
      </tbody></table></details>`;
  }
  $("reportContent").innerHTML=`
    <p class="lead">${ssim?"The labels are simulated. These scores measure how well the models recover a known test pattern. Real asking-price accuracy remains untested.":"These are manually entered asking prices. They do not establish achieved sale prices."} Each test fold holds out entire ${fmt(s.block_m/1000)} km blocks.</p>
    <div class="metrics">${metric("Lowest pooled spatial RMSE",esc(s.winner))}${metric("Pooled spatial R²",fmt(top.r2,3))}${metric("RMSE · TL/m²",fmt(top.rmse,2))}${metric("Occupied blocks",s.n_blocks)}</div>
    <div class="report-grid">
    ${scatter(s)}
    <section><h2>Five-fold comparison</h2><p class="muted">All ${fmt(s.n)} ${label} rows were tested once per model. Lower error is better. Errors use TL/m². SD measures the spread of fold errors.</p>
      <table aria-label="Spatial model comparison"><thead><tr><th>Method</th><th>R²</th><th>RMSE</th><th>MAE</th><th>SD</th></tr></thead><tbody>${modelRows}</tbody></table>
      <p class="muted">The nested selection row tests the whole choice of model family and settings inside the training data. Its RMSE is ${fmt(nested.rmse)} TL/m². Selecting the lowest of three displayed errors can favour a lucky result.</p>
      <details><summary>Test folds and final settings</summary><table><thead><tr><th>Fold</th><th>Train</th><th>Test</th><th>Blocks</th><th>RMSE</th></tr></thead>
      <tbody>${folds.map(f=>`<tr><td>${f.fold}</td><td>${f.n_train}</td><td>${f.n_test}</td><td>${f.test_blocks}</td><td>${fmt(f.rmse)}</td></tr>`).join("")}</tbody></table>
      <p class="muted">${Object.entries(s.parameters).map(([k,v])=>esc(k.replaceAll("_"," "))+" "+v).join(" · ")}. Each family has three candidates. A three-fold spatial search runs inside each outer fold.</p></details>
      ${gapNote}
    </section>
    <section><h2>Model drivers</h2><p class="muted">Mean absolute TreeSHAP contribution in TL/m². Larger bars show a stronger influence on this fitted model. Correlated predictors can share credit.</p>
      ${barRows(Object.entries(s.shap).sort((a,b)=>b[1]-a[1]).slice(0,9).map(([key,v])=>[ctx.names[key],v]))}
      <p class="gridnote">Largest reconstruction discrepancy ${fmt(s.shap_max_error,4)} TL/m². These associations do not prove causes.</p>
    </section>
    <section><h2>Do similar prices cluster?</h2>
      <p>Global Moran’s I is <strong>${fmt(s.moran.I,3)}</strong> (p = ${fmt(s.moran.p,3)}). The reference value under random placement is ${fmt(s.moran.expected,4)}. The test uses eight nearest neighbours and 999 permutations.</p>
      <p class="muted">With four and twelve neighbours, I is ${fmt(s.sensitivity[0].I,3)} and ${fmt(s.sensitivity[1].I,3)}. ${s.residual_moran?`Held-out errors have I = ${fmt(s.residual_moran.I,3)} (p = ${fmt(s.residual_moran.p,3)}).`:"Residuals have no variation."} Check remaining local patterns before transferring predictions.</p>
      <p class="muted">Local indicators of spatial association (LISA) identify clusters and outliers. ${fmt(s.n-(s.lisa.NS||0))} points pass a 5% false discovery rate screen after 9,999 conditional permutations.</p>
      <button class="secondary" data-action="lisa">Explore LISA ${icon("arr")}</button></section>
    <section><h2>What the surface means</h2><p>Each of the ${fmt(s.grid.n)} grid cells represents the same hypothetical parcel. A 500 m² Konut site has emsal 1.0, height limit 9.5 m and a Müstakil deed. Median ${fmt(s.grid.median)} TL/m² equals index 100.</p>
      <p class="muted">${fmt(s.grid.limited_pct,1)}% of cells trigger a caution. We flag distances above 5 km from training, feature values outside the training range, filled elevation cells and majority-water neighbourhoods. The grid does not verify zoning rights.</p>
      <p class="muted">Imagery ${esc(ctx.sources.spectral_date)} · ${esc(ctx.sources.sentinel_source)}. ESA WorldCover 2021. GLO-30 elevation data. © OpenStreetMap contributors, ODbL, ${esc(ctx.sources.osm_date.slice(0,10))}.</p>
      <button class="secondary" data-action="satellite">See Sentinel-2 ${icon("arr")}</button>
    </section></div>
    <p class="mono" style="margin-top:32px">Version ${esc(s.version)} · ${esc(s.created_utc)} · WGS84 / UTM 36N · EPSG:32636</p>`;
  for(const btn of all("[data-action]"))btn.onclick=()=>{
    showPage("explore");setTab("listings");setLayer(btn.dataset.action==="coverage"?"support":btn.dataset.action);fitMap();
  };
}
function renderChanges(){
  const s=db.summary,b=db.previous;
  $("updateVersion").textContent=s.version+" · "+s.created_utc.slice(0,10);
  if(!b){$("changes").innerHTML="";return;}
  const line=(name,left,right)=>`<tr><td>${name}</td><td>${left}</td><td>${right}</td></tr>`;
  $("changes").innerHTML=`<h3>Before and after</h3>
  <table><thead><tr><th>Metric</th><th>${b.version}</th><th>${s.version}</th></tr></thead>
  <tbody>${line("Date (UTC)",b.created_utc.slice(0,10),s.created_utc.slice(0,10))}
  ${line("Records",b.n,s.n)}${line("Selected",b.winner,s.winner)}
  ${line("R²",fmt(best(b).r2,3),fmt(best(s).r2,3))}
  ${line("RMSE · TL/m²",fmt(best(b).rmse,2),fmt(best(s).rmse,2))}
  ${line("Median · TL/m²",fmt(b.grid.median,2),fmt(s.grid.median,2))}</tbody></table>
  <p class="muted">Training sets and fold membership can change between versions. An error difference alone does not establish improvement.</p>
  <button id="seeUpdated" class="secondary">Open updated index ${icon("arr")}</button>`;
  on("seeUpdated","click",()=>{showPage("explore");setTab("listings");setLayer("index");fitMap();});
}
function updateTemplates(){
  const type=$("kind").value;
  displaySchema(type);
  $("formatHelp").textContent=type==="labels"?
    (db.summary.mode==="private"?"Private local input only. Use the manual template with complete ad references and dates. Never record personal contact details. Up to 500 rows and 3 MB.":"Use one row per point with WGS84 longitude and latitude, date, area, zone, price, floor area ratio, height and deed. No names, contacts, ad IDs or URLs. Up to 500 rows and 3 MB."):
    "Match each point to one existing parcel within 0.5 m. Supply all twenty spatial features, date and method. A correction affects that point only. Up to 500 rows and 3 MB.";
  const link=(ext,sample)=>`<a href="/api/template/${type}.${ext}${sample?"?sample=1":""}" download>${sample?"Demo":"Template"} · ${ext==="csv"?"CSV":"GeoJSON"}</a>`;
  $("templates").innerHTML=link("csv",false)+link("geojson",false)+(db.summary.mode==="simulation"?link("csv",true)+link("geojson",true):"");
}
function clearPending(){
  $("train").disabled=true;warn("fileError","");
  $("pendingStatus").textContent="Validate the selected file to enable retraining.";
}
async function validateFile(e){
  e.preventDefault();clearPending();
  const file=$("file").files[0];if(!file)return;
  const body=new FormData();body.append("kind",$("kind").value);body.append("file",file);
  $("validate").disabled=true;
  try{
    const v=await api("validate",body);
    $("pendingStatus").textContent=`${v.changes} valid ${v.kind==="labels"?"listings":"feature updates"}. Training set will contain ${v.count} rows. Ready to retrain.`;
    $("train").disabled=false;
  }catch(err){warn("fileError",err.message);$("pendingStatus").textContent="File rejected. The active version is unchanged.";}
  finally{$("validate").disabled=false;}
}
function busy(flag){
  for(const key of ["validate","kind","file","resetVersion"])$(key).disabled=flag;
  $("trainProgress").hidden=!flag;
  if(flag)$("train").disabled=true;
}
async function refreshProgress(){
  clearTimeout(pollTimer);
  try{
    let status=await api("progress");
    busy(status.busy);
    if(status.busy){
      $("pendingStatus").textContent=status.status+"…";
      pollTimer=setTimeout(refreshProgress,1000);
    }else{
      if(status.error)warn("fileError",status.error);
      if(status.version!==db.summary.version){
        await refreshData(true);
        $("pendingStatus").textContent="Updated maps, price index and validation metrics are ready.";
        $("file").value="";$("train").disabled=true;
      }
    }
  }catch(e){busy(false);warn("fileError",e.message);}
}
async function refreshData(reset=false){
  db=await api("state");
  $("zone").replaceChildren(opt("","All types"),...db.levels.imar_durumu.slice().sort().map(x=>opt(x)));
  $("qZone").replaceChildren(...ctx.zones.map(x=>opt(x)));
  $("deed").replaceChildren(...ctx.deeds.map(x=>opt(x)));
  if(reset){
    $("filters").reset();$("quote").reset();$("sort").value="score";state.selection=null;
    state.zone="Konut";state.group="all";$("listingCard").hidden=true;clearQuote();setTab("listings");
    $("checkTitle").textContent="Price check";$("selectionTag").textContent="Custom location";
    $("checkHelp").textContent="Choose a point or enter a location. The form starts at Karabük centre.";
  }

  updateEdition();renderEvidence();renderChanges();updateTemplates();
  await setLayer(state.layer);
}
function bind(){
  for(const b of all("[data-page]"))b.onclick=()=>showPage(b.dataset.page);
  for(const b of all("[data-layer]"))b.onclick=()=>setLayer(b.dataset.layer);
  for(const b of all("[data-tab]"))b.onclick=()=>setTab(b.dataset.tab);
  on("fit","click",()=>{if(scene.active)resetScene();else fitMap();});on("plus","click",()=>navigateZoom(1));on("minus","click",()=>navigateZoom(-1));
  on("moreLayers","click",()=>{$("layerMenu").hidden=!$("layerMenu").hidden;$("moreLayers").setAttribute("aria-expanded",String(!$("layerMenu").hidden));});
  document.addEventListener("click",e=>{if(!e.target.closest("#layerMenu,#moreLayers"))resetMenu();});
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!$("layerMenu").hidden){e.preventDefault();resetMenu();$("moreLayers").focus();}});
  on("places","change",()=>{if($("places").checked){places.addTo(map);arrangeLabels();}else places.remove();});
  on("roads","change",()=>{if($("roads").checked)roads.addTo(map);else roads.remove();});
  on("allPoints","change",plotPoints);on("showPins","change",renderPins);
  on("filters","submit",e=>e.preventDefault());
  on("filters","input",applyFilters);on("sort","change",applyFilters);
  on("clear","click",()=>{$("filters").reset();$("sort").value="score";applyFilters();fitMap();});
  on("loadMore","click",()=>{const count=state.limit;state.limit+=20;renderRows();document.querySelector(`[data-row="${count}"]`)?.focus({preventScroll:true});});
  on("backList","click",backToResults);
  on("quote","input",clearQuote);on("quote","submit",e=>{e.preventDefault();estimate();});
  on("scenario","submit",e=>{e.preventDefault();estimate(true);});
  on("newEmsal","input",()=>{
    state.quoteId++;
    $("scenarioResult").innerHTML="";
    if(currentQuote){delete currentQuote.data.new_emsal;delete currentQuote.r.scenario;}
  });
  on("downloadQuote","click",downloadQuote);
  on("kind","change",()=>{updateTemplates();$("file").value="";clearPending();});
  on("file","change",clearPending);on("upload","submit",validateFile);
  on("train","click",async()=>{
    busy(true);warn("fileError","");
    try{await api("train",{});refreshProgress();}
    catch(e){busy(false);warn("fileError",e.message);}
  });
  on("exportOpen","click",()=>{
    $("exportNote").textContent=`${db.summary.mode==="simulation"?"Simulated prices":"Private mode"} · ${db.summary.version} · Entire province. Grid profile uses ${state.zone}, 500 m², emsal 1.0. Exports ignore shortlist filters.`;
    $("dlGrid").href="/api/export/grid?"+new URLSearchParams({zone:state.zone});
    $("exportDialog").showModal();
  });
  on("exportClose","click",()=>$("exportDialog").close());
  on("resetVersion","click",()=>$("resetDialog").showModal());
  on("cancelReset","click",()=>$("resetDialog").close());
  on("confirmReset","click",async()=>{
    $("resetDialog").close();
    try{
      await api("reset",{});await refreshData(true);$("file").value="";clearPending();$("pendingStatus").textContent="Original version restored.";
    }catch(e){warn("fileError",e.message);}
  });
}
async function start(){
  on("reload","click",()=>location.reload());
  try{
    ctx=await api("context");buildMap();bind();bindAtlas();await refreshData();
    document.fonts.ready.then(arrangeLabels);
    $("main").inert=false;document.querySelector(".mast").inert=false;
  }catch(e){warn("failureText",e.message);$("fatal").hidden=false;$("mapLoading").hidden=true;console.error(e.message);}
}
start();
