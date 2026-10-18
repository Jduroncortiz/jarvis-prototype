const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const B='http://127.0.0.1:8093';fs.mkdirSync('.validation/ui-workspace',{recursive:true});
async function call(page,path,body){return page.evaluate(async({path,body})=>{const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json',...(body===undefined?{}:{'X-CSRF-Token':jarvisCSRF})},body:body===undefined?undefined:JSON.stringify(body)});return {status:r.status,data:await r.json()}},{path,body})}
async function login(page,name){await page.goto(B+'/login');await page.locator('[name=username]').fill(name);await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(B+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled)}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream']});try{
const context=await browser.newContext({viewport:{width:1280,height:900},permissions:['microphone']}),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
await context.addInitScript(()=>{window.testTracks=[];if(navigator.mediaDevices){const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=async(...args)=>{const stream=await get(...args);window.testTracks.push(...stream.getTracks());return stream}}});
await login(page,'admin');
// Secondary failure is local; other preferences remain usable.
let failed=false;await page.route('**/api/preferences',route=>{if(!failed){failed=true;return route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Controlled failure'})})}return route.continue()});
await page.goto(B+'/settings/preferences');await page.waitForFunction(()=>!document.querySelector('#languages fieldset').disabled);
await page.locator('[data-section=preferences] [data-retry]').waitFor({state:'visible'});assert(await page.locator('#preferences fieldset').evaluate(el=>el.disabled));assert(await page.locator('#preferences input').first().isDisabled());
assert(!await page.locator('#languages fieldset').evaluate(el=>el.disabled));await page.locator('[data-section=preferences] [data-retry]').click();await page.waitForFunction(()=>!document.querySelector('#preferences fieldset').disabled);await page.unroute('**/api/preferences');
// A slow session cannot flash role controls or the previous browser language.
await call(page,'/api/languages',{ui:'en',response:'es'});await page.evaluate(()=>localStorage.setItem('jarvis-ui-language','es'));
let release;const gate=new Promise(resolve=>release=resolve);await page.route('**/api/session',async route=>{await gate;await route.continue()});
await page.goto(B+'/settings/preferences');assert.equal(await page.locator('html').getAttribute('lang'),'en');assert.equal(await page.locator('h1').textContent(),'Preferences');
const before=await page.locator('h1').boundingBox();release();await page.waitForFunction(()=>!document.querySelector('#preferences fieldset').disabled);assert.deepEqual(await page.locator('h1').boundingBox(),before);await page.unroute('**/api/session');
// Model polling preserves elements, edits, details and selection; operation continues off-view.
await page.goto(B+'/settings/models');await page.locator('.model-row').first().waitFor();await page.waitForFunction(()=>!document.querySelector('#model-register fieldset').disabled);
await page.locator('#model-add summary').click();
const fields={id:'workspace-extra',name:'Modelo de prueba Ñ',repository:'Synthetic/Test',revision:'b'.repeat(40),filename:'workspace-extra.gguf',estimated_memory_mib:'2048'};
for(const [name,value] of Object.entries(fields))await page.locator(`#model-register [name=${name}]`).fill(value);
await page.locator('#model-register button').click();const row=page.locator('[data-model=workspace-extra]');await row.waitFor();
await page.waitForFunction(()=>document.querySelector('[data-model="workspace-extra"] [data-action=install]')?.disabled===false);
const response=page.waitForResponse(r=>r.url().endsWith('/api/admin/model-library/operations')&&r.request().postDataJSON().action==='install');await row.locator('[data-action=install]').click();const op=(await (await response).json()).id;
await page.goto(B+'/settings/preferences');const running=(await call(page,'/api/model-library')).data.operations.find(item=>item.id===op);assert(['queued','downloading','verifying'].includes(running.stage),running.stage);
await page.goto(B+'/settings/models');await page.waitForFunction(()=>document.querySelector('[data-model="workspace-extra"] [data-action=activate]')?.disabled===false);assert.equal((await call(page,'/api/model-library')).data.operations.filter(item=>item.id===op).length,1);
await page.locator('#model-add summary').click();
await row.locator('summary').click();await page.locator('#model-register [name=name]').fill('Borrador conservado');await page.locator('#model-register [name=name]').focus();
await page.evaluate(()=>window.keptRow=document.querySelector('[data-model="workspace-extra"]'));await page.waitForTimeout(2400);
assert(await page.evaluate(()=>window.keptRow===document.querySelector('[data-model="workspace-extra"]')));assert.equal(await page.locator('#model-register [name=name]').inputValue(),'Borrador conservado');assert.equal(await page.locator('#model-register [name=name]').evaluate(el=>el===document.activeElement),true);assert(await row.locator('details').evaluate(el=>el.open));
await row.locator('h3').evaluate(el=>{const range=document.createRange();range.selectNodeContents(el);getSelection().removeAllRanges();getSelection().addRange(range)});await page.waitForTimeout(2300);assert.equal(await page.evaluate(()=>getSelection().toString()),fields.name);
let requests=0;page.on('request',r=>{if(r.url().endsWith('/api/model-library'))requests++});
await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))});await page.waitForTimeout(2300);const quiet=requests;await page.waitForTimeout(2200);assert.equal(requests,quiet);
await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'))});await page.waitForTimeout(500);assert.equal(requests,quiet+1);
await page.goto(B+'/settings/account');await page.goBack();await page.locator('[data-model=workspace-extra]').waitFor();await page.goForward();await page.waitForURL('**/settings/account');await page.reload();await page.locator('#account-identity').waitFor();
// Streaming keeps the editor fixed and does not drag an older-message reader.
await page.goto(B+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled);await page.locator('#new').click();await page.waitForFunction(()=>!document.querySelector('#send').disabled);
await page.locator('#message').fill('LONG histórico sintético');await page.locator('#send').click();await page.waitForFunction(()=>!document.querySelector('#send').disabled);
const editor=await page.locator('#chat').boundingBox();await page.locator('#message').fill('SLOW LONG respuesta sintética');await page.locator('#send').click();await page.waitForFunction(()=>document.querySelectorAll('#history .turn')[3]?.querySelector('.content').textContent.includes('fragmento 1'));
await page.locator('#transcript').hover();await page.mouse.wheel(0,-10000);await page.waitForTimeout(400);const at=await page.locator('#transcript').evaluate(el=>el.scrollTop);await page.waitForTimeout(700);assert.equal(await page.locator('#transcript').evaluate(el=>el.scrollTop),at);assert.deepEqual(await page.locator('#chat').boundingBox(),editor);
await page.locator('#cancel').click();await page.waitForFunction(()=>!document.querySelector('#send').disabled);const text=await page.locator('#history .turn .content').last().textContent();await page.reload();await page.waitForFunction(()=>!document.querySelector('#send').disabled);assert.equal(await page.locator('#history .turn .content').last().textContent(),text);
// Dialog/menu keyboard dismissal returns focus. Mobile history is on demand.
await page.locator('#conversation-options').click();await page.locator('#conversation-panel').waitFor();await page.keyboard.press('Escape');assert(await page.locator('#conversation-options').evaluate(el=>el===document.activeElement));
await page.locator('#user-menu summary').click();await page.keyboard.press('Escape');assert(await page.locator('#user-menu summary').evaluate(el=>el===document.activeElement));
await page.setViewportSize({width:390,height:430});await page.waitForTimeout(100);const send=await page.locator('#send').boundingBox();assert(send.y+send.height<=430);assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
await page.locator('#history-toggle').click();await page.keyboard.press('Escape');assert(await page.locator('#history-toggle').evaluate(el=>el===document.activeElement));
// Same turn/history in both modes; opening voice never starts the mic by itself.
await page.setViewportSize({width:1280,height:900});const count=await page.locator('#history .turn').count();await page.locator('#voice-mode').click();await page.waitForFunction(()=>!!window.jarvisVoiceCycle);assert.equal(await page.evaluate(()=>window.testTracks.length),0);
await page.waitForFunction(()=>!document.querySelector('#voice-session-start').disabled);await page.locator('#voice-session-start').click();await page.waitForFunction(()=>window.jarvisMicrophoneActive);await page.locator('#text-mode').click();await page.waitForFunction(()=>!window.jarvisVoiceCycle.active&&!window.jarvisMicrophoneActive);assert(await page.evaluate(()=>window.testTracks.every(t=>t.readyState==='ended')));assert.equal(await page.locator('#history .turn').count(),count);
await page.goBack();await page.waitForTimeout(100);assert(await page.evaluate(()=>!window.jarvisMicrophoneActive));
// New account has no old message, selection, operation intent or admin UI.
await page.locator('#user-menu summary').click();await page.locator('#logout').click();await page.waitForURL('**/login');await login(page,'alice');assert.equal(await page.locator('#history .turn').count(),0);assert.equal(await page.locator('#list button').count(),0);
await page.goto(B+'/settings/system');await page.waitForURL('**/settings/information');assert.equal(await page.locator('#services').count(),0);assert.equal((await call(page,'/api/settings',{timeout:30})).status,403);
assert.deepEqual(errors,[]);fs.writeFileSync('.validation/ui-workspace/behaviour.json',JSON.stringify({passed:true,cases:['secondary failure/retry','slow session/no language flash','keyed polling/selection','operation continues away','poll pause/reconcile','back/forward/reload','stream/scroll/cancel','keyboard/focus','small viewport editor','voice cleanup','account isolation']},null,2));
await context.close();console.log('workspace behaviour: all cases OK');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
