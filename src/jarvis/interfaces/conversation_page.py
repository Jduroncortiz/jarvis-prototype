"""Voice input is an alternate composer, not a second coordinator/history."""
from jarvis.interfaces.chat_page import CHAT_HTML

CONTROLS = '''<section id="voice-conversation" aria-label="Conversación por voz">
<h2>Conversación por voz</h2><p id="conversation-state" role="status" aria-live="polite">Preparado</p>
<div class="toolbar"><button id="record" type="button" disabled>Hablar</button>
<button id="record-stop" type="button" disabled>Detener grabación</button>
<button id="recognition-cancel" type="button" disabled>Cancelar transcripción</button></div>
<output id="recognition-status" role="status"></output>
<details><summary>Diagnóstico de voz</summary><pre id="recognition-metrics"></pre></details></section>'''

SESSION_CONTROLS = '''<section id="voice-cycle" aria-label="Sesión de voz">
<h2>Conversación por voz</h2><p id="voice-session-state" role="status" aria-live="polite" data-state="ready">Preparado</p>
<div class="toolbar"><button id="voice-session-start" type="button" aria-label="Iniciar sesión de voz" title="Iniciar sesión de voz" disabled>&#9654;</button><button id="voice-session-pause" type="button" aria-label="Pausar" title="Pausar" disabled>&#10074;&#10074;</button><button id="voice-session-interrupt" type="button" disabled>Interrumpir y hablar</button><button id="voice-session-stop" type="button" aria-label="Terminar sesión" title="Terminar sesión" disabled>&#9632;</button></div>
<output id="voice-session-note" role="status"></output><h3>Transcripción enviada</h3><p id="voice-transcript" data-user-content></p><button id="voice-edit" type="button" disabled>Corregir en un nuevo turno</button>
<details><summary>Diagnóstico de la sesión</summary><pre id="voice-cycle-metrics"></pre></details></section>'''
CONVERSATION_HTML = CHAT_HTML.replace('<div id="history"', SESSION_CONTROLS+'<div id="history"')
CONVERSATION_HTML = CONVERSATION_HTML.replace('<form id="chat">', '<details id="manual-voice"><summary>Revisión manual</summary>'+CONTROLS+'</details><form id="chat">')
CONVERSATION_HTML = CONVERSATION_HTML.replace('<label>Mensaje<textarea', '<label>Transcripción editable<textarea')
CONVERSATION_HTML = CONVERSATION_HTML.replace('</html>', '<script src="/capture.js"></script><script src="/conversation.js"></script><script src="/vad/ort.wasm.min.js"></script><script src="/vad/vad.bundle.min.js"></script><script src="/vad-capture.js"></script><script src="/voice-cycle.js"></script><script src="/continuous-voice.js"></script></html>')

CAPTURE_WORKLET = '''class JarvisCapture extends AudioWorkletProcessor{process(inputs){const samples=inputs[0]?.[0];if(samples)this.port.postMessage(samples.slice());return true}}registerProcessor('jarvis-capture',JarvisCapture);'''

