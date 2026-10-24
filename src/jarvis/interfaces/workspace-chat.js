(()=>{
const layout=q('.conversation-layout'),side=q('#sidebar'),toggle=q('#history-toggle');
function historyOpen(open,focus=false){layout.dataset.historyOpen=String(open);toggle.setAttribute('aria-expanded',String(open));const modal=open&&matchMedia('(max-width:800px)').matches;q('main').inert=modal;if(modal){side.setAttribute('role','dialog');side.setAttribute('aria-modal','true')}else{side.removeAttribute('role');side.removeAttribute('aria-modal')}if(focus)(open?side.querySelector('button'):toggle).focus()}
historyOpen(matchMedia('(min-width:801px)').matches);
matchMedia('(max-width:800px)').addEventListener('change',()=>historyOpen(false));
toggle.onclick=()=>historyOpen(layout.dataset.historyOpen!=='true',true);q('#history-close').onclick=()=>historyOpen(false,true);
addEventListener('jarvis-conversation-selected',()=>{if(matchMedia('(max-width:800px)').matches)historyOpen(false,true)});
const newBefore=q('#new').onclick;q('#new').onclick=async()=>{const created=await newBefore();if(created&&matchMedia('(max-width:800px)').matches){historyOpen(false);q('#message').focus()}};
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&layout.dataset.historyOpen==='true'&&matchMedia('(max-width:800px)').matches)historyOpen(false,true);
 if(e.key==='Tab'&&layout.dataset.historyOpen==='true'&&matchMedia('(max-width:800px)').matches){const nodes=[...side.querySelectorAll('button:not(:disabled),a[href]')];const first=nodes[0],last=nodes.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}}
});
q('#conversation-options').onclick=e=>q('#conversation-panel').dispatchEvent(new CustomEvent('workspace-open',{detail:e.currentTarget}));
let voiceLoaded=null,modeToken=0;const loadedScripts=new Set();
function script(src){return new Promise((resolve,reject)=>{const el=document.createElement('script');el.src=src;el.onload=resolve;el.onerror=()=>{el.remove();reject(Error('No se pudo cargar la voz.'))};document.body.append(el)})}
async function ensureVoice(){
 if(!voiceLoaded)voiceLoaded=(async()=>{for(const src of ['/capture.js','/conversation.js','/vad/ort.wasm.min.js','/vad/vad.bundle.min.js','/vad-capture.js','/voice-cycle.js','/continuous-voice.js'])if(!loadedScripts.has(src)){await script(src);loadedScripts.add(src)}})().catch(e=>{voiceLoaded=null;throw e});
 return voiceLoaded;
}
async function mode(voice,push=false){
 const token=++modeToken;
 if(!voice){await window.jarvisVoiceCycle?.stop('navigation');await window.jarvisManualVoiceCleanup?.();await window.jarvisVoice?.stop()}
 if(token!==modeToken)return;
 q('#voice-pane').hidden=!voice;q('#text-mode').setAttribute('aria-pressed',String(!voice));q('#voice-mode').setAttribute('aria-pressed',String(voice));
 requestAnimationFrame(follow);
 if(push)history.pushState(null,'',voice?'/conversation':'/');
 if(voice){try{await ensureVoice();if(token!==modeToken){await window.jarvisVoiceCycle?.stop();await window.jarvisManualVoiceCleanup?.()}}catch(e){q('#voice-session-note').textContent=window.jarvisI18n?.t(e.message)||e.message}}
}
q('#text-mode').onclick=()=>mode(false,true);q('#voice-mode').onclick=()=>mode(true,true);
function route(){mode(location.hash==='#voice'||!location.hash&&location.pathname==='/conversation')}
addEventListener('popstate',route);route();
addEventListener('pagehide',()=>{clearTimeout(poll);window.jarvisManualVoiceCleanup?.();window.jarvisVoiceCycle?.stop('navigation');window.jarvisVoice?.stop()});
function recoverView(){if(selected&&viewTarget===selected&&!document.hidden)load(selected).catch(fail)}
document.addEventListener('visibilitychange',()=>{if(document.hidden){clearTimeout(poll);window.jarvisVoice?.stop()}else recoverView()});
addEventListener('pageshow',e=>{if(e.persisted)recoverView()});
q('#message').addEventListener('input',e=>{e.target.style.height='auto';e.target.style.height=Math.min(144,e.target.scrollHeight)+'px'});
})();
