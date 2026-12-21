// Local synthetic workflow only. Uses a disposable browser context and refuses external network requests.
// Set NODE_PATH to the existing Playwright modules. Pass paths to a local Chromium browser and axe.min.js.
const fs=require("fs"),path=require("path"),assert=require("node:assert/strict");
const {chromium}=require("playwright");
const out=path.resolve(process.argv[4]||"qa/browser");
fs.mkdirSync(out,{recursive:true});
const root="http://127.0.0.1:"+(process.argv[5]||"8458");
const axe=fs.readFileSync(process.argv[3],"utf8");
const expected=[],errors=[],external=[],checks=[],audits={},perf={},flows=[];
const check=(label,condition)=>{assert(condition,label);checks.push(label);console.log("OK",label);};
const shot=async(page,tag)=>page.screenshot({path:path.join(out,tag+".png")});
const pause=async(page)=>{
 await page.waitForLoadState("networkidle");
 await page.locator("#mapLoading").waitFor({state:"hidden",timeout:20000});
 await page.waitForTimeout(150);
};
async function newPage(browser,width,height){
 const page=await browser.newPage({viewport:{width,height},reducedMotion:"reduce",acceptDownloads:true});
 await page.route("**/*",route=>{
   const u=route.request().url();
   if(u.startsWith(root+"/")||u.startsWith("data:")||u.startsWith("blob:"))return route.continue();
   external.push(new URL(u).hostname);return route.abort();
 });
 page.on("pageerror",e=>errors.push(e.message));
 page.on("response",r=>{if(r.status()>=400){
   let p=new URL(r.url()).pathname;
   (r.status()===400&&["/api/value","/api/validate"].includes(p)?expected:errors).push([r.status(),p]);
 }});
 page.on("console",m=>{if(m.type()==="error"&&!m.text().includes("400 (BAD REQUEST)")&&!m.text().includes("400 (Bad Request)"))errors.push(m.text().slice(0,120));});
 await page.addInitScript(()=>{
  window.__paint={cls:0};
  new PerformanceObserver(list=>{for(const e of list.getEntries())if(!e.hadRecentInput)window.__paint.cls+=e.value}).observe({type:"layout-shift",buffered:true});
  new PerformanceObserver(list=>{for(const e of list.getEntries())window.__paint.lcp=e.startTime}).observe({type:"largest-contentful-paint",buffered:true});
 });
 await page.goto(root,{waitUntil:"networkidle"});
 await page.locator("#resultCount").getByText("420 matches").waitFor({timeout:20000});
 await page.evaluate(()=>document.fonts.ready);
 await page.waitForTimeout(320);
 assert((await page.locator("#dataMode").innerText()).includes("Simulated"),"Refusing to run on private inputs");
 await page.evaluate(axe);
 return page;
}
async function audit(page,name){
 let b=await page.evaluate(async()=>{
  const a=await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});
  return {overflow:document.documentElement.scrollWidth>innerWidth+1,passes:a.passes.length,failed:a.violations.map(v=>({id:v.id,impact:v.impact,n:v.nodes.length,sample:v.nodes.slice(0,3).map(n=>[n.target,n.failureSummary])}))};
 });
 audits[name]=b;
 console.log("axe",name,JSON.stringify(b.failed).slice(0,750));
 check(name+" fits viewport",!b.overflow);
}
async function download(page,selector,filename){
 const [dl]=await Promise.all([page.waitForEvent("download"),page.locator(selector).click()]);
 const p=path.join(out,filename||dl.suggestedFilename());await dl.saveAs(p);assert(fs.statSync(p).size>12);return p;
}
async function flow(page,browser){
 const loc=s=>page.locator(s),click=async s=>loc(s).click(),val=async s=>loc(s).innerText();
 await page.keyboard.press("Tab");check("Keyboard skip link",await page.evaluate(()=>document.activeElement.classList.contains("skip")));
 await page.keyboard.press("Tab");check("Keyboard navigation reaches Explore",await page.evaluate(()=>document.activeElement.dataset.page==="explore"));
 await click('[data-layer="index"]');await pause(page);
 check("Median-normalised index",(await val("#legend")).includes("Median = 100"));
 await shot(page,"index");
 await click('[data-layer="support"]');await pause(page);check("Caution layer",(await val("#legend")).includes("flagged"));await shot(page,"coverage");
 await click('[data-layer="lisa"]');await pause(page);check("Local Moran classes",(await val("#legend")).includes("Local price"));await shot(page,"lisa");
 await click("#moreLayers");await click('[data-layer="satellite"]');await pause(page);check("Dated satellite",(await val("#legend")).includes("9 Sep 2026"));await shot(page,"satellite");
 await click("#moreLayers");await click('[data-layer="terrain"]');await pause(page);check("Relief map",(await val("#legend")).includes("Elevation"));
 await click("#moreLayers");await click("#roads");await click("#places");await click("#showPins");await click("#allPoints");await page.keyboard.press("Escape");
 check("Layer options and escape",await loc("#layerMenu").isHidden());
 await click('[data-layer="unit"]');await pause(page);await click("#plus");await click("#minus");await click("#fit");
 await loc("#budget").fill("1");check("Empty budget result",(await val("#resultCount")).startsWith("0 "));
 await loc("#budget").fill("2500000");await loc("#minArea").fill("350");await loc("#maxArea").fill("1200");
 await loc("#zone").selectOption("Ticaret");await loc("#valueClass").selectOption("high");await loc("#sort").selectOption("discount");
 await pause(page);
 await page.waitForFunction(()=>document.getElementById("legend").textContent.includes("Ticaret"),null,{timeout:12000});
 const count=parseInt(await val("#resultCount"));
 check("Combined area, zone, budget and value-class filter",count>0&&count<420&&(await val("#results")).includes("Ticaret")&&(await val("#legend")).includes("Ticaret"));
 await shot(page,"filters");
 await click("#clear");await pause(page);
 await click("#moreLayers");await click("#showPins");await click("#places");await click("#allPoints");await click("#roads");await page.keyboard.press("Escape");
 await click(".rankPin >> nth=0");await pause(page);
 check("Marker opens held-out check",await loc("#listingCard").isVisible()&&(await val("#listingCard")).toLowerCase().includes("held-out"));
 await shot(page,"parcel");
 await click("#quote button");await pause(page);check("Full model estimate",await loc("#quoteOutput").isVisible());
 await loc("#newEmsal").fill("2");await click("#scenario button");await pause(page);
 check("Building scenario",(await val("#scenarioResult")).includes("total changes"));
 await loc("#effectPanel").scrollIntoViewIfNeeded();await shot(page,"scenario");
 await audit(page,"scenario");
 const quote=JSON.parse(fs.readFileSync(await download(page,"#downloadQuote","quote.json"),"utf8"));
 check("Non-zero scenario, SHAP additivity and honest label",quote.r.scenario.delta!==0&&quote.r.effects.length===25&&Math.abs(quote.r.base+quote.r.effects.reduce((v,e)=>v+e.tl,0)-quote.r.unit)<.05&&quote.mode==="simulation");
 await click("#pinTest summary");
 await loc("#pinTest").evaluate(t=>t.scrollIntoView({block:"center"}));await pause(page);
 check("Pin sensitivity, 24 shifts and stable verdict",quote.r.position.rings.length===3&&quote.r.position.rings.every(r=>r.changed===0)&&(await val("#pinTest")).includes("all 24 nearby points"));
 await audit(page,"position");await shot(page,"position");
 await loc("#newEmsal").fill("1.1");
 const cleared=JSON.parse(fs.readFileSync(await download(page,"#downloadQuote","base_only.json"),"utf8"));
 check("Edited scenario removes obsolete exported estimate",!cleared.r.scenario&&!cleared.data.new_emsal);
 await loc("#lat").fill("38");await click("#quote button");await loc("#checkError").waitFor({state:"visible"});
 check("Outside point rejected",(await val("#checkError")).includes("outside"));
 await click("#backList");await click("#fit");await pause(page);await click("#moreLayers");await click("#showPins");await page.keyboard.press("Escape");
 const box=await loc("#map").boundingBox();
 await page.mouse.click(box.x+box.width*.5,box.y+box.height*.52);
 await loc("#quoteOutput").waitFor({state:"visible",timeout:9000});
 check("Arbitrary map click resolves local features",(await val("#checkHelp")).includes("TL/m²"));
 await loc("#ask").fill("950000");await click("#quote button");await pause(page);
 check("Manual buyer check",/Fair|Underpriced|Overpriced/.test(await val("#quoteOutput")));
 await click("#exportOpen");
 const csv=fs.readFileSync(await download(page,"#dlPoints","points.csv"),"utf8");
 check("CSV rows and release-safe headers",csv.trim().split("\n").length===421&&!/\b(ilan_no|url|kimden)\b/.test(csv.split("\n")[0]));
 const tif=fs.readFileSync(await download(page,"#dlGrid","grid.tif"));check("GeoTIFF export",tif.length>100000&&tif.slice(0,2).toString()==="II");
 await download(page,'a[href="/api/export/model"]',"metrics.json");await click("#exportClose");
 await click('[data-page="evidence"]');await pause(page);await audit(page,"evidence");await shot(page,"model");
 await click("#bufferedCheck summary");
 check("Supplemental block transfer results", (await val("#bufferedCheck")).includes("XGBoost leads by 27.8") && (await val("#bufferedCheck")).includes("1,000 m"));
 await audit(page,"buffered");
 await click('[data-action="coverage"]');await pause(page);check("Evidence links back to map",await loc("#explore").isVisible());
 await click('[data-page="update"]');await pause(page);await audit(page,"lab");await shot(page,"lab");
 const sample=await download(page,'#templates a[href*="labels.csv?"]',"add.csv");
 await loc("#file").setInputFiles({name:"bad.csv",mimeType:"text/csv",buffer:Buffer.from("id,price\n1,5\n")});
 await click("#validate");await loc("#fileError").waitFor({state:"visible"});
 check("Malformed grid input shows validation error",(await val("#fileError")).includes("Missing columns")&&await loc("#train").isDisabled());
 await loc("#kind").selectOption("features");
 const features=await download(page,'#templates a[href*="features.geojson?"]',"features.geojson");
 await loc("#file").setInputFiles(features);await click("#validate");await page.waitForFunction(()=>!document.querySelector("#train").disabled);
 check("GeoJSON feature correction validation",(await val("#pendingStatus")).includes("3 valid"));
 await loc("#kind").selectOption("labels");await loc("#file").setInputFiles(sample);await click("#validate");await page.waitForFunction(()=>!document.querySelector("#train").disabled);
 check("CSV labels validated",(await val("#pendingStatus")).includes("432"));
 await click("#train");await loc("#trainProgress").waitFor({state:"visible"});
 const t=Date.now();
 const other=await browser.newContext();const b=await (await other.request.get(root+"/api/state")).json();
 check("Baseline available during training",b.summary.n===420);
 await page.locator("#seeUpdated").waitFor({state:"visible",timeout:160000});
 flows.push({update_seconds:(Date.now()-t)/1000});
 check("After version records, metrics and labels",/S02/.test(await val("#changes"))&&(await val("#changes")).includes("432"));
 check("A fresh version never reuses S01 sensitivity results",await loc("#bufferedCheck").count()===0);
 await shot(page,"trained");await click("#seeUpdated");await pause(page);
 check("New index and points visible",(await val("#resultCount")).includes("432")&&(await val("#legend")).includes("Median = 100"));
 const c=await (await other.request.get(root+"/api/state")).json();
 check("Different session still on original",c.summary.version==="S01"&&c.summary.n===420);await other.close();
 await click("#exportOpen");await download(page,'a[href="/api/export/model"]',"updated.json");await download(page,"#dlGrid","updated_grid.tif");await click("#exportClose");
 await click('[data-page="update"]');await click("#resetVersion");await click("#confirmReset");
 await page.waitForFunction(()=>document.getElementById("pendingStatus").textContent.includes("restored"));
 check("Original version restored",(await val("#updateVersion")).includes("S01"));
}
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.argv[2],args:["--disable-background-networking","--disable-extensions"]});
 try{
  for(const [width,height] of [[375,812],[768,1024],[1280,720],[1440,900]]){
    const page=await newPage(browser,width,height);
    perf[width]=await page.evaluate(()=>window.__paint);
    await shot(page,"start"+width);
    await audit(page,"map"+width);
    if(width===375){
      await page.locator(".list-row").first().click();await page.locator("#quote button").click();await page.locator("#quoteOutput").waitFor({state:"visible"});
      check("Mobile selection and estimation",await page.locator("#scenarioPanel").isVisible());
      await page.locator('[data-page="evidence"]').click();await audit(page,"mobile-evidence");
      await page.locator('[data-page="update"]').click();await audit(page,"mobile-lab");
    }
    if(width===1440)await flow(page,browser);
    await page.close();
  }
  check("No third-party requests during run",external.length===0);
  check("No unexpected page, console or network errors",errors.length===0);
  check("No detected WCAG A/AA violations",Object.values(audits).every(a=>a.failed.length===0));
 }finally{
  console.log("errors",errors,external);
  fs.writeFileSync(path.join(out,"browser.json"),JSON.stringify({checks,audits,errors,external,expected,perf,flows},null,2));
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1});
