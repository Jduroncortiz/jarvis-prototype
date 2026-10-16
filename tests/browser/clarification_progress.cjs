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
  const send=async text=>{await page.locator('#message').fill(text);await page.locator('#send').click();await page.waitForFunction(()=>!busy&&!streaming&&live===null)};
  await send('Propón una receta sencilla.');
  assert.match(await page.locator('#history').textContent(),/Necesita aclaración/);
  const id=await page.evaluate(()=>[...turns.values()].at(-1).navigation.task_context.id);
  await send('dos');
  assert.match(await page.locator('#history').textContent(),/Sin progreso/);
  assert.match(await page.locator('.content').last().textContent(),/He detenido este intento/);
  assert.equal(await page.evaluate(()=>[...turns.values()].at(-1).navigation.task_context.id),id);
  await page.reload();await page.waitForFunction(()=>selected&&!busy);
  assert.match(await page.locator('#history').textContent(),/Sin progreso/);
  await send('dos');
  assert.match(await page.locator('.diagnostics pre').last().textContent(),/"inferences": 0/);
  assert.equal(await page.locator('.content').count(),6);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.screenshot({path:`.validation/clarification-progress-${width}.png`,fullPage:true});
  await page.locator('#reset-task').click();
  await page.waitForFunction(()=>document.querySelector('#notice').textContent==='Nueva tarea; historial conservado.');
  assert.equal(await page.locator('.content').count(),6);
  assert.deepEqual(errors,[]);
  await page.close();console.log(`clarification progress ${width}: OK`);
 }}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
