// Local rendering and interaction audit for the atlas sheet, using the demo only.
// Arguments match browser.cjs. No browser profile, auth or third-party requests are allowed.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require("playwright");
const root="http://127.0.0.1:"+(process.argv[5]||"8458"),out=path.resolve(process.argv[4]||"qa/browser");
const axe=fs.readFileSync(process.argv[3],"utf8");
fs.mkdirSync(out,{recursive:true});
const report={runs:{},checks:[],audits:{},unexpected:[],external:[],faults:[]};
function ok(test,label){assert(test,label);report.checks.push(label);}
const shot=(p,id)=>p.screenshot({path:path.join(out,id+".png")});
async function ready(p){
  await p.locator("#mapCanvas[aria-busy=false]").waitFor({state:"attached"});
  await p.waitForFunction(()=>!document.querySelector("#locator").hidden);
  await p.locator("#mapLoading").waitFor({state:"hidden"});
  await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(135);
}
async function open(browser,w,h,reduce=true){
  const p=await browser.newPage({viewport:{width:w,height:h},hasTouch:w<=850,isMobile:w<700,
    reducedMotion:reduce?"reduce":"no-preference",locale:"en-GB"});
  p.setDefaultTimeout(15000);
  await p.route("**/*",r=>{
    const url=r.request().url();
    if(url.startsWith(root+"/")||url.startsWith("data:")||url.startsWith("blob:"))return r.continue();
    report.external.push(new URL(url).hostname);return r.abort();
  });
  p.on("pageerror",e=>report.unexpected.push(e.message));
  p.on("console",e=>{
    if(e.type()!=="error")return;
    if(e.text().includes("503")||e.text().includes("ERR_FAILED"))return;
    report.unexpected.push(e.text().slice(0,150));
  });
  p.on("response",r=>{
    if(r.status()>=400){
      const name=new URL(r.url()).pathname;
      if(r.status()===503&&["/api/layer/terrain.png","/api/layer/satellite.png"].includes(name))report.faults.push(name);
      else report.unexpected.push([r.status(),name]);
    }
  });
  await p.goto(root,{waitUntil:"networkidle"});await ready(p);
  assert((await p.locator("#dataMode").innerText()).includes("Simulated"));
  await p.evaluate(axe);return p;
}
async function audit(p,name){
  const r=await p.evaluate(async()=>{
    const result=await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});
    return {rulesPassed:result.passes.length,failed:result.violations.map(v=>({id:v.id,n:v.nodes.length,sample:v.nodes.slice(0,2).map(n=>[n.target,n.failureSummary])})),
      overflow:document.documentElement.scrollWidth>innerWidth+1};
  });
  report.audits[name]=r;
  if(r.failed.length||r.overflow)console.log(name,JSON.stringify(r).slice(0,1200));
  ok(!r.overflow,name+" fits the page");
}
async function measure(p,key,initial=true){
  const d=await p.evaluate(()=>{
    const el=id=>document.querySelector(id),rect=e=>e.getBoundingClientRect();
    const visible=s=>Array.from(document.querySelectorAll(s)).filter(e=>rect(e).width>1&&rect(e).height>1&&getComputedStyle(e).visibility==="visible");
    function collision(items){
      const boxes=items.map(rect);
      for(let i=0;i<boxes.length;i++)for(let j=0;j<i;j++){
        const a=boxes[i],b=boxes[j];
        if(Math.min(a.right,b.right)>Math.max(a.left,b.left)+.75&&Math.min(a.bottom,b.bottom)>Math.max(a.top,b.top)+.75)
          return [items[i].textContent.trim().slice(0,22),items[j].textContent.trim().slice(0,22)];
      }
      return null;
    }
    const clips=visible(".result-bar,.list-row,.map-tools,#statusBar,.mast,#legend,.row-guide,.filter-head,.key-head,.scale-list li,#sideScroll,.academic").filter(e=>{
      if(e.closest(".scale-list")&&e.closest(".scale-list").offsetWidth<5)return false;
      return e.scrollWidth>e.clientWidth+1;
    }).map(e=>e.id||e.className);
    const marks=visible(".rankPin");
    const hiddenLabels=visible(".scale-ticks span").map(el=>el.textContent);
    return {overflow:document.documentElement.scrollWidth-innerWidth, clips, marks:marks.map(el=>Number(el.textContent)),
      numberOverlap:collision(marks),ticksOverlap:collision(visible(".scale-ticks span")),
      places:visible(".place:not(.external) span").map(el=>el.textContent),labelOverlap:collision(visible(".place span,.rankPin")),
      tickCount:hiddenLabels.length,counts:el("#resultCount").textContent,
      visibleRows:visible(".list-row").filter(e=>rect(e).top<innerHeight).length,
      firstRowY:Math.round(rect(el(".list-row")).top),mapArea:[el("#map").offsetWidth,el("#map").offsetHeight],
      legend:el("#legend").dataset.view,stamp:el("#coverageLink").innerText,
      frameLabels:el("#graticule").querySelectorAll("text").length,
      coords:el("#coordinates").textContent.trim(),methods:el("#sources").offsetWidth};
  });
  report.runs[key]=d;
  console.log(key,JSON.stringify([d.clips,d.mapArea,d.marks.length,d.places.length,d.firstRowY,d.labelOverlap]));
  ok(d.overflow<=1&&!d.clips.length,key+" no horizontal clipping");
  if(initial){
    ok(d.marks.length>=3&&d.marks.every((id,i)=>id===i+1)&&!d.numberOverlap,key+" unique consecutive visible ranks");
    ok(d.frameLabels>1&&d.legend==="unit"&&d.counts==="420 matches"&&d.stamp.includes("65.8%"),key+" study area and real legend");
    ok(!d.labelOverlap&&!d.ticksOverlap&&[0,6].includes(d.tickCount),key+" legible ticks, symbols and place labels");
  }
}
async function phone(p){
  const q=s=>p.locator(s),tap=s=>q(s).first().tap();
  const cdp=await p.context().newCDPSession(p);
  const drag=async (dx,dy)=>{
    const b=await q("#map").boundingBox(),x=b.x+b.width*.48,y=b.y+b.height*.68;
    for(let i=0;i<=10;i++){
      await cdp.send("Input.dispatchTouchEvent",{type:i?"touchMove":"touchStart",touchPoints:[{x:x+dx*i/10,y:y+dy*i/10,id:1}]});
      await p.waitForTimeout(22);
    }
    await cdp.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await p.waitForTimeout(480);
  };
  const before=await q("#coordinates").innerText();
  await drag(0,-115);
  ok(await p.evaluate(()=>scrollY>55)&&(await q("#coordinates").innerText())===before,"Swiping across the map scrolls the page by default");
  await p.evaluate(()=>window.scrollTo(0,0));await tap("#dragToggle");
  await drag(68,1);
  ok((await q("#coordinates").innerText())!==before&&await p.evaluate(()=>scrollY===0),"One-finger pan moves the view when enabled");
  await tap("#fit");await ready(p);await cdp.detach();
  ok(await q("#dragToggle").getAttribute("aria-pressed")==="false","Fit restores normal page scrolling");
  ok(await q("#mapStatus").isHidden(),"Restored view clears the old gesture message");
  await tap("#toggleFilters");ok(await q("#filters").isVisible(),"Touch expands filter fields");
  await q("#budget").fill("1");await q("#filters input").first().blur();
  await q("#resetEmpty").scrollIntoViewIfNeeded();
  ok(await q("#resetEmpty").isVisible()&&!(await q(".rankPin").count()),"Restrictive budget removes map ranks and gives a reset");
  await shot(p,"mobileEmpty");await audit(p,"empty");
  await tap("#resetEmpty");await q("#minArea").fill("900");await q("#maxArea").fill("120");
  ok((await q(".empty").innerText()).includes("exceeds"),"Reversed area range is explained");
  await tap("#clear");await tap("#toggleFilters");await ready(p);
  await tap("#moreLayers");await audit(p,"touchLayers");await shot(p,"mobileLayers");
  await tap("#lines");ok(await q("#graticule text").count()===0,"Graticule can be hidden");
  await tap("#lines");await tap("#closeLayers");
  await tap("#coverageLink");await ready(p);
  ok((await q("#legend").innerText()).includes("103,695"),"Mobile warning opens the coverage map");
  await shot(p,"mobileCoverage");
  await tap("[data-layer=unit]");await ready(p);
  await tap("#compare");await q("#handle").waitFor();
  await shot(p,"mobileCompare");await audit(p,"touchCompare");
  await tap("#compare");await tap("#sources");
  ok((await q("#methods").innerText()).includes("Simulated asking prices"),"Mobile source notes identify simulated prices");
  await audit(p,"mobileNotes");await shot(p,"mobileNotes");await tap("#methodsClose");
  await tap(".list-row");await q("#siteReadout details").waitFor();
  await p.waitForFunction(()=>Math.abs(document.querySelector(".side").getBoundingClientRect().top)<3);
  await shot(p,"mobileCheck");await audit(p,"mobileCheck");
  ok(await q("#checkTitle").evaluate(e=>e===document.activeElement),"Selection hands focus to its heading");
  await tap("#siteReadout summary");
  ok((await q("#siteReadout").innerText()).includes("UTM 36N"),"Touch exposes cell centre and metric coordinates");
  await tap("#mapReturn");await p.waitForTimeout(350);
  ok(await q("#mapStage").evaluate(e=>Math.abs(e.getBoundingClientRect().top)<3),"Return to map restores geographic context");
  await tap("#backList");await p.waitForTimeout(200);
  ok(await p.evaluate(()=>document.activeElement.dataset.row==="0"),"List return restores focus to the prior row");
  await tap("[data-page=evidence]");await shot(p,"mobileEvidence");await audit(p,"phoneEvidence");
  await tap("[data-page=update]");await tap("#schema summary");await audit(p,"phoneSchema");
  await shot(p,"mobileSchema");
}

