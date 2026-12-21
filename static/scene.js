"use strict";
// One selection, model version and profile serve both navigation modes.
const scene={active:false,busy:false,renderer:null,serial:0,
  camera:{x:469000,y:4560000,span:105000,bearing:0,tilt:48,exaggeration:2.5}};
const clampValue=(v,a,b)=>Math.max(a,Math.min(b,v));
function defaultSpan(){
  const aspect=$("mapCanvas").clientWidth/$("mapCanvas").clientHeight;
  return aspect<1.22?112000:98500;
}
function focusScene(lat,lon,span){
  const p=projectSite(lat,lon);
  Object.assign(scene.camera,{...p,span:clampValue(span,1600,132000)});
  queueScene();
}
function cameraPan(dx,dy){
  const c=scene.camera,az=c.bearing*rad,k=c.span/Math.min($("scene").clientWidth,$("scene").clientHeight);
  const x=dx*k,y=-dy*k/Math.cos(c.tilt*rad);
  c.x=clampValue(c.x-x*Math.cos(az)-y*Math.sin(az),423360,513360);
  c.y=clampValue(c.y+x*Math.sin(az)-y*Math.cos(az),4516160,4604160);
}
function turn(delta,tilt=0){
  const c=scene.camera;
  c.bearing=(c.bearing+delta+3600)%360;
  c.tilt=clampValue(Math.round(c.tilt+tilt),0,68);queueScene();
}
function navigateZoom(step){
  if(!scene.active){map.setZoom(map.getZoom()+step,{animate:false});return;}
  const c=scene.camera;
  c.span=clampValue(c.span*2**(-step*.62),1600,132000);queueScene();
}
function resetScene(){
  Object.assign(scene.camera,{x:isWideKey()?462000:469000,y:4560000,span:defaultSpan(),bearing:14,tilt:46,exaggeration:2.5});
  queueScene();
}
function queueScene(){
  if(!scene.active||scene.frame)return;
  scene.frame=requestAnimationFrame(()=>{
    scene.frame=0;
    if(!scene.active||$("explore").hidden||!$("scene").clientWidth)return;
    try{drawScene();}catch{failScene("3D rendering stopped. The 2D map is available.");}
  });
}
function drawScene(){
  const c=scene.camera,r=scene.renderer;
  Object.assign(c,{layer:state.layer,opacity:tintAmount()});
  r.draw(c);
  $("tilt").value=c.tilt;$("pitch").textContent=c.tilt+"°";
  $("azimuth").querySelector("b").textContent=(Math.round(c.bearing)%360)+"°";
  $("vertical").value=String(c.exaggeration);
  document.querySelector(".north").style.transform=`rotate(${-c.bearing}deg)`;
  if(detail.tint===null&&isClass())$("tint").value=Math.round(c.opacity*100);
  $("tintLabel").textContent=$("tint").value+"%";
  $("surfaceScale").textContent=`${fmt(c.span/1000,c.span<10000?1:0)} km span`;
  $("surfaceCaption").textContent=`GLO-30 · ${fmt(r.meshStep||30)} m mesh`;
  $("coordinates").textContent=decimal(fromSite(c.x,c.y));$("coordinates").title="3D centre in WGS84";
  $("inspection").textContent="Drag to pan · Shift + drag to orbit";
  $("inspection").classList.remove("caution");
  $("plus").disabled=c.span<=1600;$("minus").disabled=c.span>=132000;
  drawLabels3D();refineScene(c);
}
function drawLabels3D(){
  const el=$("sceneLabels"),box=getBox(el),r=scene.renderer;
  const used=all("#legend,.map-actions,#terrainTools,#sceneInfo,#mapSource").filter(x=>x.offsetWidth).map(getBox);
  const overlays=[];const stems=[];
  const point=(lat,lng)=>{
    const p=projectSite(lat,lng);
    return r.project(p.x,p.y);
  };
  function add(q,label,cl,action=null,priority=false){
    if(!q)return;
    const width=cl==="town3"?label.length*8+14:cl==="dot3"?8:32;
    const height=cl==="dot3"?8:31;
    const rect={left:box.left+q.x-width/2,right:box.left+q.x+width/2,top:box.top+q.y-height/2,bottom:box.top+q.y+height/2};
    if(!priority&&(rect.left<box.left||rect.right>box.right||rect.top<box.top||rect.bottom>box.bottom||used.some(b=>intersects(rect,b,3))))return;
    const a=document.createElement(action?"button":"span");
    a.className=cl;a.style.left=q.x+"px";a.style.top=q.y+"px";a.textContent=label;
    if(action){a.onclick=()=>pickListing(action);a.setAttribute("aria-label",`${action.sample_id}, ${tl(action.fiyat_tl)}, select listing`);a.dataset.id=action.sample_id;}
    if(cl==="dot3")a.style.background=state.layer==="lisa"?ctx.lisa[action.lisa]:"#133645";
    overlays.push(a);if(cl!=="dot3")used.push(rect);
  }
  if(state.selectedMarker&&state.tab==="check"){
    const latlng=state.selectedMarker.getLatLng();add(point(latlng.lat,latlng.lng),"","picked3",null,true);
  }
  if($("places").checked)for(const f of ctx.towns.features){
    const [lng,lat]=f.geometry.coordinates;
    const p=point(lat,lng);if(p)add({x:p.x,y:p.y+9},f.properties.place,"town3");
  }
  if(state.rows&&state.tab==="listings"&&$("showPins").checked&&state.layer!=="lisa"){
    let n=0;
    for(const [i,item] of state.rows.entries()){
      const before=overlays.length;
      const a=point(item.latitude,item.longitude);
      if(!a)continue;
      for(const radius of [20,37,54,71]){
        for(const degrees of [-60,-120,60,120,0,180,-90,90]){
          const dx=radius*Math.cos(degrees*rad),dy=radius*Math.sin(degrees*rad);
          add({x:a.x+dx,y:a.y+dy},i+1,"pin3",item);
          if(overlays.length>before){
            const stem=document.createElement("span");stem.className="leader3";
            Object.assign(stem.style,{left:a.x+"px",top:a.y+"px",transform:`rotate(${degrees}deg)`,width:radius+"px"});
            stems.push(stem);break;
          }
        }
        if(overlays.length>before)break;
      }
      if(overlays.length>before&&++n>=(mobile()?4:7))break;
    }
  }
  if(state.layer==="lisa"||$("allPoints").checked){
    for(const item of [...state.rows].sort((a,b)=>Number(a.lisa!=="NS")-Number(b.lisa!=="NS"))){
      add(point(item.latitude,item.longitude),"","dot3",item);
    }
  }
  const id=el.contains(document.activeElement)&&document.activeElement.dataset.id;
  el.replaceChildren(...stems,...overlays);
  if(id)overlays.find(a=>a.dataset.id===id)?.focus({preventScroll:true});
}
function setMode(active){
  scene.active=active;
  $("mapCanvas").classList.toggle("in3d",active);
  $("terrainView").hidden=$("terrainTools").hidden=!active;
  $("map").inert=active;
  if(!active)$("sceneLabels").replaceChildren();
  if(active){detailFocus();resetMenu();}
  $("flat").setAttribute("aria-pressed",String(!active));
  $("oblique").setAttribute("aria-pressed",String(active));
  $("compare").disabled=active||!view.ready;
  $("compare").title=active?"Side-by-side comparison is available in 2D":"Compare with satellite or relief";
  $("mapSource").innerHTML=active?'<a href="/notices" rel="noopener" target="_blank">Copernicus GLO-30 · Sentinel-2 · Credits</a>':scene.credits;
  document.querySelector(".north").setAttribute("aria-label",active?"Grid north":"True north");
  syncTint();if(view.ready)renderLegend();
}
function toPlan(sync=true){
  clearTimeout(scene.refine);scene.serial++;scene.busy=false;$("oblique").removeAttribute("aria-busy");
  if(!scene.active){if(view.ready)$("mapLoading").hidden=true;return;}
  const c=scene.camera;
  setMode(false);
  // Phone map heights differ in plan and terrain. Centre against the restored frame.
  map.invalidateSize({pan:true,animate:false});
  document.querySelector(".north").style.transform="";
  $("plus").disabled=$("minus").disabled=false;
  if(sync&&scene.entry!==[c.x,c.y,c.span].join(",")){
    if(c.span>=96000)fitMap();
    else{
      const ll=fromSite(c.x,c.y),s=map.getSize();
      const z=Math.log2(156543.033928*Math.cos(ll.lat*rad)*Math.min(s.x,s.y)/c.span);
      // Force Leaflet to restore the geographic centre instead of rounding a short pan to pixels.
      map.setView(ll,clampValue(z,9,19),{animate:false,reset:true});
    }
  }
  if(view.ready)$("mapLoading").hidden=true;
  drawFrame();resetReadout();renderPins();scheduleDetail(0);
}
function failScene(msg){
  toPlan(false);
  if(scene.renderer){try{scene.renderer.dispose();}catch{}scene.renderer=null;}
  $("mapLoading").hidden=true;toast(msg);
  $("flat").focus({preventScroll:true});
}
async function loadScene(){
  const [elevation,texture]=await Promise.all([bytes("relief"),localImage3D()]);
  const n=3200*3200;
  if(elevation.byteLength!==3*n+2*1125*1100)throw Error("Invalid elevation payload");
  return new TerrainModel($("scene"),{height:new Int16Array(elevation.buffer,0,n),mask:elevation.subarray(2*n,3*n),
    colours:texture,course:new Int16Array(elevation.buffer,3*n),palette:ctx.palette,support:ctx.support,relief:ctx.relief});
}
async function localImage3D(){
  const img=new Image();img.src="/api/display/texture.jpg";await img.decode();return img;
}
async function toScene(){
  if(!view.ready||scene.active||scene.busy)return;
  if(!window.WebGL2RenderingContext||typeof TerrainModel==="undefined"||!$("scene").getContext("webgl2",{alpha:false,depth:true,antialias:true,preserveDrawingBuffer:false})){
    failScene("3D requires WebGL 2. Continue in the 2D map.");return;
  }
  const id=++scene.serial;
  scene.busy=true;$("oblique").setAttribute("aria-busy","true");
  $("mapLoading").textContent="Preparing the elevation surface…";$("mapLoading").hidden=false;
  try{
    const [renderer,codes]=await Promise.all([scene.renderer||(scene.loading??=loadScene()),classGrid()]);
    if(id!==scene.serial)return;
    scene.renderer=renderer;scene.loading=null;renderer.updateGrid(codes);
    scene.busy=false;$("oblique").removeAttribute("aria-busy");
    if(view.compare)stopComparison();
    clearDetail();setMode(true);
    const ll=map.getCenter(),s=map.getSize();
    const centre=projectSite(ll.lat,ll.lng);
    if(view.fit&&map.getZoom()<10.5||centre.x<423360||centre.x>513360||centre.y<4516160||centre.y>4604160)resetScene();
    else focusScene(ll.lat,ll.lng,156543.033928*Math.cos(ll.lat*rad)*Math.min(s.x,s.y)/2**map.getZoom());
    scene.entry=[scene.camera.x,scene.camera.y,scene.camera.span].join(",");
    $("mapLoading").hidden=true;drawScene();
    $("scene").focus({preventScroll:true});
  }catch{
    scene.loading=null;if(id===scene.serial)failScene("3D data or graphics unavailable. Continue in 2D or retry 3D.");
  }
}
function selectScene(x,y){
  if(!scene.active||!view.ready)return;
  const p=scene.renderer.pick(x,y);
  if(!p){toast("Select the mapped surface inside Karabük.");return;}
  const ll=fromSite(p.x,p.y);pickLocation(ll);queueScene();
}
function bindScene(){
  scene.credits=$("mapSource").innerHTML;
  on("flat","click",()=>toPlan());on("oblique","click",toScene);
  on("rotateL","click",()=>turn(-15));on("rotateR","click",()=>turn(15));
  on("azimuth","click",()=>turn(-scene.camera.bearing));
  on("tilt","input",()=>turn(0,+$("tilt").value-scene.camera.tilt));
  on("vertical","change",()=>{scene.camera.exaggeration=+$("vertical").value;queueScene();});
  const el=$("scene");
  el.addEventListener("webglcontextlost",e=>{
    e.preventDefault();scene.loading=null;
    if(scene.active||scene.busy)failScene("The graphics context was lost. The 2D map is still available.");
    else scene.renderer=null;
  });
  el.addEventListener("keydown",e=>{
    if(!scene.active)return;
    const actions={ArrowLeft:()=>cameraPan(45,0),ArrowRight:()=>cameraPan(-45,0),ArrowUp:()=>cameraPan(0,45),ArrowDown:()=>cameraPan(0,-45),
      q:()=>turn(-10),e:()=>turn(10),w:()=>turn(0,4),s:()=>turn(0,-4),"+":()=>navigateZoom(1),"=":()=>navigateZoom(1),"-":()=>navigateZoom(-1),
      Home:resetScene,Enter:()=>selectScene(el.clientWidth/2,el.clientHeight/2),Escape:()=>{toPlan();$("flat").focus();}};
    if(Object.hasOwn(actions,e.key)){e.preventDefault();actions[e.key]();queueScene();}
  });
  el.addEventListener("wheel",e=>{if(!scene.active)return;e.preventDefault();navigateZoom(-clampValue(e.deltaY/210,-1,1));},{passive:false});
  let press=null;
  el.addEventListener("contextmenu",e=>e.preventDefault());
  el.addEventListener("pointerdown",e=>{
    if(!e.isPrimary)return;
    el.setPointerCapture(e.pointerId);
    press={x:e.clientX,y:e.clientY,move:0,id:e.pointerId,orbit:e.shiftKey||e.button===2||e.ctrlKey};
  });
  el.addEventListener("pointermove",e=>{
    if(press&&e.pointerId===press.id){
      const dx=e.clientX-press.x,dy=e.clientY-press.y;
      press.move+=Math.abs(dx)+Math.abs(dy);press.x=e.clientX;press.y=e.clientY;
      if(e.pointerType==="touch"&&!map.dragging.enabled())return;
      if(press.orbit)turn(-dx*.45,dy*.35);else cameraPan(dx,dy);
      queueScene();
    }else if(e.pointerType==="mouse"&&scene.active){
      clearTimeout(scene.hover);scene.hover=setTimeout(()=>{
        if(!scene.active||press)return;
        const p=scene.renderer.pick(e.offsetX,e.offsetY);
        if(p){moveReadout(fromSite(p.x,p.y));$("surfaceCaption").textContent=`DSM ${fmt(p.z)} m · EGM2008`;}
      },55);
    }
  });
  el.addEventListener("pointerup",e=>{
    if(press&&e.pointerId===press.id){if(press.move<5&&!press.orbit)selectScene(e.offsetX,e.offsetY);press=null;}
  });
  el.addEventListener("pointercancel",()=>{press=null;});
  el.addEventListener("pointerleave",()=>{clearTimeout(scene.hover);if(scene.active)queueScene();});
  new ResizeObserver(queueScene).observe(el);
}

