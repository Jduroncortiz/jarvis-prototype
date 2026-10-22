const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const B='http://127.0.0.1:8093',out='.validation/web-efficiency';fs.mkdirSync(out,{recursive:true});
async function api(page,path,body){return page.evaluate(async({path,body})=>{const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json',...(body===undefined?{}:{'X-CSRF-Token':jarvisCSRF})},body:body===undefined?undefined:JSON.stringify(body)});return {status:r.status,data:await r.json()}},{path,body})}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{for(const [width,height] of [[1280,900],[390,844]]){
 const context=await browser.newContext({viewport:{width,height},isMobile:width<500,hasTouch:width<500}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(B+'/login');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(B+'/');await page.waitForFunction(()=>typeof jarvisCSRF!=='undefined'&&!!jarvisCSRF);
 const cid=(await api(page,'/api/conversations',{title:'Búsqueda sintética'})).data.id;
 assert.equal((await api(page,'/api/conversations/'+cid+'/options',{web_mode:'automatic'})).status,200);
 await page.evaluate(id=>sessionStorage.setItem('jarvis-conversation',id),cid);await page.reload();await page.waitForFunction(id=>selected===id&&!document.querySelector('#send').disabled,cid);
 await page.locator('#message').fill('Me interesa conocer los planes de la agencia espacial, no su historia');await page.locator('#send').click();await page.waitForFunction(()=>!document.querySelector('#send').disabled);
 assert.equal(await page.locator('#history .turn').count(),2);const turn=page.locator('#history .turn').last(),reply=await turn.locator('.content').innerText();assert(reply.includes('Contenido sintetico de prueba NASA Artemis'));assert(reply.includes('[[1]]'));assert(!reply.includes('https://'));
 const links=turn.locator('.evidence a');assert(await links.filter({hasText:'[1]'}).count(),await turn.locator('.evidence').innerText());
 await turn.locator('.diagnostics').evaluate(e=>e.open=true);const diagnostic=JSON.parse(await turn.locator('.diagnostics pre').innerText());assert.equal(diagnostic.resolution.counts.steps,2);assert.equal(diagnostic.resolution.counts.inferences,3);assert(diagnostic.metrics);assert(diagnostic.metrics.first_text_seconds>=0);assert.equal(diagnostic.metrics.outcome,'stop');
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.screenshot({path:`${out}/${width}.png`,fullPage:true});
 await page.reload();await page.waitForFunction(()=>!document.querySelector('#send').disabled);assert.equal(await page.locator('#history .turn').last().locator('.content').innerText(),reply);assert.deepEqual(errors,[]);await context.close();console.log(`web efficiency ${width}: citations, private metrics, reload, layout OK`);
}}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
