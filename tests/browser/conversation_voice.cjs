const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream']});try{
for(const [width,height] of [[1280,900],[390,844]]){
 const context=await browser.newContext({viewport:{width,height},permissions:['microphone']}),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await context.addInitScript(()=>{window.testTracks=[];if(navigator.mediaDevices){const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=async(...args)=>{const stream=await original(...args);window.testTracks.push(...stream.getTracks());return stream}}});
 await page.goto('http://127.0.0.1:8093/login');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.getByRole('button',{name:'Acceder',exact:true}).click();await page.waitForURL('http://127.0.0.1:8093/');
 await page.getByRole('link',{name:'Voz',exact:true}).click();await page.waitForURL('**/conversation');await page.locator('#manual-voice summary').first().click();await page.getByRole('button',{name:'Nueva conversación',exact:true}).click();await page.waitForFunction(()=>!document.querySelector('#record').disabled);
 await page.locator('#record').click();await page.getByText('Grabando',{exact:true}).waitFor();await page.waitForTimeout(500);assert(await page.locator('#send').isDisabled());
 await page.locator('#record-stop').click();await page.getByText('Transcripción lista para revisar y enviar.',{exact:true}).waitFor();
 assert.equal(await page.locator('#history .turn').count(),0);assert((await page.locator('#message').inputValue()).includes('No '));assert(await page.evaluate(()=>window.testTracks.every(t=>t.readyState==='ended')));
 await page.locator('#message').fill('Mañana hará frío. No ocho, sino dos.');await page.locator('#send').click();await page.waitForFunction(()=>!document.querySelector('#send').disabled);assert.equal(await page.locator('#history .turn').count(),2);
 await page.locator('#history .turn').last().getByRole('button',{name:'Escuchar',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#conversation-state').textContent==='Hablando');
 await page.locator('#record').click();await page.getByText('Grabando',{exact:true}).waitFor();assert(await page.evaluate(()=>window.jarvisMicrophoneActive));await page.locator('#recognition-cancel').click();assert(await page.evaluate(()=>window.testTracks.every(t=>t.readyState==='ended')));assert.equal(await page.locator('#history .turn').count(),2);
 for(const [name,message] of [['NotAllowedError','Permiso de micrófono denegado.'],['NotFoundError','No se ha encontrado un micrófono.']]){
   await page.evaluate(name=>{navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('controlled',name)}},name);await page.locator('#record').click();await page.getByText(message,{exact:true}).waitFor();assert.equal(await page.locator('#history .turn').count(),2);
 }
 await page.reload();await page.locator('#manual-voice>summary').click();await page.waitForFunction(()=>!document.querySelector('#record').disabled);
 for(const code of ['recognition_silence','recognition_timeout']){
   await page.route('**/api/recognition',route=>route.fulfill({status:code==='recognition_silence'?422:504,contentType:'application/json',body:JSON.stringify({code})}));
   await page.locator('#message').fill('Borrador que no debe perderse.');await page.locator('#record').click();await page.getByText('Grabando',{exact:true}).waitFor();await page.waitForTimeout(200);await page.locator('#record-stop').click();
   await page.waitForFunction(()=>!document.querySelector('#record').disabled);assert.equal(await page.locator('#message').inputValue(),'Borrador que no debe perderse.');assert.equal(await page.locator('#history .turn').count(),2);await page.unroute('**/api/recognition');
 }
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));assert.deepEqual(errors,[]);await page.screenshot({path:`.validation/conversation-voice-${width}.png`,fullPage:true});
 await page.reload();await page.locator('#manual-voice>summary').click();await page.waitForFunction(()=>!document.querySelector('#record').disabled);await page.locator('#record').click();await page.getByText('Grabando',{exact:true}).waitFor();await page.locator('#logout').click();await page.waitForURL('**/login');await context.close();console.log(`voice conversation ${width}: OK`);
}
 const insecure=await browser.newContext(),page=await insecure.newPage();let recognitionCalls=0;
 await page.route('http://jarvis-voice.invalid/**',async route=>{const path=new URL(route.request().url()).pathname;
  const json=value=>route.fulfill({contentType:'application/json',body:JSON.stringify(value)});
  if(path==='/api/session')return json({id:'synthetic',username:'synthetic',role:'user',csrf:'synthetic-only'});
  if(path==='/api/conversations')return json({conversations:[]});
  if(path==='/api/settings')return json({browsing:{mode:'disabled',availability:'not_available'}});
  if(path==='/api/voice/settings')return json({preferences:{auto:false,speed:1},availability:'unavailable'});
  if(path==='/health')return json({provider:'controlled-insecure-origin'});
  if(path.startsWith('/api/recognition')){recognitionCalls++;return json({availability:'configured'})}
  const response=await route.fetch({url:'http://127.0.0.1:8093'+path});return route.fulfill({response});
 });
 await page.goto('http://jarvis-voice.invalid/conversation');await page.locator('#voice-session-note').filter({hasText:'El micrófono requiere https://jarvis.home con certificado de confianza. El chat escrito sigue disponible.'}).waitFor();
 assert.equal(await page.evaluate(()=>window.isSecureContext),false);assert(await page.locator('#record').isDisabled());assert.equal(recognitionCalls,0);await insecure.close();console.log('insecure HTTP origin: blocked without browser security flags');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
