(()=>{
const menu=document.querySelector('#user-menu');
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu?.open){menu.open=false;menu.querySelector('summary').focus()}});
document.addEventListener('click',e=>{if(menu?.open&&!menu.contains(e.target))menu.open=false});
for(const link of document.querySelectorAll('nav[aria-label="Principal"] a'))if(link.pathname===location.pathname||link.pathname==='/'&&location.pathname==='/conversation')link.setAttribute('aria-current','page');
for(const dialog of document.querySelectorAll('dialog')){
 let opener=null;dialog.addEventListener('workspace-open',e=>{opener=e.detail;dialog.showModal()});
 dialog.querySelector('[data-close-dialog]')?.addEventListener('click',()=>dialog.close());dialog.addEventListener('close',()=>opener?.focus());
}
const viewport=()=>document.documentElement.style.setProperty('--visual-height',(window.visualViewport?.height||innerHeight)+'px');
viewport();window.visualViewport?.addEventListener('resize',viewport);addEventListener('resize',viewport);
})();
