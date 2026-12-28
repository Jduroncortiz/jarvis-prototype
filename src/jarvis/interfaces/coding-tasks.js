/* No task is submitted by polling, navigation, pageshow or reconnect. */
(()=>{
'use strict';
const q=s=>document.querySelector(s),form=q('#coding'),list=q('#tasks');
const labels={queued:'En cola',creating:'Creación pendiente de confirmación',starting:'Iniciando',running:'En ejecución',unknown:'Desconocido',disconnected:'Monitor desconectado',paused:'En pausa',cancel_pending:'Cancelación pendiente',cancelled:'Cancelado',failed:'Error',completed:'Ejecución finalizada'};
let busy=false,timer=null,pairTimer=null,epoch=0,actor=null,pending=null,storageKey=null;
function notice(text){q('#notice').textContent=text}
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n}
function render(tasks){const rows=[];for(const task of tasks){const card=document.createElement('article');card.dataset.taskId=task.id;card.append(node('h2',task.repository+' · '+(labels[task.state]||'Desconocido')),node('p',task.id+' · '+task.source),node('p',task.instruction),node('p','Base: '+task.base_branch+' · Rama de trabajo: '+task.task_branch),node('p','Cambios: '+task.changes.length+' · Pruebas: '+task.tests.status+' · Revisión: '+(task.review_ready?'Lista':'Sin verificar')));
if(task.error)card.append(node('p','Diagnóstico: '+task.error));
if(task.monitor_suspended){const resume=node('button','Reanudar seguimiento');resume.onclick=async()=>{resume.disabled=true;try{await api('/api/coding/tasks/'+encodeURIComponent(task.id)+'/watch',{});await refresh()}catch(e){notice(e.message);resume.disabled=false}};card.append(resume)}
if(!['completed','failed','cancelled'].includes(task.state)){const b=node('button','Solicitar cancelación');b.disabled=task.cancel_requested;b.onclick=async()=>{b.disabled=true;try{await api('/api/coding/tasks/'+encodeURIComponent(task.id)+'/cancel',{});await refresh()}catch(e){notice(e.message);b.disabled=false}};card.append(b)}
const d=document.createElement('details');d.append(node('summary','Evidencia y diagnóstico'),node('pre',JSON.stringify(task,null,2)));card.append(d);rows.push(card)}list.replaceChildren(...rows)}
async function refresh(){if(busy||document.hidden||!actor)return;busy=true;const current=epoch;try{const data=await api('/api/coding/tasks');if(current!==epoch)return;render(data.tasks);for(const name of ['repository','profile']){const select=form.elements[name],old=select.value;select.replaceChildren(...data[name==='repository'?'repositories':'profiles'].map(v=>{const option=node('option',v);option.value=v;return option}));if([...select.options].some(o=>o.value===old))select.value=old}q('#submit').disabled=false;notice(pending?'Hay un envío sin confirmar. Reintentar conserva su identidad.':'Estado recuperado sin reenviar tareas.')}catch(e){if(current===epoch)notice('No se pudo actualizar. Se conserva el último estado: '+e.message)}finally{busy=false}}
form.addEventListener('input',()=>{if(pending)notice('Hay un envío pendiente. No cambies su contenido al reintentar.')});
form.onsubmit=async e=>{e.preventDefault();if(q('#submit').disabled)return;q('#submit').disabled=true;
try{if(!pending){pending={...Object.fromEntries(new FormData(form)),idempotency_key:crypto.randomUUID()};sessionStorage.setItem(storageKey,JSON.stringify(pending))}await api('/api/coding/tasks',pending);pending=null;sessionStorage.removeItem(storageKey);form.elements.instruction.value='';await refresh()}catch(e){notice('Envío sin confirmar: '+e.message+'. Reintentar usa la misma identidad.')}finally{q('#submit').disabled=false}};
q('#pair').onclick=async()=>{try{const p=await api('/api/coding/pair',{});q('#pair-code').textContent='En un chat privado con el bot: /pair '+p.code;clearTimeout(pairTimer);pairTimer=setTimeout(()=>q('#pair-code').textContent='',p.expires_in*1000)}catch(e){notice(e.message)}};
q('#unpair').onclick=async()=>{try{await api('/api/coding/unpair',{});q('#pair-code').textContent='Telegram desvinculado'}catch(e){notice(e.message)}};
q('#refresh').onclick=refresh;
function wake(){if(!document.hidden)refresh()}
document.addEventListener('visibilitychange',wake);addEventListener('pageshow',wake);addEventListener('online',wake);
addEventListener('pagehide',()=>{epoch++;clearInterval(timer);clearTimeout(pairTimer);q('#pair-code').textContent=''});
addEventListener('pageshow',()=>{if(actor){clearInterval(timer);timer=setInterval(wake,5000)}});
sessionReady.then(a=>{actor=a;storageKey='jarvis-coding-pending:'+a.id;try{pending=JSON.parse(sessionStorage.getItem(storageKey)||'null')}catch{pending=null}refresh();timer=setInterval(wake,5000)}).catch(e=>notice(e.message));
})();
