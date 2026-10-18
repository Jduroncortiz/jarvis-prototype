const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const phase=process.argv[2]||'before',out=path.resolve('.validation/ui-'+phase);fs.mkdirSync(out,{recursive:true});
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
for(const width of [1280,390]){
 const context=await browser.newContext({viewport:{width,height:900},recordVideo:{dir:out,size:{width,height:900}}}),page=await context.newPage();
 await page.goto('http://127.0.0.1:8093/login');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');
 await page.locator('#login button').click();await page.waitForURL('http://127.0.0.1:8093/');
 await page.route('**/api/session',async route=>{await new Promise(r=>setTimeout(r,700));await route.continue()});
 await page.route('**/api/settings',async route=>{await new Promise(r=>setTimeout(r,1100));await route.continue()});
 await page.addInitScript(()=>{window.layoutShifts=[];new PerformanceObserver(list=>{for(const e of list.getEntries())if(!e.hadRecentInput)window.layoutShifts.push(e.value)}).observe({type:'layout-shift',buffered:true})});
 const pages=phase==='before'?['/','/account','/models','/conversation']:['/','/settings/preferences','/settings/models','/conversation#voice'];
 const measurements=[];
 for(const [i,url] of pages.entries()){
  await page.goto('http://127.0.0.1:8093'+url);await page.waitForTimeout(2200);
  measurements.push({url,layoutShifts:await page.evaluate(()=>window.layoutShifts),horizontalOverflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth)});
  await page.screenshot({path:path.join(out,`${width}-${i}.png`),fullPage:true});
 }
 fs.writeFileSync(path.join(out,`${width}.json`),JSON.stringify(measurements,null,2));
 const video=page.video();await context.close();await video.saveAs(path.join(out,`${width}.webm`));console.log(phase,width,'captured');
}
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
