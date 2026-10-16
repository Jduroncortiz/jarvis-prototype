const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
for(const [width,height] of [[1280,900],[390,844]]){
 const context=await browser.newContext({viewport:{width,height}}),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8093/login');
 await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');
 await page.getByRole('button',{name:'Acceder',exact:true}).click();await page.waitForURL('http://127.0.0.1:8093/');
 await page.getByRole('button',{name:'Nueva conversación',exact:true}).click();
 await page.waitForFunction(()=>!document.querySelector('#send').disabled);
 await page.locator('.conversation-options').evaluate(el=>el.open=true);
 await page.locator('[name=deadline_mode]').selectOption('extended');await page.locator('[name=extended_timeout]').fill('180');
 await page.getByRole('button',{name:'Guardar para esta conversación'}).click();await page.getByText('Opciones guardadas',{exact:true}).waitFor();
 await page.locator('#message').fill('Escribe un poema sobre el mar.');await page.locator('#send').click();
 await page.waitForFunction(()=>!document.querySelector('#send').disabled);
 assert.equal(await page.locator('#history .turn').last().locator('.content').innerText(),'El mar respira despacio.');
 assert.equal(await page.locator('#history .turn').count(),2);
 const saved=await page.evaluate(async()=>api('/api/conversations/'+selected));
 assert.equal(saved.web_runs.at(-1).evidence.generation.attempts.length,2);
 await page.locator('[name=length_mode]').selectOption('manual');await page.locator('[name=manual_tokens]').fill('192');
 await page.getByRole('button',{name:'Guardar para esta conversación'}).click();await page.getByText('Opciones guardadas',{exact:true}).waitFor();
 await page.locator('#message').fill('Otra versión.');await page.locator('#send').click();await page.waitForFunction(()=>!document.querySelector('#send').disabled);
 await page.locator('#continue').waitFor({state:'visible'});await page.reload();await page.waitForFunction(()=>!document.querySelector('#send').disabled);
 assert(await page.locator('#continue').isVisible());assert.equal(await page.locator('[name=extended_timeout]').inputValue(),'180');
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));assert.deepEqual(errors,[]);
 await page.screenshot({path:`.validation/response-budget-${width}.png`,fullPage:true});await context.close();console.log(`response budget ${width}: OK`);
}}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
