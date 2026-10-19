let jarvisCSRF='',jarvisActor=null;
const sessionRequests=new Set(),sessionReads=new Map();
let sessionResolve,sessionLoading=false;
const sessionReady=new Promise(resolve=>sessionResolve=resolve);
function clearIdentityState(){for(const key of Object.keys(sessionStorage))if(key.startsWith('jarvis-'))sessionStorage.removeItem(key);window.jarvisTransportEvents=[]}
function abortRequest(controller,code){if(!controller.signal.aborted)controller.abort({code})}
function transportFailure(controller,started,phase,error){
 const code=controller.signal.aborted?(controller.signal.reason?.code||'view_left'):(error.code||'network_error');
 const event={phase,reason:code,elapsed_ms:Math.round(performance.now()-started)};
 window.jarvisTransportEvents=[...(window.jarvisTransportEvents||[]),event].slice(-16);
 dispatchEvent(new CustomEvent('jarvis-transport',{detail:event}));
 if(!controller.signal.aborted&&error.status)return error;
 const safe=Error(code==='client_get_timeout'?'La consulta de estado ha agotado su plazo. Puedes recuperarla sin reenviar el mensaje.':code==='view_left'?'Consulta detenida al salir de la vista.':'Se interrumpió la conexión. Recupera el estado sin reenviar el mensaje.');safe.code=code;safe.transport=event;return safe;
}
function hidePrivateView(){document.body.inert=true;document.body.style.visibility='hidden'}
const authChannel='BroadcastChannel'in window?new BroadcastChannel('jarvis-auth'):null;
if(authChannel)authChannel.onmessage=()=>{clearIdentityState();hidePrivateView();location.reload()};
addEventListener('pageshow',e=>{if(e.persisted){hidePrivateView();location.reload()}});
async function initializeSession(){
 if(sessionLoading)return;sessionLoading=true;
 const status=document.querySelector('#session-status'),retry=document.querySelector('#session-retry'),controller=new AbortController();
 const started=performance.now(),timer=setTimeout(()=>abortRequest(controller,'client_get_timeout'),8000);sessionRequests.add(controller);
 if(status)status.textContent=window.jarvisI18n?.t('Conectando…')||'Conectando…';if(retry)retry.disabled=true;
 try{
  const r=await fetch('/api/session',{credentials:'same-origin',signal:controller.signal});const p=await r.json();
  if(r.status===401){clearIdentityState();hidePrivateView();location.replace('/login');return}if(!r.ok)throw Error(p.error||'Sesión no disponible');
  if(sessionStorage.getItem('jarvis-actor')!==p.id)clearIdentityState();sessionStorage.setItem('jarvis-actor',p.id);
  jarvisActor=p;jarvisCSRF=p.csrf;window.jarvisI18n?.set(p.languages?.ui||'es');
  const identity=document.querySelector('#identity');if(identity)identity.textContent=p.username;
  for(const el of document.querySelectorAll('[data-admin]'))el.hidden=p.role!=='admin';
  const logout=document.querySelector('#logout');if(logout)logout.onclick=async()=>{try{await api('/api/logout',{});authChannel?.postMessage('changed');clearIdentityState();hidePrivateView();location.replace('/login')}catch(e){showError(e)}};
  if(status)status.textContent='';if(retry)retry.hidden=true;
  sessionResolve(p);
 }catch(e){transportFailure(controller,started,'session',e);if(status)status.textContent=window.jarvisI18n?.t('Sesión no disponible')||'Sesión no disponible';if(retry){retry.hidden=false;retry.disabled=false;retry.onclick=initializeSession}}
 finally{clearTimeout(timer);sessionRequests.delete(controller);sessionLoading=false}
}
async function api(path,body){
 await sessionReady;
 if(body===undefined&&sessionReads.has(path))return sessionReads.get(path);
 const work=(async()=>{const controller=new AbortController(),started=performance.now();if(body===undefined)sessionRequests.add(controller);const timer=body===undefined?setTimeout(()=>abortRequest(controller,'client_get_timeout'),8000):null;
  try{const r=await fetch(path,{method:body===undefined?'GET':'POST',credentials:'same-origin',headers:{'Content-Type':'application/json',...(body===undefined?{}:{'X-CSRF-Token':jarvisCSRF})},body:body===undefined?undefined:JSON.stringify(body),signal:controller.signal});
   const p=await r.json();if(r.status===401){clearIdentityState();hidePrivateView();location.replace('/login')}if(!r.ok){const error=Error(p.error||'No disponible');error.status=r.status;error.code=p.code;throw error}return p;
  }catch(e){throw transportFailure(controller,started,'history',e)}finally{clearTimeout(timer);sessionRequests.delete(controller)}})();
 if(body===undefined){sessionReads.set(path,work);try{return await work}finally{sessionReads.delete(path)}}return work;
}
function optionValues(form){const data=Object.fromEntries(new FormData(form));for(const k of ['manual_tokens','timeout','extended_timeout','temperature','top_p','top_k','min_p','seed'])if(k in data)data[k]=Number(data[k]);return data}
function showError(e){const el=document.querySelector('#notice');if(el){el.dataset.kind='error';el.textContent=e.name==='AbortError'?'':e.message}}
let recognitionBootstrap=null;
function recognitionSettings(){if(!recognitionBootstrap)recognitionBootstrap=api('/api/recognition/settings').catch(e=>{recognitionBootstrap=null;throw e});return recognitionBootstrap}
addEventListener('pagehide',()=>{for(const controller of sessionRequests)abortRequest(controller,'view_left');sessionRequests.clear();authChannel?.close()});
initializeSession();
