(()=>{
const q=selector=>document.querySelector(selector),t=text=>window.jarvisI18n?.t(text)||text;
const stages={available:'Disponible',queued:'Pendiente',metadata:'Consultando metadatos',downloading:'Descargando',verifying:'Verificando',installed:'Instalado',activating:'Activando',deleting:'Eliminando',complete:'Completado',error:'Error',cancelled:'Cancelado',interrupted:'Interrumpido',incompatible:'Incompatible'};
let state=null,timer=null,sending=false,closed=false;
const bytes=value=>value==null?t('Sin medir'):(value/1024**2).toFixed(1)+' MiB';
const text=(parent,tag,value)=>{const element=document.createElement(tag);element.textContent=value;parent.append(element);return element};
async function operation(action,args){if(sending)return;sending=true;try{let intent=JSON.parse(sessionStorage.getItem('jarvis-library-operation')||'null');if(!intent){intent={id:crypto.randomUUID(),action,arguments:args};sessionStorage.setItem('jarvis-library-operation',JSON.stringify(intent))}await api('/api/admin/model-library/operations',intent);await refresh()}catch(error){if(error.status>=400&&error.status<500)sessionStorage.removeItem('jarvis-library-operation');showError(error)}finally{sending=false}}
function render(data){state=data;const admin=data.role==='admin',runtime=data.runtime||{},active=runtime.active_profile?.display_name||runtime.active||t('No confirmado');
for(const element of document.querySelectorAll('[data-admin]'))element.hidden=!admin;
for(const element of q('#model-register').elements)element.disabled=Boolean(data.current)||Boolean(data.registry_error);
const availability={ready:'Preparado',busy:'Ocupado',loading:'Cargando',unknown:'Desconocido',unavailable:'No disponible'};
q('#library-active').textContent=t('Modelo activo:')+' '+active+' / '+t(availability[runtime.readiness?.status]||'No disponible');
q('#library-space').textContent=t('Espacio libre:')+' '+bytes(data.free_bytes)+' / '+t('Reserva:')+' '+bytes(data.reserve_bytes);
const expanded=new Set([...q('#model-list').querySelectorAll('article')].filter(row=>row.querySelector('details[open]')).map(row=>row.dataset.model));
q('#model-list').replaceChildren();const protectedIds=new Set([runtime.active,runtime.configured]);
for(const entry of Object.values(data.entries)){
 const row=document.createElement('article');row.className='model-row';row.dataset.model=entry.id;const pending=data.current?.target===entry.id?data.current.stage:null;
 text(row,'h3',entry.name).dataset.userContent='';text(row,'p',t(protectedIds.has(entry.id)&&runtime.active===entry.id?'Activo':stages[pending||entry.state]||entry.state));
 text(row,'p',entry.quantization+' / '+bytes(entry.size)+' / '+entry.license);
 text(row,'p',t('RAM estimada')+': '+entry.estimated_memory_mib+' MiB / '+t('RAM medida')+': '+(entry.measured_memory_mib==null?t('Sin medición en este despliegue'):entry.measured_memory_mib+' MiB'));
 const disclosure=document.createElement('details');disclosure.open=expanded.has(entry.id);text(disclosure,'summary',t('Detalles y compatibilidad'));row.append(disclosure);
 const details=document.createElement('dl');disclosure.append(details);
 const values=[['Repositorio',entry.repository],['Revisión inmutable',entry.revision],['Licencia',entry.license],['Cuantización',entry.quantization],['Descarga',bytes(entry.size)],['Espacio requerido',bytes(entry.size+data.reserve_bytes)],['RAM estimada',entry.estimated_memory_mib+' MiB'],['RAM medida',entry.measured_memory_mib==null?'Sin medición en este despliegue':entry.measured_memory_mib+' MiB'],['Compatibilidad',entry.profile?'Familia y plantilla admitidas; validación física pendiente':'Pendiente de verificar GGUF']];
 values.splice(2,0,['SHA-256',entry.sha256]);
 for(const [label,value] of values){text(details,'dt',t(label));text(details,'dd',t(String(value)))}
 if(entry.error)text(row,'p',t('Fallo técnico:')+' '+t(entry.error_message||entry.error));
 if(admin){const controls=document.createElement('div');controls.className='toolbar';row.append(controls);
 const button=(label,action,args,disabled)=>{const b=text(controls,'button',t(label));b.dataset.action=action;b.disabled=disabled||Boolean(data.current)||Boolean(data.registry_error);b.onclick=()=>operation(action,args)};
 button(entry.artifact_present?'Verificar e instalar':'Descargar e instalar','install',{model:entry.id},entry.state==='installed'||protectedIds.has(entry.id));
 button('Activar','activate',{model:entry.id},entry.state!=='installed'||runtime.active===entry.id);
 const remove=text(controls,'button',t('Eliminar'));remove.dataset.action='delete';remove.disabled=!entry.managed||!entry.artifact_present||protectedIds.has(entry.id)||Boolean(data.current)||Boolean(data.registry_error);remove.onclick=()=>{if(confirm(t('Eliminar modelo:')+' '+entry.name+' / '+t('Espacio que se liberará:')+' '+bytes(entry.reclaim_bytes)))operation('delete',{model:entry.id,confirm_name:entry.name,confirm_bytes:entry.reclaim_bytes})};
 }
 q('#model-list').append(row);
}
q('#library-operations').replaceChildren();let intent=JSON.parse(sessionStorage.getItem('jarvis-library-operation')||'null');
for(const op of [...data.operations].reverse().slice(0,10)){const line=document.createElement('p');line.textContent=op.id+' / '+op.target+' / '+t(stages[op.stage]||op.stage)+(op.total?' / '+bytes(op.downloaded)+' / '+bytes(op.total):'')+(op.error?' / '+t('Fallo técnico:')+' '+t(op.error_message||op.error):'');
 if(intent?.id===op.id){sessionStorage.removeItem('jarvis-library-operation');intent=null}
 if(admin&&['queued','metadata','downloading','verifying'].includes(op.stage)&&['install','register'].includes(op.action)){const cancel=text(line,'button',t('Cancelar'));cancel.onclick=async()=>{try{await api('/api/admin/model-library/cancel',{id:op.id});await refresh()}catch(error){showError(error)}}}
 q('#library-operations').append(line)}
if(intent){const retry=text(q('#library-operations'),'button',t('Reconciliar operación'));retry.onclick=()=>operation(intent.action,intent.arguments)}
}
async function refresh(){const data=await api('/api/model-library');if(!closed)render(data)}
q('#model-register').onsubmit=async event=>{event.preventDefault();const args=Object.fromEntries(new FormData(event.target));args.estimated_memory_mib=Number(args.estimated_memory_mib);await operation('register',args)};
q('#library-refresh').onclick=()=>refresh().catch(showError);
async function poll(){try{await refresh()}catch(error){showError(error)}finally{if(!closed)timer=setTimeout(poll,2000)}}
sessionReady.then(()=>poll()).catch(showError);addEventListener('pagehide',()=>{closed=true;clearTimeout(timer)});
addEventListener('jarvis-language',()=>{if(state)render(state)});
if('BroadcastChannel'in window){const channel=new BroadcastChannel('jarvis-auth');channel.onmessage=()=>sessionStorage.removeItem('jarvis-library-operation')}
})();