function refineScene(c){
  clearTimeout(scene.refine);
  const tile=scene.tile;
  if(c.span>15400||c.layer==="terrain"||c.layer==="lisa"||!scene.renderer?.setDetail)return;
  if(tile&&tile.renderer===scene.renderer&&Math.abs(tile.x-c.x)<4200&&Math.abs(tile.y-c.y)<4200)return;
  const x=clampValue(Math.round((c.x-421000)/10)-1024,0,7552);
  const y=clampValue(Math.round((4608000-c.y)/10)-1024,0,7552);
  if(tile?.renderer===scene.renderer&&tile.col===x&&tile.row===y)return;
  const id=scene.serial;
  scene.refine=setTimeout(async()=>{
    if(scene.fetching){scene.queued=true;return;}
    scene.fetching=true;
    try{
      const img=new Image();img.src=`/api/display/detail.jpg?x=${x}&y=${y}`;await img.decode();
      if(scene.active&&id===scene.serial){
        const left=421000+x*10,top=4608000-y*10;
        scene.renderer.setDetail(img,left,top,20480);
        scene.tile={x:left+10240,y:top-10240,renderer:scene.renderer,col:x,row:y};queueScene();
      }
    }catch{if(scene.active)toast("The 10 m texture is unavailable. Showing the 40 m overview.");}
    finally{
      scene.fetching=false;
      if(scene.queued){scene.queued=false;queueScene();}
    }
  },160);
}
