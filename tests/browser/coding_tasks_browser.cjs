const {chromium}=require('playwright'),assert=require('node:assert/strict');
const base=process.env.CODING_TEST_ORIGIN;
async function login(page,name){await page.goto(base+'/login');await page.locator('[name=username]').fill(name);await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(base+'/');}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 for(const mobile of [false,true]){
  const context=await browser.newContext({viewport:mobile?{width:390,height:700}:{width:1280,height:900},isMobile:mobile,hasTouch:mobile});
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await login(page,'admin');await page.goto(base+'/tasks');await page.locator('#submit:not([disabled])').waitFor();
  const before=await page.locator('#tasks article').count();
  await page.locator('textarea').fill('Synthetic '+(mobile?'mobile':'desktop')+' task.');
  // Server accepted POST; browser loses response. Recover and retry SAME key.
  await page.route('**/api/coding/tasks',async route=>{if(route.request().method()==='POST'){await route.fetch();await route.abort('failed');await page.unroute('**/api/coding/tasks')}else await route.continue()});
  await page.locator('#submit').click();await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('Envío sin confirmar'));
  await page.reload();await page.locator('#submit:not([disabled])').waitFor();await page.locator('#submit').click();
  await page.waitForFunction(n=>document.querySelectorAll('#tasks article').length===n,before+1);
  const id=await page.locator('#tasks article').first().getAttribute('data-task-id');
  assert(await page.locator('#tasks article').first().isVisible());
  const other=await context.newPage();await other.goto(base+'/settings/preferences');await other.bringToFront();await page.bringToFront();
  await page.locator('#refresh').click();await page.waitForTimeout(150);
  await page.goto(base+'/settings/preferences');await page.goBack();await page.locator('#tasks article').first().waitFor();
  assert.equal(await page.locator('#tasks article').first().getAttribute('data-task-id'),id);
  assert.equal(await page.locator('#tasks article').count(),before+1);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
  const isolated=await browser.newContext();const second=await isolated.newPage();await login(second,'otheradmin');await second.goto(base+'/tasks');await second.locator('#submit:not([disabled])').waitFor();
  assert.equal(await second.locator('#tasks article').count(),0);
  assert.equal(await second.evaluate(async id=>(await fetch('/api/coding/tasks/'+id)).status,id),404);
  await page.locator('#tasks article').first().getByRole('button',{name:'Solicitar cancelación'}).click();await page.waitForFunction(()=>document.querySelector('#tasks article h2').textContent.includes('Cancelado'));
  assert.deepEqual(errors,[]);await isolated.close();await context.close();
 }
 console.log('Real Edge desktop/mobile: lost response, same-key retry, reload, background, back, visible cards, cancellation and owner isolation PASS; controlled provider, not homei5.');
}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
