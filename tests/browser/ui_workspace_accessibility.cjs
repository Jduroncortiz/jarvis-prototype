const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const B='http://127.0.0.1:8093';
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const context=await browser.newContext({viewport:{width:1280,height:900}}),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(B+'/login');await page.locator('[name=username]').fill('alice');await page.locator('[name=password]').fill('synthetic-test-password-2026');await page.locator('#login button').click();await page.waitForURL(B+'/');
 let failed=false;await page.route('**/api/session',route=>{if(!failed){failed=true;return route.fulfill({status:503,contentType:'application/json',body:'{"error":"Controlled failure"}'})}return route.continue()});
 await page.goto(B+'/settings/preferences');await page.locator('#session-retry').waitFor({state:'visible'});
 assert.equal(await page.locator('.settings-layout aside nav a').count(),3);assert(await page.locator('#languages fieldset').evaluate(el=>el.disabled));
 const heading=await page.locator('h1').boundingBox();await page.locator('#session-retry').focus();await page.keyboard.press('Enter');await page.waitForFunction(()=>!document.querySelector('#languages fieldset').disabled);
 assert.deepEqual(await page.locator('h1').boundingBox(),heading);await page.unroute('**/api/session');
 const measurements=[];
 for(const [width,zoom] of [[320,1],[1280,2]]){
  await page.setViewportSize({width,height:900});
  for(const path of ['/','/settings/preferences','/settings/account','/settings/information']){
   await page.goto(B+path);await page.evaluate(z=>document.documentElement.style.zoom=z,zoom);await page.waitForTimeout(450);
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${path} width=${width} zoom=${zoom}`);
   measurements.push({path,width,cssZoom:zoom,horizontalOverflow:false});
   if(path==='/'){
    assert(await page.locator('#send').isVisible());await page.locator('#conversation-options').focus();await page.keyboard.press('Enter');await page.locator('#conversation-panel').waitFor({state:'visible'});await page.keyboard.press('Escape');
    assert(await page.locator('#conversation-options').evaluate(el=>el===document.activeElement));
   }
  }
 }
 await page.goto(B+'/settings/account');await page.locator('#user-menu summary').focus();await page.keyboard.press('Enter');await page.locator('#user-menu a').waitFor({state:'visible'});await page.keyboard.press('Escape');assert(await page.locator('#user-menu summary').evaluate(el=>el===document.activeElement));
 assert.deepEqual(errors,[]);fs.mkdirSync('.validation/ui-workspace',{recursive:true});fs.writeFileSync('.validation/ui-workspace/accessibility.json',JSON.stringify({sessionRetry:true,measurements,pageErrors:errors},null,2));
 await context.close();console.log('session retry, keyboard, 320px and CSS 200% zoom: OK (not physical browser zoom)');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
