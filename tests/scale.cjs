// Interaction, accessibility and cross-mode registration checks with local simulation only.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const {chromium}=require("playwright");
const root="http://127.0.0.1:"+(process.argv[5]||8458);
const out=path.resolve(process.argv[4]||"qa/browser");
const axe=fs.readFileSync(process.argv[3],"utf8");
const report={checks:[],zooms:{},audits:{},unexpected:[],external:[],faults:[],aligned:[]};
fs.mkdirSync(out,{recursive:true});
const ok=(v,msg)=>{assert(v,msg);report.checks.push(msg)};
async function open(browser,w,h,fail=""){
 const p=await browser.newPage({viewport:{width:w,height:h},hasTouch:w<800,isMobile:w<650,reducedMotion:'reduce',locale:'en-GB'});
 p.setDefaultTimeout(20000);
 p.on("pageerror",e=>report.unexpected.push(e.message));
 p.on("response",r=>{if(r.status()>=400)(r.status()===503?report.faults:report.unexpected).push(new URL(r.url()).pathname);});
 await p.route("**/*",r=>{
   const url=r.request().url();
   if(!url.startsWith(root+"/")){report.external.push(new URL(url).hostname);return r.abort();}
   if(fail==="noData"&&url.endsWith('/display/relief'))return r.fulfill({status:503,body:"Missing"});
   return r.continue();
 });
 if(fail==="noGPU")await p.addInitScript(()=>Object.defineProperty(window,"WebGL2RenderingContext",{value:undefined}));
 await p.goto(root,{waitUntil:"networkidle"});await p.locator('#mapCanvas[aria-busy=false]').waitFor();
 assert((await p.locator('#dataMode').innerText()).includes("Simulated"));
 await p.evaluate(axe);return p;
}
async function audit(p,id){
 const list=await p.evaluate(async()=>{const a=await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
   return a.violations.map(e=>[e.id,e.nodes.slice(0,4).map(n=>[n.target,n.failureSummary])]);});
 report.audits[id]=list;if(list.length)console.log(id,JSON.stringify(list).slice(0,780));
}
async function run(p,w){
 const id=w+"-";
 const q=s=>p.locator(s).first(),click=async s=>w<700?q(s).tap():q(s).click(),key=k=>p.keyboard.press(k);
 const shot=async name=>{await p.mouse.move(2,2);await p.waitForTimeout(190);await p.screenshot({path:path.join(out,id+name+'.png')});};
 const ready=()=>p.waitForFunction(()=>document.getElementById("mapCanvas").dataset.detail==='ready');
 const sky=async()=>{await click('#oblique');await p.waitForFunction(()=>scene.active&&scene.renderer.meshStep>0);await p.waitForTimeout(200);};
 const check=(v,msg)=>ok(v,id+msg);
 const mode=async name=>{await click('[data-layer='+name+']');await p.waitForFunction(()=>view.ready&&document.getElementById("mapCanvas").getAttribute("aria-busy")==="false");};
 await shot("plan");await sky();await shot("relief");await audit(p,id+"3d");
 check(await p.evaluate(()=>scene.active&&scene.renderer.gl.getError()===0&&document.documentElement.scrollWidth<=innerWidth&&$("scene").getBoundingClientRect().width>250),"WebGL 2 terrain covers a usable frame");
 const pins=await p.evaluate(()=>Array.from(document.querySelectorAll(".pin3"),b=>b.innerText));console.log(id,pins);
 check(pins.length>0,"Selectable ranked terrain labels");
 const labels=await p.evaluate(()=>Array.from(document.querySelectorAll(".town3"),b=>b.innerText));
 check(labels.includes("Karabük"),"Karabük visible on 3D surface");
 const start=await p.evaluate(()=>scene.camera.bearing);await click("#rotateR");await click("#rotateL");await p.waitForTimeout(130);
 check(start===await p.evaluate(()=>scene.camera.bearing),"Reversible rotation");
 await click("#azimuth");await q("#tilt").focus();await key("ArrowRight");await q("#vertical").selectOption('1');
 await q("#scene").focus();await key("e");await key("w");await key("ArrowLeft");await key("+");await p.waitForTimeout(180);
 check(await p.evaluate(()=>scene.camera.bearing===10&&scene.camera.tilt===51&&scene.camera.exaggeration===1&&scene.camera.span<90000),"Keyboard tilt rotation pan and zoom");
 const frame=await q("#scene").boundingBox(),cx=frame.x+frame.width/2,cy=frame.y+frame.height/2;
 await click("#fit");await p.waitForTimeout(180);
 if(w>=700){
   const drag=async(dx,dy)=>{await p.mouse.move(cx+51,cy-20);await p.mouse.down();await p.mouse.move(cx+51+dx,cy-20+dy,{steps:5});await p.mouse.up();await p.waitForTimeout(90);};
   await drag(40,10);check(await p.evaluate(()=>scene.camera.x!==462000),"Orbit view drag pan");
   await p.keyboard.down("Shift");await drag(62,25);await p.keyboard.up("Shift");
   check(await p.evaluate(()=>scene.camera.bearing!==14&&scene.camera.tilt>46),"Shift-drag rotates and tilts");
   await click("#fit");
 }else{
   await click("#dragToggle");check(await q("#dragToggle").getAttribute('aria-pressed')==='true',"Mobile terrain pan can be enabled");
   const cd=await p.context().newCDPSession(p);const x=cx+31,y=cy-29;
   const touch=(type,a)=>cd.send("Input.dispatchTouchEvent",{type,touchPoints:a?[{x:a,y}]:[]});
   await touch("touchStart",x);for(let i=1;i<7;i++)await touch("touchMove",x+i*9);await touch("touchEnd",0);
   check(await p.evaluate(()=>scene.camera.x!==469000),"Touch pans the terrain");
   await click("#fit");
 }
 await p.waitForTimeout(200);
 const r0=await p.evaluate(()=>{const r=scene.renderer,frame=$("scene").getBoundingClientRect(),t=[];
  for(let a=.26;a<.8;a+=.055)for(let b=.25;b<.74;b+=.06){
   const x=a*frame.width,y=b*frame.height,p=r.pick(x,y);
   if(!p)continue;
   const q=r.project(p.x,p.y);if(q)t.push(Math.hypot(q.x-x,q.y-y));
  }
  return {n:t.length,max:Math.max(...t)};
 });
 report.aligned.push(r0);check(r0.n>15&&r0.max<.03,"Terrain ray-to-pixel registration");
 await mode("support");await shot("support");check((await q("#legend").innerText()).includes("103,695"),"Support counts match S01");
 await mode("lisa");check(await p.locator('.dot3').count()>20,"Visible LISA symbols on surface");await shot("lisa");
 await mode("unit");await click("#moreLayers");await audit(p,id+"layers3d");await click('[data-layer="satellite"]');await p.waitForFunction(()=>view.ready);await shot("optical");
 await click("#locate");await q("#placeQuery").fill("Karabuk");await click("#jumpResults button");
 await p.waitForFunction(()=>!!scene.tile);await shot("opticalClose");
 check(await p.evaluate(()=>scene.renderer.meshStep===30&&scene.active),"Local 10 m texture on 30 m surface");
 await mode("unit");
 await click("#locate");await q("#placeQuery").fill("S0310");await click("#jumpResults button");
 await q("#siteReadout summary").waitFor();
 check((await q("#siteReadout").innerText()).includes('2,981')&&(await q("#listingCard").innerText()).includes("2,966"),"3D listing, held-out and reference values");
 if(w<700)await click("#mapReturn");
 await shot("location");await audit(p,id+"price3d");
 check(await p.evaluate(()=>!!document.querySelector(".picked3")),"Selected point follows terrain");
 await click("#flat");await ready();await shot("location2d");
 console.log("Centre offset (m)",w,await p.evaluate(()=>map.getCenter().distanceTo(state.selectedMarker.getLatLng())));
 check(await p.evaluate(()=>state.selectedMarker&&state.selection.sample_id==="S0310"&&map.getCenter().distanceTo(state.selectedMarker.getLatLng())<4),"Position survives 3D to 2D");
 await click("#backList");if(w<700)await p.evaluate(()=>window.scrollTo(0,0));
 await click("#fit");await click("#locate");await shot("jump");await audit(p,id+"jump");await q("#placeQuery").fill("Karabük");await key("Enter");await q("#jump").waitFor({state:"hidden"});await ready();
 await p.waitForTimeout(180);await shot("town");
 const verified=await p.evaluate(async()=>{
   const ll=map.getCenter(),u=projectSite(ll.lat,ll.lng),r=await readCell(ll.lat,ll.lng,state.zone);
   return {error:Math.hypot(r.x-u.x,r.y-u.y),code:detail.codes[r.row*563+r.column],expected:1+ctx.cuts.filter(c=>r.index>=c).length+(r.limited?8:0)};
 });
 check(verified.error<.01&&verified.code===verified.expected,"UTM projection and active price class agree with the server");
 await click("#moreLayers");await q("#tint").focus();await key("Home");await p.waitForTimeout(120);
 check(await p.evaluate(()=>detail.loaded.paint.style.opacity==="0"),"Zero opacity hides colour");
 await click("#autoTint");await click("#closeLayers");
 check(await p.evaluate(()=>+detail.loaded.paint.style.opacity<.5&&+detail.loaded.paint.style.opacity>0),"Auto restores street visibility");
 await click("#compare");await q("#handle").waitFor();await p.waitForFunction(()=>!!detail.loaded?.split);await shot("compareDetail");await click("#compare");await ready();
 for(const zoom of [10.5,11,12,13,14,15,16,17,18,19]){
  await p.evaluate(z=>{map.setView([41.19554,32.62312],z,{animate:false});},zoom);await ready();
  const result=await p.evaluate(()=>({n:detail.loaded.features.length,buildings:detail.loaded.features.filter(f=>f.properties.kind==="building").length,
   opacity:+detail.loaded.paint.style.opacity,viewport:map.getSize().x,sheet:detail.loaded.paint.clientWidth,width:document.documentElement.scrollWidth,
   g:map.getZoom()}));report.zooms[id+zoom]=result;
  check(result.g===zoom&&result.n>0&&result.sheet===result.viewport&&result.width<=w&&((zoom<15&&!result.buildings)||zoom>=15),"Local detail at "+zoom);
  if([10.5,12,14,15,16,17,19].includes(zoom))await shot("z"+zoom);
 }
 check(await q("#plus").isDisabled(),"Zoom limit communicated");
 await click("#minus");await ready();await audit(p,id+"street");
 const before=await p.evaluate(()=>map.getZoom());await sky();await click("#flat");await ready();
 check(before===await p.evaluate(()=>map.getZoom()),"Close view restores prior 2D scale");
 await p.route("**/api/display/vectors?*",r=>r.fulfill({status:503,body:"Unavailable"}),{times:1});
 await click("#minus");await q("#retryDetail").waitFor();await click("#retryDetail");await ready();
 check(!await q("#retryDetail").isVisible(),"Retry after vector interruption");
 await click("#fit");
 await sky();await click("#locate");await q("#placeQuery").fill("Karabük");await key("Enter");
 await p.waitForTimeout(350);await mode("index");await q("#scene").focus();await key("Enter");await q("#quoteOutput").waitFor();
 check((await q("#quoteOutput").innerText()).includes("TL/m²"),"Terrain selection reaches full model");
 await p.evaluate(()=>{const ext=scene.renderer.gl.getExtension('WEBGL_lose_context');if(ext)ext.loseContext();});await p.waitForFunction(()=>!scene.active);
 check(await q("#map").isVisible()&&(await q("#mapStatus").innerText()).includes("lost"),"Context loss returns to the 2D view");
}
(async()=>{
 const b=await chromium.launch({executablePath:process.argv[2],headless:true});
 try{
   for(const [w,h] of [[1440,900],[390,844]]){
     const p=await open(b,w,h);await run(p,w);await p.close();
   }
   for(const fail of ["noGPU","noData"]){
     const p=await open(b,1280,720,fail);await p.locator("#oblique").click();await p.locator("#mapStatus").waitFor();await p.screenshot({path:path.join(out,fail+".png")});
     ok(await p.locator("#map").isVisible()&&(await p.locator("#flat").getAttribute("aria-pressed"))==="true",fail+" fallback");
     await p.locator('[data-layer="index"]').click();await p.waitForFunction(()=>view.ready&&state.layer==='index');await p.close();
   }
   ok(!report.unexpected.length&&!report.external.length,"Only local requests and injected failures");
   ok(Object.values(report.audits).every(a=>a.length===0),"No detected violations in targeted accessibility scans");
   console.log(report.checks.length,"checks",Object.keys(report.audits).length,"audits");
 }finally{
  console.log(report.checks.at(-1),report.unexpected,report.external);
  fs.writeFileSync(path.join(out,'scale.json'),JSON.stringify(report,null,2));await b.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1});
