const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const audio=path.resolve('../../.validation/vad-speech.wav');
async function login(page){await page.goto('http://127.0.0.1:8093/login');await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL('http://127.0.0.1:8093/');await page.goto('http://127.0.0.1:8093/conversation');await page.waitForFunction(()=>!document.querySelector('#new').disabled);if(!await page.locator('#new').isVisible())await page.locator('#history-toggle').click();await page.locator('#new').click();await page.waitForFunction(()=>!document.querySelector('#voice-session-start').disabled)}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream','--use-file-for-fake-audio-capture='+audio]});try{
 for(const viewport of [{width:1280,height:900},{width:390,height:844}]){
  const context=await browser.newContext({viewport,permissions:['microphone']}),page=await context.newPage(),errors=[],external=[];
  page.on('pageerror',error=>errors.push(error.message));page.on('request',request=>{if(new URL(request.url()).origin!=='http://127.0.0.1:8093')external.push(request.url())});
  await context.addInitScript(()=>{window.voiceTestTracks=[];const get=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=async(...args)=>{const stream=await get(...args);window.voiceTestTracks.push(...stream.getTracks());return stream}});
  await login(page);await page.locator('#voice-session-start').click();
  try{await page.waitForFunction(()=>document.querySelectorAll('#history .turn[data-role=user]').length>=2,{},{timeout:60000})}catch(error){
   console.error(await page.evaluate(()=>({state:jarvisVoiceCycle.state,note:document.querySelector('#voice-session-note').textContent,metrics:document.querySelector('#voice-cycle-metrics').textContent,notice:document.querySelector('#notice').textContent,turns:document.querySelectorAll('#history .turn').length,queue:window.jarvisVoice.inspect?.()})));
   await page.screenshot({path:'.validation/continuous-failure.png'});throw error;
  }
  await page.waitForFunction(()=>document.querySelector('#voice-session-state').dataset.state==='speaking',{},{timeout:30000});
  // Speaking can now start during generation: wait for two complete audio cycles.
  await page.waitForFunction(()=>window.jarvisVoiceCycle.turn>=2,{},{timeout:30000});
  assert(await page.evaluate(()=>window.voiceTestTracks.every(track=>track.readyState==='ended')));
  const count=await page.locator('#history .turn[data-role=user]').count();assert(count>=2);
  await page.evaluate(()=>window.lastVoiceCapture=window.jarvisVoiceCycle.capture);await page.locator('#voice-session-pause').click();await page.waitForFunction(()=>!window.jarvisVoiceCycle.active&&window.lastVoiceCapture.context===null);
  assert(await page.evaluate(()=>window.lastVoiceCapture.sessions.size===0&&window.lastVoiceCapture.queued===0));
  await page.waitForTimeout(700);assert.equal(await page.locator('#history .turn[data-role=user]').count(),count);
  const ids=await page.locator('#history .turn[data-role=user]').evaluateAll(rows=>rows.map(row=>row.dataset.submissionId));assert.equal(new Set(ids).size,ids.length);
  assert(await page.evaluate(()=>window.voiceTestTracks.every(track=>track.readyState==='ended')));
  assert((await page.locator('#voice-transcript').textContent()).includes('No siete, sino dos'));
  assert((await page.locator('#voice-cycle-metrics').textContent()).includes('stt_client_ms'));
  fs.writeFileSync(`.validation/continuous-voice-${viewport.width}.json`,await page.locator('#voice-cycle-metrics').textContent());
  await page.locator('details').filter({has:page.locator('#voice-transcript')}).locator('summary').first().click();
  await page.locator('#voice-edit').click();assert((await page.locator('#message').inputValue()).includes('No siete, sino dos'));
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  await page.screenshot({path:`.validation/continuous-voice-${viewport.width}.png`,fullPage:true});
  await page.locator('#voice-session-start').click();await page.waitForFunction(()=>document.querySelector('#voice-session-state').dataset.state==='listening');
  await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))});await page.waitForFunction(()=>!window.jarvisVoiceCycle.active);assert(await page.evaluate(()=>window.voiceTestTracks.every(track=>track.readyState==='ended')));
  await page.goto('http://127.0.0.1:8093/account');assert(await page.evaluate(()=>!window.jarvisMicrophoneActive));
  await context.close();console.log(`continuous voice ${viewport.width}: real VAD, synthetic mic + controlled STT/LLM/TTS OK`);
 }
}finally{await browser.close()}
for(const kind of ['silence','noise']){
 const quiet=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream','--use-file-for-fake-audio-capture='+path.resolve(`../../.validation/vad-${kind}.wav`)]});
 try{const context=await quiet.newContext({permissions:['microphone']}),page=await context.newPage();let calls=0;page.on('request',request=>{if(request.url().endsWith('/api/recognition')||request.url().endsWith('/stream'))calls++});await login(page);
 await page.evaluate(()=>window.jarvisVoiceCycle.limits.idle=3500);await page.locator('#voice-session-start').click();await page.waitForFunction(()=>document.querySelector('#voice-session-state').dataset.state==='paused',{},{timeout:15000});
 assert.equal(calls,0);assert.equal(await page.locator('#history .turn').count(),0);await context.close();console.log(`real VAD ${kind}: zero STT/chat calls`);
 }finally{await quiet.close()}
}
})().catch(error=>{console.error(error);process.exitCode=1});
