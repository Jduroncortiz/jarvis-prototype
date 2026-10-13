SETTINGS_HTML = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Configuracion | Jarvis</title>
<script>const publicOrigin=__PUBLIC_ORIGIN__;if(location.protocol==='http:'&&publicOrigin.startsWith('https://'))location.replace(publicOrigin+location.pathname);</script>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f8fa;color:#1f2328;font:16px system-ui}
main{max-width:900px;margin:auto;padding:24px}header{display:flex;align-items:center;gap:24px;border-bottom:1px solid #d0d7de}
h1{font-size:24px}h2{font-size:18px}section{padding:20px 0;border-bottom:1px solid #d0d7de}
label{display:grid;gap:6px}input,select,button{font:inherit;padding:9px;border:1px solid #8c959f;border-radius:4px;min-width:0}
button{cursor:pointer;background:#0969da;color:white}button:disabled{background:#59636e}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px}p{overflow-wrap:anywhere}
output{display:block;white-space:pre-wrap;overflow-wrap:anywhere;margin:12px 0;color:#633c01}a{color:#0969da}
</style><main><header><h1>Jarvis / Configuracion</h1><a href="/">Conversaciones</a></header>
<section><a href="/account">Mis preferencias</a> <a href="/admin" data-admin hidden>Cuentas</a> <span id="identity"></span> <button id="logout">Salir</button><p>Modelo global: una sola carga para todas las cuentas. Solo administradores pueden cambiarlo. La administracion no permite leer conversaciones ajenas.</p><output id="notice" role="status"></output></section>
<div id="settings" hidden><section><h2>Modelo y runtime</h2><p id="active"></p><p id="operation"></p>
<label>Perfil registrado<select id="profile"></select></label><button id="activate">Activar</button>
<p id="readiness" role="status"></p>
<p id="deployment"></p><p id="artifact"></p><p id="browsing"></p></section>
<section data-admin hidden><h2>Defaults globales</h2><form id="options"><div class="fields">
<label>Longitud<select name="length_mode"><option value="auto">Automatica</option><option value="manual">Manual</option></select></label>
<label>Limite manual (tokens)<input name="manual_tokens" type="number" min="1" max="1536"></label>
<label>Timeout (segundos)<input name="timeout" type="number" min="1" max="120"></label>
<label>Temperatura<input name="temperature" type="number" min="0" max="2" step="0.05"></label>
<label>Top P<input name="top_p" type="number" min="0.01" max="1" step="0.01"></label>
<label>Top K<input name="top_k" type="number" min="1" max="100"></label>
<label>Min P<input name="min_p" type="number" min="0" max="1" step="0.01"></label>
<label>Semilla<input name="seed" type="number" min="0" max="2147483647"></label>
<label>Navegacion<select name="web_mode"><option value="disabled">Desactivada</option><option value="automatic">Automatica</option><option value="requested">Bajo peticion</option></select></label>
</div><button>Guardar</button></form><h2>Limites globales</h2><form id="limits" class="fields"><label>Timeout maximo<input name="timeout" type="number" min="1" max="120" required></label><label>Salida maxima<input name="output_tokens" type="number" min="1" max="1536" required></label><label>Conversaciones por cuenta<input name="conversations_per_user" type="number" min="1" max="100" required></label><button>Guardar limites</button></form></section></div></main>
<script src="/session.js"></script><script>
let polling=null, data=null, selectedByUser=false, initialized=false, sending=false, uncertain=false;
let intent=JSON.parse(sessionStorage.getItem('jarvis-model-operation')||'null'), refreshing=null;uncertain=!!intent; const q=s=>document.querySelector(s);
const pending=p=>['verifying','loading','rolling_back'].includes(p?.stage);
const states={loading:'Cargando',ready:'Preparado',busy:'Ocupado',restoring:'Restaurando',unavailable:'No disponible',unknown:'Desconocido',exhausted:'No disponible',verifying:'Verificando'};
function buttons(){q('#activate').disabled=sending||data?.role!=='admin'||!q('#profile').value||q('#profile').selectedOptions[0]?.disabled||pending(data?.operation)||(!uncertain&&q('#profile').value===data?.active);q('#activate').textContent=uncertain?'Reconciliar activacion':'Activar'}
function readiness(p){let r=p.readiness;if(!r){q('#readiness').textContent='Sin sonda de modelo real en modo de prueba';return}const age=v=>v===null||v===undefined?'sin comprobar':v.toFixed(1)+' s';q('#readiness').textContent=`Disponibilidad: ${states[r.status]||'Desconocido'}. Edad de sonda: ${age(r.probe_age_seconds)}; confirmacion: ${age(r.confirmation_age_seconds)} (vigencia ${r.ttl_seconds} s). Ultima identidad confirmada: ${p.last_confirmed_profile?.display_name||'ninguna'}; no implica disponibilidad actual.`}
function status(p){data=p;q('#active').textContent=`Activo confirmado: ${p.active||p.provider||'Ninguno'} | ${states[p.runtime?.state]||p.status||'Estado desconocido'} | Contexto: ${p.capabilities.context_tokens} tokens`;
q('#browsing').textContent=`Navegacion: ${p.browsing?.enabled_in_deployment?(p.browsing.backend==='wikipedia'?'Wikipedia en espanol (enciclopedica)':p.browsing.backend):'No instalada'}`;
let op=intent?(p.operations||[]).find(o=>o.id===intent.id):p.operation;
if(op&&intent){uncertain=false;if(!pending(op)){sessionStorage.removeItem('jarvis-model-operation');intent=null}}
q('#operation').textContent=uncertain?'Respuesta no confirmada. Consulta el estado o reintenta con el mismo identificador.':op?`Objetivo: ${op.target} | ${op.stage}${op.error?' / '+op.error:''}`:'Sin operaciones';
q('#deployment').textContent='Requieren reinicio del operador: memoria, hilos y contexto. Sin descarga ni eliminacion de artefactos desde esta pagina.';
for(let item of p.profiles||[]){let o=[...q('#profile').options].find(o=>o.value===item.profile.id);if(!o){o=document.createElement('option');o.value=item.profile.id;q('#profile').append(o)}o.textContent=`${item.profile.display_name} (${item.present?(item.size_matches?'presente, hash por verificar':'tamano incorrecto'):'no instalado'})`;o.disabled=!item.size_matches||!item.within_memory_budget}
if(!initialized){q('#profile').selectedIndex=-1;initialized=true}if(!selectedByUser&&p.active)q('#profile').value=p.active;buttons();
q('#artifact').textContent='Perfiles fijados por revision y SHA-256. La presencia no confirma checksum ni compatibilidad fisica.';readiness(p)}
async function refresh(fill=false){if(!refreshing)refreshing=api('/api/settings').finally(()=>refreshing=null);let p=await refreshing;status(p);if(fill){for(let [k,v] of Object.entries(p.options)){let e=q(`#options [name="${k}"]`);if(e)e.value=v}for(let [k,v] of Object.entries(p.limits)){let e=q(`#limits [name="${k}"]`);if(e)e.value=v}}q('#settings').hidden=false}
async function poll(){try{await refresh()}catch(e){q('#notice').textContent='Estado no confirmado. Se volvera a consultar; no implica fallo de activacion.'}finally{polling=setTimeout(poll,2000)}}
sessionReady.then(async()=>{await refresh(true);polling=setTimeout(poll,2000)}).catch(showError);
q('#profile').onchange=()=>{selectedByUser=true;buttons()};
q('#limits').onsubmit=async e=>{e.preventDefault();let p=Object.fromEntries(new FormData(e.target));for(let k in p)p[k]=Number(p[k]);try{await api('/api/limits',p);q('#notice').textContent='Limites guardados';await refresh(true)}catch(e){showError(e)}};
q('#options').onsubmit=async e=>{e.preventDefault();let body=Object.fromEntries(new FormData(e.target));for(let k of ['manual_tokens','timeout','temperature','top_p','top_k','min_p','seed'])body[k]=Number(body[k]);try{await api('/api/settings',body);q('#notice').textContent='Configuracion guardada';await refresh(true)}catch(e){q('#notice').textContent=e.message}};
q('#activate').onclick=async()=>{if(sending)return;if(!intent){intent={id:crypto.randomUUID(),profile:q('#profile').value};sessionStorage.setItem('jarvis-model-operation',JSON.stringify(intent))}sending=true;buttons();try{await api('/api/models/activate',{profile:intent.profile,operation_id:intent.id});uncertain=false;await refresh()}catch(e){uncertain=true;q('#notice').textContent='No se ha confirmado la respuesta. El timeout de transporte no confirma fallo de activacion. Consultando el runtime.'}finally{sending=false;buttons()}};
</script></html>"""
