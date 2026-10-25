(()=>{
let pending=null,submission=null,observation=null,lastTranscript='',automaticSend=false,usable=false;
const labels={ready:'Preparado',initializing:'Inicializando voz',listening:'Escuchando',transcribing:'Transcribiendo',responding:'Preparando respuesta',preparing_audio:'Preparando audio',speaking:'Hablando',audio_paused:'Lectura en pausa',paused:'Pausado',error:'Sesión detenida'};
const reasons={silence_limit:'Sesión pausada: no se ha detectado voz.',session_limit:'Sesión pausada: límite de sesión alcanzado.',
 audio_limit:'Audio demasiado largo; no se ha enviado un fragmento recortado.',no_speech:'No se ha reconocido voz; no se ha enviado un mensaje.',
 response_incomplete:'La respuesta no se completó. El texto guardado sigue disponible.',autoplay_blocked:'El navegador bloqueó la reproducción automática. El texto sigue disponible.',
 vad_unavailable:'VAD local no instalado; puedes usar la revisión manual.',vad_failed:'Falló la detección de voz.',vad_overload:'Detección de voz sobrecargada; no se ha enviado audio incompleto.',
 microphone_revoked:'Permiso de micrófono revocado.',vad_drain_timeout:'No se pudo detener la captura dentro del plazo.',
 audio_failed:'No se pudo leer la respuesta; el texto sigue disponible.',voice_timeout:'La voz ha agotado su plazo; el texto sigue disponible.'};
Object.assign(reasons,{voice_session_limit:'Se alcanzó el límite de lectura; el texto completo sigue disponible.',voice_state_timeout:'No se pudo consultar el texto guardado para leerlo.',voice_no_readable_text:'La respuesta no contiene texto para leer.',voice_source_changed:'El texto cambió durante la lectura; consulta la respuesta guardada.',voice_segment_limit:'La respuesta supera el límite de segmentos de voz; el texto completo sigue disponible.'});
Object.assign(reasons,{background:'Sesión pausada al pasar a segundo plano. El texto guardado puede recuperarse.',paused:'Sesión de voz pausada.'});
Object.assign(reasons,{
 search_failed:'La consulta externa no obtuvo evidencia suficiente. No es un fallo de reconocimiento; el texto guardado sigue disponible.',
 coordinator_timeout:'El coordinador agotó el plazo de respuesta. No es un fallo de reconocimiento; el texto guardado sigue disponible.',
 evidence_missing:'No se obtuvo la fuente requerida. La resolución está incompleta; el texto guardado sigue disponible.',
 response_cancelled:'La respuesta fue cancelada; el texto guardado sigue disponible.',
 recognition_failed:'Falló el reconocimiento de voz; no se ha enviado un mensaje.',
 recognition_timeout:'El reconocimiento agotó su plazo; no se ha enviado un mensaje.'});
Object.assign(reasons,{voice_source_changed:'El texto cambió de forma incompatible; lectura detenida sin repetir audio.',voice_markdown_incomplete:'Formato Markdown sin cerrar; el texto sigue disponible.',voice_markdown_unsupported:'Formato no admitido para voz; el texto sigue disponible.',voice_segment_protocol:'Contrato de segmentos incompatible; el texto sigue disponible.'});
function buttons(){const c=cycle.active;q('#voice-session-start').disabled=!usable||c||busy||viewWorking||Boolean(running)||!selected;q('#voice-session-pause').disabled=!c;q('#voice-session-stop').disabled=cycle.state==='ready';q('#voice-session-interrupt').disabled=!c||!['responding','speaking'].includes(cycle.state);q('#voice-edit').disabled=!lastTranscript;q('#manual-voice').hidden=c}
const cancelPost=(path,id)=>fetch(path,{method:'POST',credentials:'same-origin',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:id})}).catch(()=>{});
const cycle=new JarvisVoiceCycle({
 identifier:submissionKey,
 capture:()=>new JarvisVADCapture(),
 state:(state,detail)=>{window.jarvisContinuousActive=cycle.active;q('#voice-cycle').dataset.state=state;q('#voice-session-state').textContent=labels[state];q('#voice-session-state').dataset.state=state;q('#voice-session-note').textContent=reasons[detail.reason]||(['error'].includes(state)?'No se pudo continuar la sesión de voz. El chat escrito sigue disponible.':state==='listening'?'Límite de sesión: 10 minutos o 20 turnos.':'');buttons();dispatchEvent(new CustomEvent('jarvis-voice-cycle',{detail:{state,...detail}}))},
 cancel:async reason=>{if(pending){pending.controller.abort();cancelPost('/api/recognition/cancel',pending.id);pending=null}if(!['navigation','background'].includes(reason)&&submission&&window.jarvisSendAbort?.conversation===cycle.conversation){if(running?.active)cancelPost('/api/cancel',running.active);window.jarvisSendAbort.abort()}await window.jarvisVoice?.stop();window.jarvisMicrophoneActive=false},
 transcribe:async(audio,id,conversation)=>{let binary='';const bytes=jarvisPCM16(audio);for(let at=0;at<bytes.length;at+=32768)binary+=String.fromCharCode(...bytes.subarray(at,at+32768));const controller=new AbortController();pending={id,controller};const timer=setTimeout(()=>{controller.abort();cancelPost('/api/recognition/cancel',id)},65000);
  try{const response=await fetch('/api/recognition',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:id,conversation_id:conversation,audio:btoa(binary)}),signal:controller.signal});const result=await response.json();if(!response.ok)throw Object.assign(Error(result.code||'recognition_failed'),{metrics:result.metrics||{}});return result}finally{clearTimeout(timer);if(pending?.id===id)pending=null}},
 transcript:text=>{lastTranscript=text;q('#voice-transcript').textContent=text;buttons()},
 submit:async(text,id,conversation,progress)=>{
  if(conversation!==selected||busy||streaming)throw Error('conversation_changed');
  const storage='jarvis-send:'+conversation;if(sessionStorage.getItem(storage))throw Error('submission_unconfirmed');
  sessionStorage.setItem(storage,id);q('#message').value=text;
  window.jarvisInputOrigin={conversation,transcription:text,recognition_request_id:id};
  const started=performance.now();observation={conversation,id,done:null,first:null,generation:null,progress};
  try{automaticSend=true;submission=send();automaticSend=false;await submission;const item=[...turns.values()].find(item=>item.role==='assistant'&&item.el.dataset.submissionId===id);
   const resolution=observation.done?.resolution||item?.navigation?.resolution;
   const failure=resolution?.trace?.findLast(entry=>entry.kind==='failure');
   return {item,finish_reason:observation.done?.finish_reason||item?.lastDiagnostic?.finish_reason,
    code:observation.done?.code,resolution_reason:resolution?.reason,failure_phase:failure?.phase,
    first_content_ms:observation.first==null?null:observation.first-started,
    phases:{planning_server_ms:(item?.navigation?.resolution?.inference_usage||[]).reduce((sum,value)=>sum+(value.seconds||0)*1000,0),generation_wall_ms:observation.generation===null?null:performance.now()-observation.generation}};
  }finally{automaticSend=false;submission=null;observation=null}
 },
 speak:item=>{if(!item)throw Error('response_incomplete');return window.jarvisVoice.speak(item)},
 progressive:(conversation,messageId,item,playing)=>window.jarvisVoice.progressive(conversation,messageId,item,playing),
 metrics:metrics=>{q('#voice-cycle-metrics').textContent=JSON.stringify(metrics,null,2)}
});
const lockBefore=lock;lock=function(value){lockBefore(value);buttons()};
const sendBefore=send;send=async function(...args){if(cycle.active&&!automaticSend)await cycle.pause('manual');return sendBefore(...args)};
addEventListener('jarvis-turn-event',e=>{const p=e.detail.event;if(observation&&observation.conversation===e.detail.conversation){if(p.type==='delta'&&observation.first===null)observation.first=performance.now();if(p.type==='generation'&&observation.generation===null)observation.generation=performance.now();if(p.type==='done')observation.done=p;observation.progress?.({...p,item:running?.live?.assistant})}});
const loadBefore=load;load=async function(id,token=++epoch){if(id!==selected)await cycle.stop('navigation');if(token!==epoch)return false;return loadBefore(id,token)};
q('#voice-session-start').onclick=async()=>{if(!selected||busy||viewWorking)return;window.jarvisVoice?.unlock();if(sessionStorage.getItem('jarvis-send:'+selected)){q('#voice-session-note').textContent='Hay un envío sin confirmar; recupera el turno antes de iniciar voz.';return}await cycle.start(selected)};
q('#voice-session-pause').onclick=()=>cycle.pause();
q('#voice-session-stop').onclick=()=>cycle.stop();
q('#voice-session-interrupt').onclick=async()=>{const conversation=selected;await cycle.pause('interrupted');if(submission)await submission;if(selected===conversation&&!busy)await cycle.start(conversation)};
q('#voice-edit').onclick=async()=>{await cycle.pause();q('#message').value=lastTranscript;q('#message').focus()};
const recordBefore=q('#record').onclick;q('#record').onclick=async()=>{await cycle.pause('manual');return recordBefore()};
addEventListener('pagehide',()=>cycle.stop('navigation'));addEventListener('popstate',()=>cycle.stop('navigation'));
document.addEventListener('visibilitychange',()=>{if(document.hidden)cycle.pause('background')});
if('BroadcastChannel'in window){const channel=new BroadcastChannel('jarvis-auth');channel.onmessage=()=>cycle.stop()}
addEventListener('jarvis-conversation-deleted',e=>{if(cycle.conversation===e.detail.id)cycle.stop()});
sessionReady.then(async()=>{const logout=q('#logout').onclick;q('#logout').onclick=async()=>{await cycle.stop();return logout()};if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia){q('#voice-session-note').textContent='El micrófono requiere https://jarvis.home con certificado de confianza. El chat escrito sigue disponible.';buttons();return}const settings=await recognitionSettings();usable=settings.availability==='configured'&&!!globalThis.vad?.AudioNodeVAD;if(!usable)q('#voice-session-note').textContent=!globalThis.vad?'VAD local no instalado; puedes usar la revisión manual.':'Reconocimiento no instalado; el chat escrito sigue disponible.';buttons()}).catch(()=>cycle.stop());
window.jarvisVoiceCycle=cycle;
addEventListener('jarvis-speech-state',e=>{if(!cycle.active||!['responding','speaking','preparing_audio','audio_paused'].includes(cycle.state))return;if(e.detail==='Preparando audio local')cycle.stateTo('preparing_audio',{generation:Boolean(running)});if(e.detail==='Lectura en pausa')cycle.stateTo('audio_paused',{generation:Boolean(running)});if(e.detail==='Leyendo'&&cycle.state==='audio_paused')cycle.stateTo('speaking',{generation:Boolean(running)})});
})();
