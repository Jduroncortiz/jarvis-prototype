const {chromium}=require('playwright');
const assert=require('node:assert/strict');
require('node:fs').mkdirSync('.validation',{recursive:true});
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
for(const [width,height] of [[1280,900],[390,844]]){
 const context=await browser.newContext({viewport:{width,height}}),page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8093/login');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.getByRole('button',{name:'Acceder',exact:true}).click();await page.waitForURL('http://127.0.0.1:8093/');
 let p={active:'four',runtime:{state:'ready'},capabilities:{context_tokens:2048},role:'admin',profiles:[{profile:{id:'small',display_name:'Pequeno'},present:true,size_matches:true,within_memory_budget:true},{profile:{id:'four',display_name:'4B confirmado'},present:true,size_matches:true,within_memory_budget:true}],options:{manual_tokens:512},limits:{timeout:120},operations:[],operation:null};
 let concurrent=0,maxConcurrent=0,launches=0,identifier;
 await page.route('**/api/settings',async route=>{concurrent++;maxConcurrent=Math.max(maxConcurrent,concurrent);await new Promise(r=>setTimeout(r,100));await route.fulfill({json:p});concurrent--});
 await page.route('**/api/models/activate',async route=>{let body=route.request().postDataJSON();identifier=body.operation_id;launches++;p.operation={id:identifier,target:body.profile,stage:'loading',error:null};p.operations=[p.operation];p.active=null;p.runtime.state='loading';await route.abort('failed')});
 await page.goto('http://127.0.0.1:8093/settings');await page.waitForFunction(()=>document.querySelector('#profile').value==='four');assert(await page.locator('#activate').isDisabled());
 await page.locator('#profile').selectOption('small');await page.locator('#profile').focus();const node=await page.locator('#profile').elementHandle();await page.waitForTimeout(2300);assert.equal(await page.locator('#profile').inputValue(),'small');assert(await node.evaluate(n=>n===document.querySelector('#profile')&&n===document.activeElement));
 await page.locator('#activate').click();await page.getByText('No se ha confirmado la respuesta.',{exact:false}).waitFor();await page.waitForFunction(()=>document.querySelector('#operation').textContent.includes('Cargando'));assert(await page.locator('#activate').isDisabled());assert.equal(launches,1);
 await page.reload();await page.waitForFunction(()=>document.querySelector('#operation').textContent.includes('Cargando'));assert(await page.locator('#activate').isDisabled());
 p.active='small';p.runtime.state='ready';p.operation.stage='ready';await page.waitForFunction(()=>document.querySelector('#active').textContent.includes('small')&&document.querySelector('#profile').value==='small');assert(await page.locator('#activate').isDisabled());assert.equal(await page.evaluate(()=>sessionStorage.getItem('jarvis-model-operation')),null);assert.equal(maxConcurrent,1);assert.deepEqual(errors,[]);
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.screenshot({path:`.validation/model-activation-${width}.png`,fullPage:true});await context.close();console.log(`model activation ${width}: OK`);
}
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