CAPTURE_JS = '''class JarvisCapture {
constructor(){this.stream=null;this.context=null;this.blocks=[];this.frames=0;this.closed=false}
async start(){
 const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});
 if(this.closed){stream.getTracks().forEach(t=>t.stop());return false}this.stream=stream;
 this.context=new AudioContext();await this.context.resume();
 if(this.closed){await this.release();return false}
 await this.context.audioWorklet.addModule('/capture-worklet.js');
 if(this.closed){await this.release();return false}
 this.rate=this.context.sampleRate;this.input=this.context.createMediaStreamSource(stream);
 this.processor=new AudioWorkletNode(this.context,'jarvis-capture');this.gain=this.context.createGain();this.gain.gain.value=0;
 this.processor.port.onmessage=e=>{if(this.closed)return;const block=e.data,remaining=Math.min(6000000,Math.floor(this.rate*30))-this.frames;if(remaining<=0)return;const part=block.slice(0,remaining);this.blocks.push(part);this.frames+=part.length};
 this.input.connect(this.processor);this.processor.connect(this.gain);this.gain.connect(this.context.destination);this.ready=true;return true
}
async release(){this.closed=true;this.stream?.getTracks().forEach(t=>t.stop());this.input?.disconnect();this.processor?.disconnect();if(this.processor)this.processor.port.onmessage=null;this.gain?.disconnect();if(this.context&&this.context.state!=='closed')await this.context.close()}
async cancel(){await this.release();this.blocks=[];this.frames=0}
async stop(){await this.release();const pcm=new Float32Array(this.frames);let at=0;for(const block of this.blocks){pcm.set(block,at);at+=block.length}this.blocks=[];const size=Math.min(480000,Math.floor(pcm.length*16000/this.rate));const bytes=new ArrayBuffer(44+size*2),view=new DataView(bytes);const str=(at,s)=>{for(let n=0;n<s.length;n++)view.setUint8(at+n,s.charCodeAt(n))};str(0,'RIFF');view.setUint32(4,36+size*2,true);str(8,'WAVE');str(12,'fmt ');view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,16000,true);view.setUint32(28,32000,true);view.setUint16(32,2,true);view.setUint16(34,16,true);str(36,'data');view.setUint32(40,size*2,true);
 for(let n=0;n<size;n++){const start=Math.floor(n*this.rate/16000),end=Math.max(start+1,Math.floor((n+1)*this.rate/16000));let sum=0;for(let k=start;k<end&&k<pcm.length;k++)sum+=pcm[k];const value=Math.max(-1,Math.min(1,sum/(end-start)));view.setInt16(44+n*2,value<0?value*32768:value*32767,true)}return new Uint8Array(bytes)
}}
'''