async function desktop(p){
  const q=s=>p.locator(s),click=s=>q(s).first().click(),focus=()=>p.evaluate(()=>document.activeElement.id);
  const key=s=>p.keyboard.press(s);
  await q("#sources").focus();await key("Enter");
  ok(await focus()==="methodsClose","Dialog starts at its close control");
  await audit(p,"sourceNotes");await shot(p,"sources");
  await click("#methodData summary");await audit(p,"classTable");
  const total=await q("#methodData tbody tr td:nth-child(3)").evaluateAll(a=>a.map(e=>Number(e.textContent.replaceAll(",",""))).reduce((x,y)=>x+y,0));
  ok(total===157631,"Accessible class table counts the entire exported grid");
  await q("#methodData table").scrollIntoViewIfNeeded();await shot(p,"breaks");
  await key("Escape");ok(await focus()==="sources","Map notes return keyboard focus");
  await q("#compare").focus();await key("Enter");await q("#handle").waitFor();
  ok(await focus()==="handle","Comparison keyboard entry");
  await key("ArrowRight");ok(await q("#handle").getAttribute("aria-valuenow")==="55","Five percent keyboard split");
  await key("Home");ok(await q("#handle").getAttribute("aria-valuenow")==="10","Comparison minimum");
  ok(await q("#handle").evaluate(e=>{const b=e.getBoundingClientRect();return e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2));}),"Handle is reachable beside the legend");
  await key("End");ok(await q("#handle").getAttribute("aria-valuenow")==="90","Comparison maximum");
  const bar=await q("#handle").boundingBox(),m=await q("#map").boundingBox();
  await p.mouse.move(bar.x+bar.width/2,bar.y+bar.height/2);await p.mouse.down();
  await p.mouse.move(m.x+m.width*.57,bar.y+bar.height/2,{steps:10});await p.mouse.up();
  ok(await q("#handle").getAttribute("aria-valuenow")==="57","Pointer drag updates split");
  const aligned=async()=>p.evaluate(()=>{
    const e=document.querySelector(".leaflet-comparison-pane img"),b=e.getBoundingClientRect(),a=document.querySelector("#splitBar").getBoundingClientRect();
    const pct=Number(e.style.clipPath.match(/([\d.]+)%/g)?.at(-1)?.replace("%",""));
    return Math.abs(a.x+a.width/2-b.x-b.width*pct/100)<1.2;
  });
  ok(await aligned(),"Satellite wipe follows handle in pixels");
  await p.mouse.move(25,25);await shot(p,"compare");await audit(p,"desktopCompare");
  const initial=await q("#graticule").textContent();
  await click("#plus");await p.waitForTimeout(220);
  ok(await aligned()&&(await q("#graticule").textContent())!==initial,"After zoom both the split and geographic frame update");
  await q("#map").focus();await key("ArrowLeft");await p.waitForTimeout(400);
  ok(await aligned(),"Keyboard pan keeps imagery registered");
  await key("Escape");ok(await focus()==="compare"&&!await q("#handle").isVisible(),"Escape closes comparison and returns focus");
  await click("#fit");await ready(p);
  const probe=p.waitForResponse(r=>r.url().includes("/api/probe?"));
  await p.mouse.move(m.x+m.width*.50,m.y+m.height*.54);
  const cell=await (await probe).json();await p.waitForTimeout(230);
  const text=await q("#inspection").innerText();
  ok(cell.status==="cell"&&text.includes(Math.round(cell.unit).toLocaleString("en-GB")+" TL/m²"),"Live readout matches sampled saved value");
  await shot(p,"probe");
  await p.mouse.move(m.x+m.width*.02,m.y+m.height*.55);await p.waitForTimeout(420);
  ok((await q("#inspection").innerText()).includes("Outside"),"Out-of-area readout does not show a zero");
  await p.mouse.move(38,30);
  await click("#moreLayers");await audit(p,"desktopLayers");await shot(p,"layers");await key("Escape");
  await click("[data-layer=lisa]");await ready(p);await q("#budget").fill("1000000");
  const n=await q(".classes b").evaluateAll(a=>a.reduce((x,e)=>x+Number(e.textContent),0));
  ok(n>0&&n<420&&n===parseInt(await q("#resultCount").innerText()),"Filtered local cluster totals match visible listings");
  await shot(p,"lisaSubset");await audit(p,"filteredLISA");await click("#clear");
  await click("[data-layer=unit]");await ready(p);
  await q(".list-row").first().hover();ok(await q(".rankPin.hot").first().innerText()==="1","Hover links first ask to rank 1");
  await click("#loadMore");ok(await q(".list-row").count()===32&&await p.evaluate(()=>document.activeElement.dataset.row==="12"),"Progressive results move focus to the new batch");
  await q(".list-row").first().scrollIntoViewIfNeeded();await q(".rankPin").first().focus();await key("Enter");
  await q("#siteReadout summary").waitFor();
  ok((await q("#selectionTag").innerText()).includes("S0310"),"Keyboard opens same top-ranked sample");
  await click("#siteReadout summary");await shot(p,"selectedCell");
  ok((await q("#siteReadout").innerText()).includes("cell centre"),"Reference cell is distinct from the held-out check");
  await click("#backList");await click("#fit");await ready(p);
  await q(".rankPin").first().focus();await key("Space");await q("#siteReadout summary").waitFor();
  ok((await q("#selectionTag").innerText()).includes("S0310"),"Space also activates a focused rank");
  await click("#backList");await click("#fit");await ready(p);
  await click("#exportOpen");await audit(p,"exportDialog");await key("Escape");
  ok(await focus()==="exportOpen","Export dialog returns focus");
  await click("[data-page=evidence]");
  ok(await q(".obs circle").count()===420,"Validation chart plots one held-out prediction per row");
  await click("[data-action=coverage]");await ready(p);
  await click("[data-layer=unit]");await ready(p);
  // Exercise UI recovery with declared, local-only failures. A new request must recover.
  const failure=async r=>r.fulfill({status:503,body:"Unavailable for local fault test"});
  await p.route("**/api/layer/terrain.png*",failure,{times:1});
  await click("#moreLayers");await click("[data-layer=terrain]");await q("#mapFailure").waitFor();
  ok(await q("#retry").isVisible()&&!(await q(".rankPin").count()),"No stale surface or ranks after a map image failure");
  await shot(p,"mapError");await audit(p,"imageFailure");
  await click("#retry");await ready(p);ok((await q("#legend").innerText()).includes("Elevation"),"Retry restores the failed layer");
  await shot(p,"terrain");
  await p.route("**/api/layer/satellite.png*",failure,{times:1});
  await click("#compare");await q("#mapStatus").waitFor();
  ok((await q("#mapStatus").innerText()).includes("unavailable")&&!(await q("#handle").isVisible()),"Comparison failure preserves main layer");
  await q("#zone").selectOption("Ticaret");await ready(p);
  let gotoNext;
  const hold=new Promise(r=>{gotoNext=r});
  await p.route("**/api/layer/unit.png*",async r=>{await hold;await r.continue()},{times:1});
  const request=p.waitForRequest(r=>r.url().includes("/api/layer/unit.png")&&r.url().includes("Ticaret"));
  await click("[data-layer=unit]");await request;
  ok((await q("#mapLoading").innerText()).includes("Preparing"),"Loading feedback during a delayed image");
  await shot(p,"loading");
  await click("[data-layer=index]");await ready(p);
  const staleResponse=p.waitForResponse(r=>r.url().includes("/api/layer/unit.png")&&r.url().includes("Ticaret"));
  gotoNext();await (await staleResponse).finished();
  await q(".leaflet-imagery-pane img[src*='unit.png']").waitFor({state:"detached",timeout:4000});
  ok((await q("#legend").innerText()).includes("Median = 100")&&await q(".leaflet-imagery-pane img[src*='index.png']").count()===1&&!(await q(".leaflet-imagery-pane img[src*='unit.png']").count()),"Slow earlier layer cannot overwrite a newer selection");
  await q("#zone").selectOption("Turizm");await q("#zone").selectOption("Sanayi");await q("#zone").selectOption("Konut");await ready(p);
  ok((await q("#legend").innerText()).includes("Konut")&&(await q(".list-row").first().innerText()).includes("Konut"),"Rapid zoning changes keep the final grid and list in sync");
}
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.argv[2],args:["--disable-background-networking","--disable-extensions"]});
  report.browser=browser.version();
  try{
    const sizes=[[320,740],[375,812],[390,844],[768,1024],[844,390],[851,768],[1024,768],[1280,720],[1366,768],[1920,1080],[1440,900]];
    for(const [w,h] of sizes.filter(([w])=>!process.argv[6]||w===Number(process.argv[6]))){
      const id=`${w}x${h}`,p=await open(browser,w,h,w!==390);
      await measure(p,id);await shot(p,"view"+id);
      await audit(p,id);
      if(w===390)await phone(p);
      if(w===1440)await desktop(p);
      await p.close();
    }
    ok(report.external.length===0,"No external requests");
    ok(report.faults.length===(!process.argv[6]||process.argv[6]==="1440"?2:0)&&!report.unexpected.length,"Only the two intentional image failures");
    ok(!Object.values(report.audits).some(a=>a.failed.length),"No automated accessibility violations in tested states");
    console.log("Checks",report.checks.length,"audits",Object.keys(report.audits).length);
  }finally{
    fs.writeFileSync(path.join(out,"interaction.json"),JSON.stringify(report,null,2));await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
