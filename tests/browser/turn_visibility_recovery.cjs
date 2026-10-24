const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const B='http://127.0.0.1:8093',out='.validation/turn-visibility';fs.mkdirSync(out,{recursive:true});
async function api(page,path,body){return page.evaluate(async({path,body})=>{const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json',...(body===undefined?{}:{'X-CSRF-Token':jarvisCSRF})},body:body===undefined?undefined:JSON.stringify(body)});return {status:r.status,data:await r.json()}},{path,body})}
async function login(page,user){await page.goto(B+'/login');await page.locator('[name=username]').fill(user);await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(B+'/');await page.waitForFunction(()=>!document.querySelector('#new').disabled)}
async function selected(page,id){await page.evaluate(id=>load(id),id);await page.waitForFunction(id=>selected===id,id)}
async function visibleHistory(page){
 await page.evaluate(()=>{followingBottom=true;follow()});await page.waitForTimeout(80);
 const result=await page.evaluate(()=>{
  const el=document.querySelector('#transcript'),r=el.getBoundingClientRect(),content=[...document.querySelectorAll('#history .content')].reverse();
  const parts=content.map(node=>{const t=node.getBoundingClientRect(),top=Math.max(t.top,r.top),bottom=Math.min(t.bottom,r.bottom);if(bottom-top<2)return null;const x=Math.max(r.left+20,t.left+2),y=(top+bottom)/2,hit=document.elementFromPoint(x,y);return hit&&(node===hit||node.contains(hit))?{text:node.textContent.slice(0,40),height:bottom-top}:null}).filter(Boolean);
  return {height:r.height,top:r.top,bottom:r.bottom,viewport:innerHeight,parts,overflow:document.documentElement.scrollWidth>innerWidth};
 });
 assert(result.height>=95,result);assert(result.parts.length>0,JSON.stringify(result));assert(result.bottom<=result.viewport+1);assert(!result.overflow);return result;
}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream']});try{
 const measurements=[];
 for(const mobile of [false,true]){
  const context=await browser.newContext({viewport:mobile?{width:390,height:632}:{width:1280,height:900},isMobile:mobile,hasTouch:mobile,permissions:['microphone']});const page=await context.newPage(),errors=[],sends=[],voice=[];
  page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/stream'))sends.push(r.postDataJSON());if(r.method()==='POST'&&r.url().endsWith('/api/voice'))voice.push(r.postDataJSON())});
  await login(page,'admin');await api(page,'/api/preferences',{web_mode:'requested'});
  await api(page,'/api/languages',{ui:mobile?'en':'es',response:mobile?'en':'es'});await page.reload();await page.waitForFunction(()=>!document.querySelector('#new').disabled);
  const a=(await api(page,'/api/conversations',{title:'A pública lenta'})).data.id,b=(await api(page,'/api/conversations',{title:'B pública'})).data.id;
  await page.evaluate(()=>list());await selected(page,a);
  await page.locator('#message').fill('SLOW LONG texto sintético público');await page.locator('#web-requested').check();await page.locator('#send').click();await page.waitForFunction(()=>!!active);
  const key=sends.at(-1).submission_id;assert.equal(sends.at(-1).web_requested,true);
  // Text/voice uses the same turn; an expanded panel/editor must not hide it.
  await page.locator('#voice-mode').click();await page.waitForFunction(()=>!!window.jarvisVoiceCycle);
  await page.evaluate(()=>{document.querySelector('#manual-voice').open=true;const el=document.querySelector('#message');el.value='Borrador\n'.repeat(8);el.dispatchEvent(new Event('input'))});
  measurements.push({mobile,phase:'voice',...await visibleHistory(page)});
  // Leave and return while the accepted stream is slow. No second POST.
  await selected(page,b);assert.equal(await page.locator('#history .turn').count(),0);
  await selected(page,a);await page.waitForFunction(()=>document.querySelectorAll('#history .turn').length===2);
  const second=await context.newPage();await second.goto(B+'/settings/information');await second.bringToFront();await page.bringToFront();await second.close();
  // Headless browsers do not consistently emit document.hidden: also exercise
  // the lifecycle event explicitly, without calling it a mobile OS suspension.
  await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'))});
  await page.waitForTimeout(100);await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'));dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))});
  await page.waitForFunction(()=>!active&&!running&&[...turns.values()].filter(item=>item.role==='assistant').at(-1)?.lastDiagnostic?.finish_reason==='stop',{},{timeout:20000});
  const saved=(await api(page,'/api/conversations/'+a)).data;assert.equal(saved.messages.length,2);assert.equal(saved.messages[0].submission_id,key);assert.equal(sends.filter(s=>s.submission_id===key).length,1);
  assert.equal(await page.locator('#history .content').last().textContent(),saved.messages[1].display_content??saved.messages[1].content);
  // A snapshot may observe pending rows just before the separate active probe
  // becomes idle. Idle alone must not unlock a still-pending visible turn.
  const pendingLocked=await page.evaluate(async id=>{const p=await api('/api/conversations/'+id);p.messages.at(-1).status='pending';p.messages.at(-1).finish_reason=null;p.operation=null;reconcile(p);active=null;lock(false);return document.querySelector('#send').disabled&&document.querySelector('#reset-task').disabled},a);assert(pendingLocked);await selected(page,a);
  // A stale failure may neither replace the selected snapshot nor its notice.
  let release;const gate=new Promise(r=>release=r);await page.route('**/api/conversations/'+b,async route=>{await gate;await route.fulfill({status:503,contentType:'application/json',body:'{"error":"Stale synthetic failure"}'})});
  await page.evaluate(id=>{window.slowSelection=load(id)},b);await page.waitForTimeout(60);await selected(page,a);release();await page.evaluate(()=>window.slowSelection);await page.unroute('**/api/conversations/'+b);
  assert.equal(await page.evaluate(()=>selected),a);assert(!(await page.locator('#notice').textContent()).includes('Stale synthetic failure'));
  // Cleanup itself may be slow: reserve selection identity before awaiting it.
  const race=await page.evaluate(async({a,b})=>{const original=jarvisVoiceCycle.stop.bind(jarvisVoiceCycle);let release;const gate=new Promise(r=>release=r);jarvisVoiceCycle.stop=async(...args)=>{await gate;return original(...args)};const old=load(b);await load(a);release();await old;jarvisVoiceCycle.stop=original;return selected},{a,b});assert.equal(race,a);
  // A failed current selection leaves the last valid content, not an empty pane.
  await page.route('**/api/conversations/'+b,r=>r.abort('failed'));await page.evaluate(id=>load(id).catch(()=>{}),b);await page.unroute('**/api/conversations/'+b);assert.equal(await page.evaluate(()=>selected),a);assert.equal(await page.locator('#history .turn').count(),2);
  await selected(page,a);await page.locator('#text-mode').click();await page.goBack();await page.goForward();await page.reload();await page.waitForFunction(id=>selected===id&&!busy,a);assert.equal(await page.locator('#history .turn').count(),2);
  for(const size of mobile?[{width:390,height:632},{width:390,height:500},{width:844,height:390}]:[{width:1280,height:900}]){
   await page.setViewportSize(size);await page.locator('#voice-mode').click();await page.waitForFunction(()=>!!window.jarvisVoiceCycle);await page.evaluate(()=>{document.querySelector('#manual-voice').open=true;const el=document.querySelector('#message');el.value='Línea\n'.repeat(8);el.dispatchEvent(new Event('input'))});
   measurements.push({mobile,size,...await visibleHistory(page)});await page.screenshot({path:out+'/'+(mobile?'mobile':'desktop')+'-'+size.width+'x'+size.height+'.png'});
  }
  // Controlled presentation fixture; backend link classification has unit tests.
  await page.evaluate(async id=>{const p=await api('/api/conversations/'+id),m=p.messages.at(-1);m.display_content='Recurso sin verificar: https://example.org/candidate';m.resource_links=[{url:'https://example.org/candidate',level:'model_url'},{url:'https://www.youtube.com/results?search_query=public',level:'generated_search'}];reconcile(p)},a);
  const note=await page.locator('#history .resource-provenance').textContent();assert(note.includes(mobile?'unverified':'sin verificar'));assert(note.includes(mobile?'Generated search':'búsqueda generado'));assert.equal(await page.locator('#history .content a').count(),0);await selected(page,a);
  // Stale audio callbacks must not submit a request for another conversation.
  await page.evaluate(()=>window.oldItem=[...turns.values()].find(x=>x.role==='assistant'));await selected(page,b);const before=voice.length;
  const stale=await page.evaluate(({a,message})=>jarvisVoice.progressive(a,message,window.oldItem),{a,message:saved.messages[1].id});assert.equal(stale.outcome,'conversation_changed');assert.equal(voice.length,before);
  // Voice's alternate composer preserves requested permission and provenance.
  await page.setViewportSize(mobile?{width:390,height:632}:{width:1280,height:900});await page.waitForFunction(()=>!document.querySelector('#record').disabled);
  await page.locator('#record').click();await page.waitForFunction(()=>document.querySelector('#record-stop').disabled===false);await page.waitForTimeout(500);await page.locator('#record-stop').click();await page.waitForFunction(()=>!!window.jarvisInputOrigin&&!document.querySelector('#send').disabled);
  const original=await page.locator('#message').inputValue();await page.locator('#message').fill('Read me a bedtime story.');await page.locator('#web-requested').check();await page.locator('#send').click();await page.waitForFunction(()=>!running&&!busy);
  assert.equal(sends.at(-1).input.transcription,original);const manual=(await api(page,'/api/conversations/'+b)).data.web_runs.at(-1).evidence;assert.equal(manual.input.original_transcription,original);assert.equal(manual.input.submitted_text,'Read me a bedtime story.');
  await page.locator('#web-requested').check();const utterance=await page.evaluate(()=>submissionKey());
  await page.evaluate(async({id,cid})=>jarvisVoiceCycle.ports.submit('Read me a bedtime story.',id,cid,()=>{}),{id:utterance,cid:b});assert.equal(sends.at(-1).web_requested,true);assert.equal(sends.at(-1).input.recognition_request_id,utterance);
  const evidence=(await api(page,'/api/conversations/'+b)).data.web_runs.at(-1).evidence;assert.equal(evidence.input.original_transcription,'Read me a bedtime story.');assert.equal(evidence.permission.explicit_request,true);
  assert.equal(evidence.resolution?.counts?.queries||0,0);
  const alice=await context.newPage();await page.locator('#user-menu summary').click();await page.locator('#logout').click();await page.waitForURL('**/login');await login(alice,'alice');assert.equal((await api(alice,'/api/conversations/'+a)).status,404);assert.equal(await alice.locator('#history .turn').count(),0);
  assert.deepEqual(errors,[]);await context.close();
 }
 fs.writeFileSync(out+'/result.json',JSON.stringify({passed:true,measurements,fixture:'HTTP authenticated, controlled LLM/tools/STT/TTS; Edge real; no real microphone or i7'},null,2));console.log(JSON.stringify({passed:true,measurements}));
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
