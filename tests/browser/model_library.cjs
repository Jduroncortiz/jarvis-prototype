const {chromium}=require('playwright');
const assert=require('node:assert/strict');
async function login(page,name){await page.goto('http://127.0.0.1:8093/login');await page.locator('[name=username]').fill(name);await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL('http://127.0.0.1:8093/');await page.goto('http://127.0.0.1:8093/models');await page.locator('.model-row').first().waitFor()}
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
for(const viewport of [{width:1280,height:900},{width:390,height:844}]){
 const context=await browser.newContext({viewport}),page=await context.newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));await login(page,'admin');
 const id='browser-model-'+viewport.width,name='Modelo sintético '+viewport.width;
 for(const [key,value] of Object.entries({id,name,repository:'Synthetic/Test',revision:'b'.repeat(40),filename:'browser-'+viewport.width+'.gguf',estimated_memory_mib:'2048'}))await page.locator('#model-register [name='+key+']').fill(value);
 let lost=false;await page.route('**/api/admin/model-library/operations',async route=>{if(!lost){lost=true;await route.fetch();await route.abort('failed')}else await route.continue()});
 await page.locator('#model-register button').click();await page.reload();await page.locator(`[data-model="${id}"]`).waitFor();assert.equal(await page.locator(`[data-model="${id}"]`).count(),1);
 await page.unroute('**/api/admin/model-library/operations');let row=page.locator(`[data-model="${id}"]`);
 await row.locator('[data-action=install]').click();await page.waitForFunction(id=>!document.querySelector(`[data-model="${id}"] [data-action=activate]`).disabled,id);
 await row.locator('[data-action=activate]').click();await page.waitForFunction(id=>document.querySelector('#library-active').textContent.includes(id),id);
 assert(await row.locator('[data-action=delete]').isDisabled());
 await page.reload();await page.waitForFunction(id=>document.querySelector('#library-active').textContent.includes(id),id);
 assert.equal(await page.locator(`[data-model="${id}"]`).count(),1);assert(await page.evaluate(()=>!sessionStorage.getItem('jarvis-library-operation')));
 await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:`.validation/model-library-header-${viewport.width}.png`});
 await row.locator('summary').click();await page.waitForTimeout(2200);assert(await row.locator('details').evaluate(element=>element.open));
 await row.scrollIntoViewIfNeeded();await page.screenshot({path:`.validation/model-library-${viewport.width}.png`});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));assert.deepEqual(errors,[]);await context.close();
 const user=await browser.newContext({viewport}),userPage=await user.newPage();await login(userPage,'alice');assert.equal(await userPage.locator('.model-row button').count(),0);assert(await userPage.locator('#model-register').isHidden());await user.close();
 console.log(`model library ${viewport.width}: register/lost ACK/install/activate/reload + readonly user OK`);
}
}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
