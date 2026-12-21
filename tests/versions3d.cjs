// Use a fresh simulation session. Exercise filtering, actual fitting and restore while in terrain.
const { chromium }=require("playwright"), fs=require("node:fs"), path=require("node:path");
const assert=require("node:assert/strict");
const out=path.resolve(process.argv[4]||"qa/browser");
const url="http://127.0.0.1:"+(process.argv[5]||8458);
const log={checks:[],snapshots:[],errors:[]};
const test=(v,t)=>{assert(v,t);log.checks.push(t);};
(async()=>{
 const browser=await chromium.launch({executablePath:process.argv[2],headless:true});
 fs.mkdirSync(out,{recursive:true});
 try{
  const p=await browser.newPage({viewport:{width:1366,height:768},reducedMotion:"reduce"});
  p.on("pageerror",e=>log.errors.push(e.message));
  p.on("response",r=>{if(r.status()>=400)log.errors.push(new URL(r.url()).pathname);});
  await p.route("**/*",r=>{if(!r.request().url().startsWith(url+"/")){log.errors.push("External request");return r.abort();}return r.continue();});
  await p.goto(url,{waitUntil:"networkidle"});
  test((await p.locator("#dataMode").innerText()).includes("Simulated"),"Session starts in simulation");
  await p.evaluate(()=>{
   const upload=TerrainModel.prototype.updateGrid;
   TerrainModel.prototype.updateGrid=function(a){upload.call(this,a);window.lastGrid=a.slice();};
  });
  await p.click("#oblique");
  async function capture(version,group){
   await p.waitForFunction(([v,g])=>scene.active&&view.ready&&lastGrid&&db.summary.version===v&&state.group===g&&detail.gridKey.includes('group='+g)&&detail.gridKey.includes('v='+v),[version,group]);
   const record=await p.evaluate(async()=>{
    const a=window.lastGrid;
    const r=await fetch("/api/display/cells?"+detail.gridKey);
    const b=new Uint8Array(await r.arrayBuffer());
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",a)),c=>c.toString(16).padStart(2,"0")).join("");
    return {version:db.summary.version,group:state.group,rows:state.rows.length,revision:db.revision,
      equal:a.length===b.length&&a.every((v,i)=>b[i]===v)&&r.headers.get("X-Model-Version")===db.summary.version&&+r.headers.get("X-Model-Revision")===db.revision,
      masked:a.filter(k=>k&16).length,hash,gl:scene.renderer.gl.getError()};
   });
   log.snapshots.push(record);test(record.equal&&record.gl===0,version+" "+group+" GPU upload matches server bytes and version");
   return record;
  }
  const a=await capture("S01","all");
  await p.selectOption("#valueClass","high");const hi=await capture("S01","high");
  test(hi.hash!==a.hash&&hi.masked>0&&hi.rows>0&&hi.rows<a.rows,"High class mask and shortlist agree on restriction");
  await p.locator('.pin3').first().click();await p.locator("#listingCard").waitFor();
  test(await p.locator("#listingCard").isVisible(),"Filtered 3D marker opens a price check");
  await p.click("#backList");await p.click('[data-page="update"]');
  await p.locator("#file").setInputFiles(path.join(__dirname,"../data/demo/add_12_simulated.csv"));
  await p.click("#validate");await p.waitForFunction(()=>!document.querySelector("#train").disabled);await p.click("#train");
  await p.locator("#seeUpdated").waitFor({timeout:160000});await p.click("#seeUpdated");
  const b=await capture("S02","all");
  test(b.rows===432&&b.hash!==a.hash&&await p.locator("#scene").isVisible(),"Updated 3D index draws the 432-row version");
  await p.waitForTimeout(500);await p.screenshot({path:path.join(out,"updated3d.png")});
  await p.click('[data-page="update"]');await p.click("#resetVersion");await p.click("#confirmReset");
  await p.waitForFunction(()=>document.getElementById("pendingStatus").textContent.includes("restored"));
  await p.click('[data-page="explore"]');const c=await capture("S01","all");
  test(c.rows===420&&c.hash===a.hash&&c.revision===a.revision&&b.revision===a.revision+1,"Restoring S01 recovers identical class bytes and the original baseline revision");
  test(!log.errors.length,"Only successful local responses");
 }finally{fs.writeFileSync(path.join(out,"versions3d.json"),JSON.stringify(log,null,2));console.log(log.checks.length,log.checks.at(-1),log.errors);await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
