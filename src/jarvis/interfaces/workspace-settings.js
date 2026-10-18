(()=>{
const q=s=>document.querySelector(s),t=s=>window.jarvisI18n?.t(s)||s,view=q('main').dataset.view;
let disposed=false,timer=null,loading=null,preview=null,informationPolling=false;
const loaders=new Map();
function notice(section,message,error=false){const box=section.querySelector('.section-status')||q('#notice');box.dataset.error=String(error);const span=box.querySelector('span')||box;if(span.textContent!==t(message))span.textContent=t(message);const retry=box.querySelector('[data-retry]');if(retry)retry.hidden=!error}
function enable(section){for(const f of section.querySelectorAll('fieldset'))f.disabled=false}
function populate(form,values){for(const [key,value] of Object.entries(values||{})){const el=form.elements.namedItem(key);if(!el)continue;if(el.type==='checkbox')el.checked=Boolean(value);else el.value=value}}
async function section(name,load){const el=q('[data-section="'+name+'"]');if(!el)return;let running=false;
 const run=async()=>{if(running||disposed)return;running=true;notice(el,'Consultando');try{await load(el);if(!disposed){enable(el);notice(el,'')}}catch(error){if(!disposed)notice(el,'No se pudo cargar esta sección.',true)}finally{running=false}};
 loaders.set(name,run);el.querySelector('[data-retry]')?.addEventListener('click',run);await run();
}
function submit(id,path,values,done){const form=q('#'+id);if(!form)return;form.onsubmit=async e=>{e.preventDefault();const section=form.closest('[data-section]')||q('main'),button=form.querySelector('button');button.disabled=true;try{const result=await api(path,values(form));if(disposed)return;if(done)await done(result,form);notice(section,'Cambios guardados')}catch(error){if(!disposed)notice(section,error.message,true)}finally{button.disabled=false}}}
async function personal(actor){
 section('languages',async el=>populate(el.querySelector('form'),actor.languages));
 submit('languages','/api/languages',f=>Object.fromEntries(new FormData(f)),p=>{if(p.languages.ui!==document.documentElement.lang){location.reload();return}window.jarvisI18n?.set(p.languages.ui)});
 section('preferences',async el=>{const p=await api('/api/preferences');populate(q('#preferences'),p.effective_options);effectiveOptions(q('#preferences'),p.effective_options,p.preferences)});
 submit('preferences','/api/preferences',optionValues,()=>loaders.get('preferences')());
 q('#reset').onclick=async()=>{try{await api('/api/preferences/reset',{});await loaders.get('preferences')();notice(q('[data-section=preferences]'),'Preferencias guardadas')}catch(e){notice(q('[data-section=preferences]'),e.message,true)}};
 section('voice',async el=>{const p=await api('/api/voice/settings');populate(q('#voice-settings'),p.preferences);q('#voice-status').textContent=t(p.availability==='configured'?'Disponible':'Voz no instalada');q('#voice-test').disabled=p.availability!=='configured'});
 submit('voice-settings','/api/voice/settings',f=>({auto:f.elements.auto.checked,speed:Number(f.elements.speed.value)}));
 const stop=()=>{if(!preview)return;preview.controller.abort();preview.audio.pause();preview.audio.removeAttribute('src');preview.audio.load();if(preview.url)URL.revokeObjectURL(preview.url);if(preview.request)fetch('/api/voice/cancel',{method:'POST',credentials:'same-origin',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:preview.request})}).catch(()=>{});preview=null};
 q('#voice-test').onclick=async()=>{stop();const state={request:crypto.randomUUID(),controller:new AbortController(),audio:new Audio()},button=q('#voice-test');preview=state;button.disabled=true;q('#voice-status').textContent=t('Preparando audio local');const limit=setTimeout(stop,65000);
 try{const r=await fetch('/api/voice',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:state.request,preview:true}),signal:state.controller.signal});if(!r.ok)throw Error('Voz no instalada');const blob=await r.blob();if(preview!==state)return;state.request=null;state.url=URL.createObjectURL(blob);state.audio.src=state.url;state.audio.playbackRate=Number(q('#voice-settings [name=speed]').value);state.audio.onended=()=>{stop();q('#voice-status').textContent=t('Lectura terminada')};await state.audio.play();q('#voice-status').textContent=t('Leyendo')}catch(e){if(!disposed){stop();q('#voice-status').textContent=t('No se pudo reproducir el audio')}}finally{clearTimeout(limit);button.disabled=false}};
 addEventListener('pagehide',stop);q('#logout').addEventListener('click',stop);
}
function information(p){const readiness=p.readiness?.status||p.status||'unknown',labels={ready:'Preparado',busy:'Ocupado',loading:'Cargando',unknown:'Desconocido',unavailable:'No disponible','fake-test':'Modo de prueba'};
 const name=p.active_profile?.display_name||p.profiles?.find(item=>item.profile.id===p.active)?.profile.display_name;
 const values={'#info-model':name||t(p.provider==='fake-test'?'Modo de prueba':'Sin confirmar'),'#info-ready':labels[readiness]||'Sin confirmar','#info-capabilities':[t('Texto'),p.browsing?.engine,p.browsing?.weather].filter(Boolean).join(' · ')};
 for(const [key,value] of Object.entries(values)){const element=q(key),text=key==='#info-model'?value:t(value);if(element.textContent!==text)element.textContent=text}
 patchDiagnostic(q('#info-diagnostic'),{configured:p.configured,active:p.active,last_confirmed:p.last_confirmed_profile,readiness:p.readiness,capabilities:p.capabilities,browsing:p.browsing});
}
async function pollInformation(){if(disposed||document.hidden||informationPolling)return;informationPolling=true;if(!loading)loading=api('/api/settings').finally(()=>loading=null);try{const p=await loading;if(!disposed&&!document.hidden){information(p);notice(q('[data-section=information]'),'')}}catch(e){if(!disposed)notice(q('[data-section=information]'),'No se pudo cargar esta sección.',true)}finally{informationPolling=false;if(!disposed&&!document.hidden)timer=setTimeout(pollInformation,3000)}}
async function audioInformation(){const results=await Promise.allSettled(['/api/voice/settings','/api/recognition/settings'].map(path=>api(path)));if(disposed)return;q('#info-audio').textContent=results.map((result,i)=>t(i===0?'Voz':'Reconocimiento')+': '+t(result.status==='fulfilled'&&result.value.availability==='configured'?'Configurado':'No disponible')).join(' · ')}
function system(){
 for(const name of ['services','resolution','options','limits'])section(name,async el=>{const p=await api('/api/settings');const values=name==='services'?p.browsing.services:name==='resolution'?p.browsing.resolution:name==='options'?p.options:p.limits;populate(el.querySelector('form'),values);q('#system-diagnostic').textContent=JSON.stringify({readiness:p.readiness,runtime:p.runtime,browsing:p.browsing,limits:p.limits},null,2)});
 submit('services','/api/admin/services',f=>({search_backend:f.elements.search_backend.value,...Object.fromEntries(['search_enabled','read_enabled','weather_enabled'].map(k=>[k,f.elements[k].checked]))}));
 submit('resolution','/api/admin/resolution',f=>({enabled:f.elements.enabled.checked,...Object.fromEntries(['steps','queries','inferences'].map(k=>[k,Number(f.elements[k].value)]))}));
 submit('options','/api/settings',optionValues);submit('limits','/api/limits',f=>Object.fromEntries([...new FormData(f)].map(([k,v])=>[k,Number(v)])));
}
sessionReady.then(actor=>{
 if(view==='preferences')personal(actor);
 if(view==='account'){q('#account-identity').textContent=actor.username+' / '+t(actor.role==='admin'?'Administrador':'Usuario');q('#password fieldset').disabled=false;q('#account-logout').onclick=()=>q('#logout').click();submit('password','/api/password',f=>Object.fromEntries(new FormData(f)),(p,f)=>{f.reset();location.replace('/login')});notice(q('[data-section=password]'),'')}
 if(view==='information'){q('[data-retry]').onclick=()=>{clearTimeout(timer);pollInformation();audioInformation()};pollInformation();audioInformation()}
 if(view==='system')system();
 if(view==='users'){for(const f of document.querySelectorAll('#administration fieldset'))f.disabled=false;q('#users-retry').onclick=()=>refresh().catch(showError)}
}).catch(showError);
addEventListener('pagehide',()=>{disposed=true;clearTimeout(timer)});
document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(view==='information'&&!document.hidden&&!disposed)pollInformation()});
})();
