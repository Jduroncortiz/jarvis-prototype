const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{for(const width of [1280,390]){
  const page=await browser.newPage({viewport:{width,height:width===390?844:900}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:8093/login');
  await page.locator('[name=username]').fill('alice');await page.locator('[name=password]').fill('synthetic-test-password-2026');
  await page.locator('form button').click();await page.waitForURL('http://127.0.0.1:8093/');
  await page.evaluate(async()=>{await sessionReady;await api('/api/preferences',{web_mode:'automatic'})});
  await page.locator('#new').click();await page.waitForFunction(()=>selected&&!busy);
  const send=async text=>{await page.locator('#message').fill(text);await page.locator('#send').click();await page.waitForFunction(()=>!busy&&!streaming)};
  await send('Qué tiempó hará mañana en Leuven, Bélgica?');
  const option=page.locator('.evidence button').filter({hasText:'Bélgica'}).last();assert.equal(await option.count(),1);
  await page.reload();await page.waitForFunction(()=>selected&&!busy);
  // Voice must never replace a chat failure or resolution state.
  await page.locator('.voice-controls button').filter({hasText:/^Escuchar$/}).last().click();
  await page.waitForFunction(()=>document.querySelector('#voice-status').textContent==='Leyendo');
  await send('Me refiero a ese lugar');
  assert.equal(await page.locator('#notice').textContent(),'No completado');
  assert.equal(await page.locator('#voice-status').textContent(),'Leyendo');
  assert.match(await page.locator('.navigation-state').last().textContent(),/Resolución incompleta/);
  assert.match(await page.locator('.diagnostics pre').last().textContent(),/json_invalid/);
  await page.locator('.voice-controls button').filter({hasText:/^Detener$/}).first().click();
  let body;page.on('request',r=>{if(r.url().endsWith('/stream'))body=r.postDataJSON()});
  await page.locator('.evidence button').filter({hasText:'Bélgica'}).last().click();
  await page.waitForFunction(()=>!busy&&!streaming);
  assert.deepEqual(Object.keys(body.clarification).sort(),['option_id','task_id']);
  assert.match(await page.locator('.content').last().textContent(),/Mañana hará frío/);
  assert.match(await page.locator('.content').last().textContent(),/El año próximo/);
  assert.match(await page.locator('.diagnostics pre').last().textContent(),/"inferences": 0/);
  await page.locator('#new').click();await page.waitForFunction(()=>selected&&!busy);
  await send('Qué tiempo hará mañana en Leuven, Bélgica?');
  await page.reload();await page.waitForFunction(()=>selected&&!busy);
  await send('Lovaina, Bélgica'.normalize('NFD'));
  assert.match(await page.locator('.content').last().textContent(),/Mañana hará frío/);
  assert.match(await page.locator('.diagnostics pre').last().textContent(),/"inferences": 0/);
  assert.equal(await page.locator('.content').last().textContent(),(await page.locator('.content').last().textContent()).normalize('NFC'));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.deepEqual(errors,[]);
  fs.mkdirSync('.validation',{recursive:true});await page.screenshot({path:`.validation/clarifications-${width}.png`,fullPage:true});
  await page.close();console.log(`clarifications ${width}: OK`);
 }}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
