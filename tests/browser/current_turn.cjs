const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{for(const width of [1280,390]){
  const page=await browser.newPage({viewport:{width,height:width===390?844:900}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:8093/login');
  await page.locator('[name=username]').fill('alice');
  await page.locator('[name=password]').fill('synthetic-test-password-2026');
  await page.locator('form button').click();await page.waitForURL('http://127.0.0.1:8093/');
  await page.evaluate(async()=>{await sessionReady;await api('/api/preferences',{web_mode:'automatic'})});
  await page.locator('#new').click();await page.waitForFunction(()=>selected&&!busy);
  const send=async text=>{await page.locator('#message').fill(text);await page.locator('#send').click();await page.waitForFunction(()=>!busy&&!streaming)};
  await send('Inventa un cuento para una niña de siete años');
  assert.match(await page.locator('.content').last().textContent(),/El año próximo/);
  assert.match(await page.locator('.diagnostics pre').last().textContent(),/validated_inline_response/);
  assert.match(await page.locator('.diagnostics pre').last().textContent(),/"inferences": 1/);
  await page.locator('.voice-controls button').filter({hasText:/^Escuchar$/}).last().click();
  await page.waitForFunction(()=>document.querySelector('#voice-status').textContent==='Leyendo');
  assert.notEqual(await page.locator('#notice').textContent(),'Leyendo');
  await page.locator('.voice-controls button').filter({hasText:/^Detener$/}).last().click();
  await page.reload();await page.waitForFunction(()=>selected&&!busy);
  assert.match(await page.locator('.content').last().textContent(),/¡No se ha confirmado lluvia!/);
  await send('Gracias');
  assert.equal(await page.locator('.content').count(),4);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);
  await page.screenshot({path:`.validation/current-turn-${width}.png`,fullPage:true});
  await page.close();console.log(`current turn ${width}: OK`);
 }}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
