(()=>{
const q=s=>document.querySelector(s),t=s=>window.jarvisI18n?.t(s)||s;
const stages={available:'Disponible',queued:'Pendiente',metadata:'Consultando metadatos',downloading:'Descargando',verifying:'Verificando',installed:'Instalado',activating:'Activando',deleting:'Eliminando',complete:'Completado',error:'Error',cancelled:'Cancelado',interrupted:'Interrumpido',incompatible:'Incompatible',ready:'Preparado',busy:'Ocupado',loading:'Cargando',unknown:'Desconocido',unavailable:'No disponible',rolling_back:'Restaurando',rolled_back:'Modelo anterior restaurado',rejected:'Cambio rechazado'};
const rows=new Map(),jobs=new Map();let state=null,timer=null,inflight=null,sending=false,closed=false,legacy=false,polling=false,legacySelection=false;
const bytes=n=>n==null?t('Sin medir'):(n/1024**2).toFixed(1)+' MiB';
function set(el,value){if(el.textContent!==String(value))el.textContent=String(value)}
function node(parent,tag,cls=''){const el=document.createElement(tag);el.className=cls;parent.append(el);return el}
function button(parent,label,action){const el=node(parent,'button');el.type='button';set(el,t(label));el.onclick=action;return el}
const intent=()=>JSON.parse(sessionStorage.getItem('jarvis-library-operation')||'null');
async function operation(action,args){if(sending)return;sending=true;try{let pending=intent();if(!pending){pending={id:crypto.randomUUID(),action,arguments:args};sessionStorage.setItem('jarvis-library-operation',JSON.stringify(pending))}await api('/api/admin/model-library/operations',pending);await refresh()}catch(e){if(e.status>=400&&e.status<500)sessionStorage.removeItem('jarvis-library-operation');showError(e)}finally{sending=false}}
function row(entry){const el=node(q('#model-list'),'article','model-row');el.dataset.model=entry.id;
 const title=node(el,'h3');title.dataset.userContent='';const status=node(el,'p'),meta=node(el,'p'),memory=node(el,'p');
 const detail=node(el,'details'),summary=node(detail,'summary');set(summary,t('Detalles y compatibilidad'));const dl=node(detail,'dl'),values=new Map();
 for(const label of ['Repositorio','Revisión inmutable','SHA-256','Licencia','Cuantización','Descarga','Espacio requerido','RAM estimada','RAM medida','Compatibilidad']){set(node(dl,'dt'),t(label));values.set(label,node(dl,'dd'))}
 const diagnostic=node(detail,'pre');const controls=node(el,'div','toolbar');
 const install=button(controls,'Descargar e instalar',()=>operation('install',{model:entry.id}));install.dataset.action='install';
 const activate=button(controls,'Activar',()=>operation('activate',{model:entry.id}));activate.dataset.action='activate';
 const remove=button(controls,'Eliminar',()=>{const current=state.entries[entry.id];if(confirm(t('Eliminar modelo:')+' '+current.name+' / '+t('Espacio que se liberará:')+' '+bytes(current.reclaim_bytes)))operation('delete',{model:entry.id,confirm_name:current.name,confirm_bytes:current.reclaim_bytes})});remove.className='danger';remove.dataset.action='delete';
 return {el,title,status,meta,memory,detail,values,diagnostic,install,activate,remove};
}
function render(data){state=data;const runtime=data.runtime||{},protectedIds=new Set([runtime.active,runtime.configured]);
 set(q('#library-active'),t('Modelo activo confirmado')+': '+(runtime.active_profile?.display_name||runtime.active||t('Sin confirmar'))+' / '+t(stages[runtime.readiness?.status]||'No disponible'));
 set(q('#library-space'),t('Espacio libre:')+' '+bytes(data.free_bytes)+' / '+t('Reserva:')+' '+bytes(data.reserve_bytes));
 const form=q('#model-register');if(form.querySelector('fieldset'))form.querySelector('fieldset').disabled=false;
 form.querySelector('button').disabled=Boolean(data.current)||Boolean(data.registry_error)||sending||Boolean(intent());
 for(const entry of Object.values(data.entries)){
  let r=rows.get(entry.id);if(!r){r=row(entry);rows.set(entry.id,r)}
  const pending=data.current?.target===entry.id?data.current.stage:entry.state;
  set(r.title,entry.name);set(r.status,t(runtime.active===entry.id?'Activo':stages[pending]||'Desconocido'));set(r.meta,entry.quantization+' / '+bytes(entry.size)+' / '+entry.license);
  set(r.memory,t('RAM estimada')+': '+entry.estimated_memory_mib+' MiB / '+t('RAM medida')+': '+(entry.measured_memory_mib==null?t('Sin medir'):entry.measured_memory_mib+' MiB'));
  const values={'Repositorio':entry.repository,'Revisión inmutable':entry.revision,'SHA-256':entry.sha256,'Licencia':entry.license,'Cuantización':entry.quantization,'Descarga':bytes(entry.size),'Espacio requerido':bytes(entry.size+data.reserve_bytes),'RAM estimada':entry.estimated_memory_mib+' MiB','RAM medida':entry.measured_memory_mib==null?t('Sin medición en este despliegue'):entry.measured_memory_mib+' MiB','Compatibilidad':t(entry.profile?'Familia y plantilla admitidas; validación física pendiente':'Pendiente de verificar GGUF')};
  for(const [label,value] of Object.entries(values))set(r.values.get(label),value);
  set(r.diagnostic,entry.error?JSON.stringify({error:entry.error,message:entry.error_message},null,2):'');
  const busy=Boolean(data.current)||Boolean(data.registry_error)||sending||Boolean(intent());
  r.install.disabled=busy||entry.state==='installed'||protectedIds.has(entry.id);set(r.install,t(entry.artifact_present?'Verificar e instalar':'Descargar e instalar'));
  r.activate.disabled=busy||entry.state!=='installed'||runtime.active===entry.id;r.remove.disabled=busy||!entry.managed||!entry.artifact_present||protectedIds.has(entry.id);
 }
 for(const [id,r] of rows)if(!data.entries[id]){r.el.remove();rows.delete(id)}
 let pending=intent();for(const op of data.operations){
  if(pending?.id===op.id){sessionStorage.removeItem('jarvis-library-operation');pending=null}
  let j=jobs.get(op.id);if(!j){const el=node(q('#library-operations'),'div','library-operation'),label=node(el,'p'),detail=node(el,'details');set(node(detail,'summary'),t('Diagnóstico'));const raw=node(detail,'pre'),cancel=button(el,'Cancelar',async()=>{try{await api('/api/admin/model-library/cancel',{id:op.id});await refresh()}catch(e){showError(e)}});j={el,label,raw,cancel};jobs.set(op.id,j)}
  set(j.label,(data.entries[op.target]?.name||op.target)+' / '+t(stages[op.stage]||'Desconocido')+(op.total?' / '+Math.floor(100*op.downloaded/op.total)+' %':''));
  patchDiagnostic(j.raw,op);j.cancel.hidden=!['queued','metadata','downloading','verifying'].includes(op.stage)||!['register','install'].includes(op.action);
 }
 const wanted=new Set(data.operations.map(op=>op.id));for(const [id,j] of jobs)if(!wanted.has(id)){j.el.remove();jobs.delete(id)}
 let retry=q('#library-reconcile');if(!retry){retry=button(q('#library-operations'),'Reconciliar operación',()=>{const p=intent();if(p)operation(p.action,p.arguments)});retry.id='library-reconcile'}retry.hidden=!pending;
 if(data.registry_error)showError(Error(t('No se pudo cargar esta sección.')));
}
function renderLegacy(p){
 set(q('#library-active'),t('Modelo activo confirmado')+': '+(p.active_profile?.display_name||p.active||t('Sin confirmar'))+' / '+t(stages[p.readiness?.status]||p.status||'Desconocido'));
 let select=q('#legacy-profile'),activate=q('#legacy-activate');
 if(!select){const area=node(q('#model-list'),'div'),label=node(area,'label');set(label,t('Perfil registrado'));select=node(label,'select');select.id='legacy-profile';activate=button(area,'Activar',async()=>{let pending=JSON.parse(sessionStorage.getItem('jarvis-model-operation')||'null');if(!pending){pending={id:crypto.randomUUID(),profile:select.value};sessionStorage.setItem('jarvis-model-operation',JSON.stringify(pending))}try{await api('/api/models/activate',{profile:pending.profile,operation_id:pending.id});await refresh()}catch(e){showError(e)}});activate.id='legacy-activate';const detail=node(area,'details');set(node(detail,'summary'),t('Diagnóstico'));node(detail,'pre').id='legacy-diagnostic'}
 for(const item of p.profiles||[]){let option=[...select.options].find(o=>o.value===item.profile.id);if(!option){option=document.createElement('option');option.value=item.profile.id;set(option,item.profile.display_name);select.append(option)}option.disabled=!item.size_matches||!item.within_memory_budget}
 if(!legacySelection){select.value=p.configured||p.active||'';legacySelection=true}
 let pending=JSON.parse(sessionStorage.getItem('jarvis-model-operation')||'null');const op=pending?(p.operations||[]).find(o=>o.id===pending.id):p.operation;
 if(pending&&op&&!['verifying','loading','rolling_back'].includes(op.stage)){sessionStorage.removeItem('jarvis-model-operation');pending=null}
 activate.disabled=!select.value||['verifying','loading','rolling_back'].includes(p.operation?.stage);set(activate,t(pending?'Reconciliar activación':'Activar'));
 set(q('#legacy-diagnostic'),JSON.stringify({configured:p.configured,readiness:p.readiness,operation:op},null,2));
 set(q('#library-space'),t('Biblioteca no configurada'));q('#model-register').querySelector('fieldset').disabled=true;
}
async function refresh(){if(inflight)return inflight;inflight=(async()=>{try{const data=await api(legacy?'/api/settings':'/api/model-library');if(!closed&&!document.hidden){if(legacy)renderLegacy(data);else render(data)}}catch(e){if(e.code==='library_not_configured'){const settings=await api('/api/settings');if(settings.model_library===false){legacy=true;if(!closed)renderLegacy(settings);return}}throw e}})().finally(()=>inflight=null);return inflight}
q('#model-register').onsubmit=async e=>{e.preventDefault();const args=Object.fromEntries(new FormData(e.target));args.estimated_memory_mib=Number(args.estimated_memory_mib);await operation('register',args)};
async function poll(){clearTimeout(timer);if(closed||document.hidden||polling)return;polling=true;try{await refresh()}catch(e){if(!closed)showError(Error(t('No se pudo cargar esta sección.')))}finally{polling=false;if(!closed&&!document.hidden)timer=setTimeout(poll,2000)}}
q('#library-refresh').onclick=poll;sessionReady.then(poll).catch(showError);
addEventListener('pagehide',()=>{closed=true;clearTimeout(timer)});document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden&&!closed)poll()});
addEventListener('jarvis-language',()=>{if(state)render(state)});
})();
