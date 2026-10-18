const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
for(const viewport of [{width:1280,height:900},{width:390,height:844}]){
 const context=await browser.newContext({viewport}),page=await context.newPage(),errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.goto('http://127.0.0.1:8093/login');await page.locator('#login-language').selectOption('en');
 await page.getByRole('button',{name:'Log in',exact:true}).waitFor();
 await page.locator('[name=username]').fill('admin');await page.locator('[name=password]').fill('synthetic-test-password-2026');
 await page.getByRole('button',{name:'Log in',exact:true}).click();await page.waitForURL('http://127.0.0.1:8093/');
 await page.getByRole('link',{name:'Mi cuenta',exact:true}).click();await page.locator('#languages').waitFor();
 await page.locator('#languages [name=ui]').selectOption('en');await page.locator('#languages [name=response]').selectOption('en');
 await page.locator('#languages button').click();await page.getByRole('heading',{name:'My account',exact:true}).waitFor();
 await page.reload();await page.getByRole('heading',{name:'My account',exact:true}).waitFor();
 assert.equal(await page.locator('#languages [name=response]').inputValue(),'en');
 await page.getByRole('link',{name:'Conversations',exact:true}).click();await page.getByRole('button',{name:'New conversation',exact:true}).click();
 await page.locator('#message').fill('El año próximo no son siete, sino dos.');await page.locator('#send').click();
 await page.waitForFunction(()=>!document.querySelector('#send').disabled);
 assert.equal(await page.locator('#history .turn[data-role=user] .content').last().textContent(),'El año próximo no son siete, sino dos.');
 await page.goto('http://127.0.0.1:8093/settings');await page.getByRole('heading',{name:'Global model',exact:true}).waitFor();await page.locator('#settings').waitFor();
 await page.waitForFunction(()=>document.querySelector('#identity').textContent==='admin / Administrator');
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.deepEqual(errors,[]);await page.screenshot({path:`.validation/languages-${viewport.width}.png`,fullPage:true});
 // Return this shared synthetic account to ES for the next independent viewport.
 await page.evaluate(async()=>{await api('/api/languages',{ui:'es',response:'es'})});await context.close();
 console.log(`languages ${viewport.width}: OK`);
}
}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