CONVERSATION_JS = '''(()=>{
let capture=null,pending=null,recordTimer=null,sequence=0,inputBusy=false,configured=false;
const state=text=>q('#conversation-state').textContent=text;
const status=text=>q('#recognition-status').textContent=text;
const notifyCancel=id=>fetch('/api/recognition/cancel',{method:'POST',credentials:'same-origin',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:id})}).catch(()=>{});
function buttons(){q('#record').disabled=!configured||!selected||busy||viewWorking||Boolean(running)||inputBusy;q('#record-stop').disabled=!capture?.ready;q('#recognition-cancel').disabled=!inputBusy;q('#send').disabled=busy||viewWorking||!selected||Boolean(running)||inputBusy}
window.jarvisManualVoiceCleanup=()=>cleanup();
async function cleanup(cancelChat=false){sequence++;clearTimeout(recordTimer);const old=capture;capture=null;if(old)await old.cancel();if(pending){pending.controller.abort();notifyCancel(pending.id);pending=null}inputBusy=false;window.jarvisMicrophoneActive=false;window.jarvisVoice?.stop();if(cancelChat&&active)fetch('/api/cancel',{method:'POST',credentials:'same-origin',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:active})}).catch(()=>{});buttons()}
const lockBefore=lock;lock=function(value){lockBefore(value);buttons()};
const sendBefore=send;send=async function(...args){if(inputBusy)return;state('Preparando respuesta');return sendBefore(...args)};
const eventBefore=event;event=function(p){eventBefore(p);if(p.type==='start'||p.type==='generation')state('Preparando respuesta');if(p.type==='done')state(p.finish_reason==='stop'?'Preparado':p.finish_reason==='cancelled'?'Cancelado':'Respuesta parcial o no completada')};
const loadBefore=load;load=async function(id,token=++epoch){if(id!==selected)await cleanup();if(token!==epoch)return false;const result=await loadBefore(id,token);buttons();return result};
q('#record').onclick=async()=>{if(inputBusy||busy||!selected||!configured)return;await cleanup();const token=++sequence;inputBusy=true;window.jarvisMicrophoneActive=true;window.jarvisVoice?.stop();capture=new JarvisCapture();const recording=capture;buttons();state('Escuchando');status('Solicitando permiso del micrófono…');try{const started=await recording.start();if(sequence!==token||!started)return;status('Grabando');buttons();recordTimer=setTimeout(()=>q('#record-stop').click(),30000)}catch(e){if(sequence===token){await cleanup();state('Preparado');status(e.name==='NotAllowedError'?'Permiso de micrófono denegado.':e.name==='NotFoundError'?'No se ha encontrado un micrófono.':'No se pudo iniciar la grabación.')}}};
q('#record-stop').onclick=async()=>{
 if(!capture)return;clearTimeout(recordTimer);const recording=capture;capture=null;
 const token=sequence,id=submissionKey(),conversation=selected,controller=new AbortController();pending={id,controller};state('Transcribiendo');status('Reconocimiento local');buttons();
 const timer=setTimeout(()=>{if(pending?.id===id){controller.abort();notifyCancel(id)}},65000);
 try{
  const bytes=await recording.stop();window.jarvisMicrophoneActive=false;if(sequence!==token||selected!==conversation)return;
  let binary='';for(let at=0;at<bytes.length;at+=32768)binary+=String.fromCharCode(...bytes.subarray(at,at+32768));
  const r=await fetch('/api/recognition',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':jarvisCSRF},body:JSON.stringify({request_id:id,conversation_id:conversation,audio:btoa(binary)}),signal:controller.signal});
  const result=await r.json();if(sequence!==token||selected!==conversation)return;if(!r.ok)throw Error(result.code||'recognition_failed');
  q('#message').value=result.text.normalize('NFC');window.jarvisInputOrigin={conversation,transcription:q('#message').value,recognition_request_id:id};q('#message').dispatchEvent(new Event('input'));q('#message').focus();
  q('#recognition-metrics').textContent=JSON.stringify({transcription_seconds:result.transcription_seconds,audio_seconds:result.audio_seconds,...result.metrics},null,2);state('Preparado');status('Transcripción lista para revisar y enviar.');
 }catch(e){if(sequence===token){state('Preparado');const codes={recognition_silence:'No se ha detectado voz. Repite la grabación.',recognition_no_speech:'No se ha reconocido voz. Repite la grabación.',recognition_timeout:'Se agotó el plazo de transcripción.',recognition_busy:'El reconocimiento está ocupado.',recognition_unavailable:'Reconocimiento no disponible en este despliegue.'};status(e.name==='AbortError'?'Transcripción cancelada o plazo agotado.':codes[e.message]||'No se pudo transcribir. Repite o escribe el mensaje.')}}
 finally{clearTimeout(timer);if(sequence===token){pending=null;inputBusy=false;window.jarvisMicrophoneActive=false;buttons()}}
};
q('#recognition-cancel').onclick=async()=>{await cleanup();state('Preparado');status('Grabación o transcripción cancelada.')};
addEventListener('jarvis-speech-state',e=>{if(e.detail==='Leyendo')state('Hablando');else if(e.detail==='Lectura en pausa')state('Lectura en pausa');else if(e.detail==='Lectura terminada'||e.detail==='Lectura detenida'||e.detail.includes('no disponible')||e.detail.includes('agotado'))state(busy?'Preparando respuesta':'Preparado')});
addEventListener('pagehide',()=>{cleanup(false)});if('BroadcastChannel'in window){const channel=new BroadcastChannel('jarvis-auth');channel.onmessage=()=>cleanup(true)}
addEventListener('jarvis-conversation-deleted',e=>{if(selected===e.detail.id)cleanup()});
sessionReady.then(async()=>{const logout=q('#logout').onclick;q('#logout').onclick=async()=>{await cleanup(true);return logout()};if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia){status('El micrófono requiere https://jarvis.home con certificado de confianza. El chat escrito sigue disponible.');return}if(!window.AudioWorkletNode){status('Este navegador no permite la captura de audio local.');return}const settings=await recognitionSettings();configured=settings.availability==='configured';status(configured?'':'Reconocimiento no instalado; el chat escrito sigue disponible.');buttons()}).catch(()=>cleanup());
})();'''
