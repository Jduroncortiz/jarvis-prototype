CHAT_HTML = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Jarvis</title>
<script>const publicOrigin=__PUBLIC_ORIGIN__;if(location.protocol==='http:'&&publicOrigin.startsWith('https://'))location.replace(publicOrigin+location.pathname);</script>
<style>
*{box-sizing:border-box}body{margin:0;font:16px system-ui;background:#f6f8fa;color:#1f2328}
header{display:flex;align-items:center;gap:20px;padding:16px;border-bottom:1px solid #d0d7de;background:white;flex-wrap:wrap}
h1{font-size:24px;margin:0}h2{font-size:18px}a{color:#0969da}input,select,textarea,button{font:inherit;padding:9px;border:1px solid #8c959f;border-radius:4px;min-width:0}
button{cursor:pointer;background:white;color:#1f2328}button:disabled{opacity:.5}button.primary{background:#0969da;color:white}
.layout{display:grid;grid-template-columns:240px minmax(0,1fr);min-height:calc(100vh - 110px)}aside{padding:16px;border-right:1px solid #d0d7de}
#list{display:grid;gap:4px;margin-top:12px}#list button{text-align:left;overflow-wrap:anywhere}#list button.selected{border-color:#0969da;background:#ddf4ff}
main{padding:20px;width:min(960px,100%);min-width:0}#history{min-height:35vh}.turn{border-bottom:1px solid #d0d7de;padding:14px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.role{font-size:13px;font-weight:700;color:#59636e}#draft{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6}form{display:grid;gap:10px}textarea{width:100%;min-height:100px;resize:vertical}
.toolbar{display:flex;flex-wrap:wrap;gap:8px}output{display:block;white-space:pre-wrap;overflow-wrap:anywhere;color:#633c01;padding:12px 0}label{display:grid;gap:6px}details{margin:12px 0}.options{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}
@media(max-width:650px){.layout{grid-template-columns:1fr}aside{border-right:0;border-bottom:1px solid #d0d7de}#list{max-height:160px;overflow:auto}header input{width:100%}}
</style><header><h1>Jarvis</h1><span id="provider"></span><a href="/settings">Configuracion</a>
<a href="/account">Mi cuenta</a><a href="/admin" data-admin hidden>Cuentas</a><span id="identity"></span><button id="logout">Salir</button></header>
<p style="margin:12px 16px">Modelo global unico para todas las cuentas. Mis preferencias y conversaciones son privadas.</p>
<div class="layout"><aside><button id="new" disabled>Nueva conversacion</button><nav id="list" aria-label="Conversaciones"></nav></aside>
<main><h2 id="title">Conversaciones</h2><div class="toolbar"><button id="delete" disabled>Eliminar</button></div>
<div id="history"></div><div id="draft" aria-live="polite"></div><section id="sources" aria-label="Fuentes web"></section><output id="notice" role="status"></output>
<details><summary>Opciones de esta conversacion</summary><p id="inherit-status"></p><button id="inherit" type="button">Heredar mis preferencias</button><form id="options"><div class="options">
<label>Longitud<select name="length_mode"><option value="auto">Automatica</option><option value="manual">Manual</option></select></label>
<label>Limite manual<input name="manual_tokens" type="number" min="1" max="1536" value="512"></label>
<label>Timeout<input name="timeout" type="number" min="1" max="120" value="120"></label>
<label>Navegacion<select name="web_mode"><option value="disabled">Desactivada</option><option value="automatic">Automatica</option><option value="requested">Bajo peticion</option></select></label>
</div><button>Guardar para esta conversacion</button></form></details>
<form id="chat"><label>Mensaje<textarea id="message" required></textarea></label>
<label><span><input id="web-requested" type="checkbox"> Consultar internet</span></label><div class="toolbar">
<button class="primary" id="send" disabled>Enviar</button><button type="button" id="cancel" disabled>Cancelar</button>
<button type="button" id="continue" hidden>Continuar</button></div></form></main></div>
<script src="/session.js"></script><script>
const q=s=>document.querySelector(s);let selected=null, active=null, busy=false;
function lock(value){busy=value;q('#send').disabled=value||!selected;q('#new').disabled=value;q('#delete').disabled=value||!selected;q('#continue').disabled=value;q('#cancel').disabled=!value||!active}
async function list(){let p=await api('/api/conversations');q('#list').replaceChildren();for(let c of p.conversations){let b=document.createElement('button');b.textContent=c.title;b.className=c.id===selected?'selected':'';b.onclick=()=>!busy&&load(c.id).catch(fail);q('#list').append(b)}return p.conversations}
function fail(e){q('#notice').textContent=e.message}
async function load(id){let p=await api('/api/conversations/'+id);selected=id;sessionStorage.setItem('jarvis-conversation',id);q('#title').textContent=p.title;q('#history').replaceChildren();for(let m of p.messages){let el=document.createElement('div');el.className='turn';let role=document.createElement('div');role.className='role';role.textContent=`${m.role==='user'?'Tu':'Jarvis'}${m.finish_reason?' / '+m.finish_reason:''}`;let text=document.createElement('div');text.textContent=m.content;el.append(role,text);q('#history').append(el)}
for(let [k,v] of Object.entries(p.effective_options)){let el=q(`[name="${k}"]`);if(el)el.value=v}
q('#inherit-status').textContent=Object.keys(p.options).length?'Opciones propias':'Mis preferencias y defaults globales';
q('#continue').hidden=p.messages.at(-1)?.finish_reason!=='length';q('#draft').textContent='';q('#sources').replaceChildren();for(let run of p.web_runs||[])renderSources(run.evidence);lock(false);await list()}
sessionReady.then(async()=>{let items=await list();let last=sessionStorage.getItem('jarvis-conversation');if(items.length)await load(items.find(x=>x.id===last)?.id||items[0].id);q('#new').disabled=false;}).catch(fail);
q('#new').onclick=async()=>{lock(true);try{let p=await api('/api/conversations',{});await load(p.id)}catch(e){fail(e)}finally{lock(false)}};
q('#delete').onclick=async()=>{if(!selected||!confirm('Eliminar esta conversacion y su historial?'))return;try{await api('/api/conversations/'+selected+'/delete',{});selected=null;q('#history').replaceChildren();q('#title').textContent='Conversaciones';sessionStorage.removeItem('jarvis-conversation');let items=await list();if(items.length)await load(items[0].id);else lock(false)}catch(e){fail(e)}};
q('#options').onsubmit=async e=>{e.preventDefault();if(!selected||busy)return;let p=Object.fromEntries(new FormData(e.target));p.manual_tokens=Number(p.manual_tokens);p.timeout=Number(p.timeout);try{await api('/api/conversations/'+selected+'/options',p);q('#notice').textContent='Opciones guardadas'}catch(e){fail(e)}};
q('#inherit').onclick=async()=>{if(!selected||busy)return;try{await api('/api/conversations/'+selected+'/reset-options',{});await load(selected)}catch(e){fail(e)}};
function renderSources(p){for(let [label,items] of [['Resultados encontrados',p.found||[]],['Contenido leido',p.read||p.sources||[]]]){if(!items.length)continue;let heading=document.createElement('h3');heading.textContent=label;heading.style.fontSize='16px';q('#sources').append(heading);for(let source of items){let line=document.createElement('p'),a=document.createElement('a');a.href=source.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=source.title||source.url;line.append(a);q('#sources').append(line)}}}
function event(p){if(p.type==='start'){active=p.request_id;q('#cancel').disabled=false}else if(p.type==='delta'){q('#draft').textContent+=p.text}else if(p.type==='context'){q('#notice').textContent=p.strategy==='recent_only'?'Contexto: solo turnos recientes; historial original conservado.':'Contexto: extractos parciales de historial; originales conservados.'}else if(p.type==='sources'){q('#notice').textContent=p.error||'';renderSources(p)}else if(p.type==='done'){q('#continue').hidden=p.finish_reason!=='length';q('#notice').textContent=p.error||[q('#notice').textContent==='Procesando'?'':q('#notice').textContent,`Finalizacion: ${p.finish_reason} | Tokens: ${p.usage?.completion_tokens??'-'}`].filter(Boolean).join(' | ')}}
async function send(continuing=false){if(!selected||busy)return;let controller=new AbortController();let timer=setTimeout(async()=>{if(active)try{await api('/api/cancel',{request_id:active})}catch(e){}controller.abort()},150000);lock(true);active=null;q('#draft').textContent='';q('#notice').textContent='Procesando';try{await sessionReady;let r=await fetch('/api/conversations/'+selected+'/stream',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({message:q('#message').value,continue:continuing,web_requested:q('#web-requested').checked}),signal:controller.signal});if(!r.ok)throw Error((await r.json()).error||'No disponible');let reader=r.body.getReader(),decoder=new TextDecoder(),buffer='',done=false;
while(!done){let chunk=await reader.read();done=chunk.done;buffer+=decoder.decode(chunk.value||new Uint8Array(),{stream:!done});let lines=buffer.split('\u005cn');buffer=lines.pop();for(let line of lines)if(line.startsWith('data: '))event(JSON.parse(line.slice(6)))}
q('#message').value=''}catch(e){fail(e)}finally{clearTimeout(timer);active=null;lock(false);try{await load(selected)}catch(e){fail(e)}}}
q('#chat').onsubmit=e=>{e.preventDefault();send()};q('#continue').onclick=()=>send(true);q('#cancel').onclick=async()=>{try{await api('/api/cancel',{request_id:active});q('#notice').textContent='Cancelacion solicitada'}catch(e){fail(e)}};
fetch('/health').then(r=>r.json()).then(p=>q('#provider').textContent=p.provider).catch(()=>{});
</script></html>"""
