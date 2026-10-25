const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const B='http://127.0.0.1:8093';
async function login(page,user){await page.goto(B+'/login');await page.locator('[name=username]').fill(user);await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(B+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled)}
async function setup(page,text){return page.evaluate(async text=>{
 await jarvisVoiceCycle.stop();const c=await api('/api/conversations',{title:'Synthetic voice origins'});await load(c.id);
 jarvisVoiceCycle.ports.capture=()=>({initialize:async()=>{},pause:async()=>{},close:async()=>{},listen:async function(h){this.hooks=h}});
 jarvisVoiceCycle.ports.transcribe=async()=>({text,transcription_seconds:.02,metrics:{fixture:true}});
 window.jarvisVoice.unlock();await jarvisVoiceCycle.start(c.id);jarvisVoiceCycle.capture.hooks.end(new Float32Array(16000),{});return c.id;
},text)}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const report=[];fs.mkdirSync('.validation/voice-origins',{recursive:true});
 for(const mobile of [false,true]){
  const context=await browser.newContext({viewport:mobile?{width:390,height:632}:{width:1280,height:900},isMobile:mobile,hasTouch:mobile});
  const page=await context.newPage(),errors=[],sends=[];page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/stream'))sends.push(r.postDataJSON())});
  await login(page,'admin');await page.evaluate(async mobile=>{await api('/api/preferences',{web_mode:'automatic'});await api('/api/languages',{ui:mobile?'en':'es',response:mobile?'en':'es'})},mobile);
  await page.goto(B+'/conversation');await page.waitForFunction(()=>!!window.jarvisVoiceCycle);
  for(const [key,expected] of [['EMPTY','search_failed'],['TIMEOUT','coordinator_timeout']]){
   const text=mobile?`I would like you to give me a link to a public manual ${key}.`:`Me gustaría que me dieras un enlace a un manual público ${key}.`;
   const cid=await setup(page,text);await page.waitForFunction(()=>jarvisVoiceCycle.state==='error').catch(async error=>{
    console.error('controlled-browser-failure',await page.evaluate(()=>({state:jarvisVoiceCycle.state,trace:jarvisVoiceCycle.trace,
      metrics:document.querySelector('#voice-cycle-metrics').textContent,note:document.querySelector('#notice').textContent,
      voice:document.querySelector('#voice-session-note').textContent,selected,busy,running:!!running})),errors,sends);throw error;
   });
   const result=await page.evaluate(async()=>({metrics:JSON.parse(document.querySelector('#voice-cycle-metrics').textContent),note:document.querySelector('#voice-session-note').textContent,saved:await api('/api/conversations/'+selected),queue:jarvisVoice.inspect()}));
   assert.equal(result.metrics.failure.code,expected);assert.equal(result.metrics.stt_metrics.fixture,true);
   assert(!result.note.includes('recognition failed'));assert(!result.note.includes('Falló el reconocimiento'));
   assert.equal(result.saved.messages[0].content,text);assert.equal(result.saved.messages.length,2);
   if(mobile&&key==='EMPTY')assert(result.saved.messages[1].content.includes('authorized search engines'));
   assert.equal(sends.filter(s=>s.message===text).length,1);assert.equal(result.queue.requests,0);
   await page.locator('#voice-session-note').scrollIntoViewIfNeeded();await page.screenshot({path:`.validation/voice-origins/${mobile?'mobile':'desktop'}-${key}.png`});
   await page.reload();await page.waitForFunction(cid=>selected===cid&&!busy,cid);assert.equal(await page.locator('#history .turn').count(),2);
   report.push({mobile,key,failure:result.metrics.failure,stt:result.metrics.stt_metrics});
  }
  const text=mobile?'Give me a link to a public manual EMPTY background.':'Dame un enlace a un manual público EMPTY background.';
  const cid=await setup(page,text);await page.waitForFunction(()=>jarvisVoiceCycle.state==='responding');
  await page.evaluate(()=>jarvisVoiceCycle.pause('background'));await page.waitForTimeout(1500);
  await page.evaluate(async cid=>load(cid),cid);await page.waitForFunction(()=>!running&&!busy);
  const recovered=await page.evaluate(async()=>({c:await api('/api/conversations/'+selected),m:JSON.parse(document.querySelector('#voice-cycle-metrics').textContent)}));
  assert.equal(recovered.c.messages.length,2);assert.equal(recovered.m.failure.origin,'lifecycle');assert.equal(recovered.m.failure.code,'background');
  assert.equal(sends.filter(s=>s.message===text).length,1);
  const queue=await page.evaluate(()=>jarvisVoice.inspect());
  if(queue!==null)assert.deepEqual(queue,{controllers:0,timers:0,queued:0,requests:0,playing:false});
  const alice=await context.newPage();await page.locator('#user-menu summary').click();await page.locator('#logout').click();await login(alice,'alice');
  assert.equal(await alice.evaluate(async cid=>(await fetch('/api/conversations/'+cid)).status,cid),404);
  assert.deepEqual(errors,[]);await context.close();
 }
 fs.mkdirSync('.validation/voice-origins',{recursive:true});fs.writeFileSync('.validation/voice-origins/result.json',JSON.stringify({passed:true,report,kind:'Real Edge/API; controlled STT/LLM/tools/TTS, not i7'},null,2));
 console.log('Desktop/mobile ES/EN: successful STT, failed search, coordinator timeout, background recovery, single send and isolation OK');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
