const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs');
const BASE='http://127.0.0.1:8093';fs.mkdirSync('.validation/ui-workspace',{recursive:true});
async function login(page,user){await page.goto(BASE+'/login');await page.locator('[name=username]').fill(user);await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(BASE+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled)}
async function api(page,url,body){return page.evaluate(async({url,body})=>{const response=await fetch(url,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json',...(body===undefined?{}:{'X-CSRF-Token':jarvisCSRF})},body:body===undefined?undefined:JSON.stringify(body)});return {status:response.status,data:await response.json()}},{url,body})}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream']});try{
for(const user of ['admin','alice']){
 const context=await browser.newContext({viewport:{width:1280,height:900},permissions:['microphone']}),page=await context.newPage(),errors=[],traffic=[];
 page.on('request',r=>{if(r.url().includes('/api/conversations'))traffic.push({method:r.method(),url:r.url()})});
 page.on('pageerror',e=>errors.push(e.message));await login(page,user);
 for(const language of ['es','en']){
  await api(page,'/api/languages',{ui:language,response:language});
  for(const width of [1280,390]){
   await page.setViewportSize({width,height:844});await page.goto(BASE+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled);
   assert.equal(await page.locator('html').getAttribute('lang'),language);
   assert.equal(await page.locator('nav[aria-label="Principal"],nav[aria-label="Main"]').count(),1);
   assert.equal(await page.locator('.app-header nav a').count(),1);
   await page.goto(BASE+'/settings/preferences');await page.waitForFunction(()=>!document.querySelector('#preferences fieldset').disabled);
   assert.equal(await page.locator('form#languages').count(),1);assert.equal(await page.locator('.settings-layout>aside a').count(),user==='admin'?6:3);
   await page.locator('#preferences details').evaluate(el=>el.open=true);await page.locator('#preferences [name=temperature]').fill('0.35');
   await page.waitForTimeout(2300);assert.equal(await page.locator('#preferences [name=temperature]').inputValue(),'0.35');
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   await page.screenshot({path:`.validation/ui-workspace/${user}-${language}-${width}-preferences.png`,fullPage:true});
   await page.goto(BASE+'/settings/information');await page.locator('#info-model').waitFor();
   if(user==='alice'){assert.equal((await api(page,'/api/admin/users',{})).status,403);await page.goto(BASE+'/settings/models');await page.waitForURL('**/settings/information');assert.equal(await page.locator('#model-register').count(),0)}
   await page.goto(BASE+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled);if(!await page.locator('#new').isVisible())await page.locator('#history-toggle').click();await page.locator('#new').click();
   // The mobile modal closes after creation/list reconciliation, not merely when Send unlocks.
   await page.waitForFunction(()=>!document.querySelector('#send').disabled&&!document.querySelector('main').inert);
   await page.locator('#message').fill('El año próximo no son siete, sino dos.');assert.equal(await page.locator('#message').inputValue(),'El año próximo no son siete, sino dos.');await page.locator('#send').click();
   try{await page.waitForFunction(()=>document.querySelectorAll('#history .turn').length===2)}catch(error){
    await page.screenshot({path:'.validation/ui-workspace/send-failure.png',fullPage:true});
    console.error({traffic,...await page.evaluate(()=>({message:document.querySelector('#message').value,notice:document.querySelector('#notice').textContent,disabled:document.querySelector('#send').disabled,inert:document.querySelector('main').inert,historyOpen:document.querySelector('.conversation-layout').dataset.historyOpen,turns:document.querySelector('#history').textContent,selected,streaming,busy,live:live?{accepted:live.accepted,done:live.done}:null,epoch}))});
    throw error;
   }
   await page.waitForFunction(()=>!document.querySelector('#send').disabled);
   assert.equal(await page.locator('#history .turn').count(),2);
   await page.locator('#voice-mode').click();await page.waitForFunction(()=>!!window.jarvisVoiceCycle);
   assert.equal(await page.locator('#history .turn').count(),2);await page.locator('#text-mode').click();assert.equal(await page.locator('#history .turn').count(),2);
   await page.screenshot({path:`.validation/ui-workspace/${user}-${language}-${width}-conversation.png`});
   console.log(user,language,width,'shell/preferences/chat/modes OK');
  }
 }
 assert.deepEqual(errors,[]);await context.close();
}
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
