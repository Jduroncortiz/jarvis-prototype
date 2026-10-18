"""One local catalogue for the shell. Saved and generated content is excluded."""
LANGUAGE_JS = r'''(()=>{
let locale=localStorage.getItem('jarvis-ui-language')==='en'?'en':'es',translations={},loaded=false;
const originals=new WeakMap(),attributes=new WeakMap();
const protectedNode=el=>el?.closest('script,style,pre,textarea,.content,#list,#title,.evidence a,.evidence button,#editing,[data-user-content]');
function t(text){return locale==='en'?(translations[text.normalize('NFC')]??text):text}
function chrome(text){
 if(locale!=='en')return text;
 if(translations[text.trim()])return text.replace(text.trim(),translations[text.trim()]);
 // These are fixed UI grammars, not a translation of arbitrary user/model text.
 if(/^ (?:\/|\|) /.test(text))return text;
 if(/^Tú \/ |^Jarvis \/ /.test(text))return text.split(' / ').map(t).join(' / ');
 const identity=text.match(/^([a-zA-Z0-9_.-]{3,64}) \/ (Administrador|Usuario)(?: \/ (activa|deshabilitada))?$/);
 if(identity)return identity[1]+' / '+t(identity[2])+(identity[3]?' / '+(identity[3]==='activa'?'enabled':'disabled'):'');
 const effective=text.match(/^Efectivo: (.*?) \/ (propio|heredado de (.*))$/);
 if(effective)return 'Effective: '+t(effective[1])+' / '+(effective[2]==='propio'?'override':'inherited from '+t(effective[3]));
 const mode=text.match(/^Modo efectivo: (.*?)\. Motor: (.*?)\. Resolución: (.*?)\. Meteorología: (.*?)\. (.*)$/);
 if(mode)return `Effective mode: ${t(mode[1])}. Engine: ${t(mode[2])}. Resolution: ${t(mode[3])}. Weather: ${t(mode[4])}. ${t(mode[5])}`;
 const limits=text.match(/^Límites globales: (\d+) tokens de salida, (\d+) s, (\d+) conversaciones por cuenta\.$/);
 if(limits)return `Global limits: ${limits[1]} output tokens, ${limits[2]} s, ${limits[3]} conversations per account.`;
 const voice=text.match(/^Voz no disponible \(([^)]+)\); el texto sigue disponible\.$/);
 if(voice)return `Voice unavailable (${voice[1]}); the text is still available.`;
 const active=text.match(/^Activo confirmado: (.*?) \| (.*?) \| Contexto: (\d+) tokens$/);
 if(active)return `Confirmed active: ${active[1]} | ${t(active[2])} | Context: ${active[3]} tokens`;
 const availability=text.match(/^Disponibilidad: (.*?)\. Edad de sonda: (.*?); confirmacion: (.*?) \(vigencia (.*?) s\)\. Ultima identidad confirmada: (.*?); no implica disponibilidad actual\.$/);
 if(availability)return `Availability: ${t(availability[1])}. Probe age: ${availability[2]}; confirmation: ${availability[3]} (TTL ${availability[4]} s). Last confirmed identity: ${availability[5]}; this does not imply current availability.`;
 const resolution=text.match(/^(Activada|Desactivada)\. Límites globales: (\d+) pasos, (\d+) consultas, (\d+) inferencias; comparten el plazo del turno\. Las valoraciones del modelo no verifican la verdad\.$/);
 if(resolution)return `${resolution[1]==='Activada'?'Enabled':'Disabled'}. Global limits: ${resolution[2]} steps, ${resolution[3]} queries, ${resolution[4]} inferences; shared turn deadline. Model assessments do not establish truth.`;
 const services=text.match(/^General: (.*?)\. Meteorología: (.*?)\. (Configurados; disponibilidad externa se comprueba en cada consulta\.|Servicio tools no instalado\.) Las preferencias personales controlan las consultas; el modelo no controla estos servicios\.$/);
 if(services)return `General: ${t(services[1])}. Weather: ${t(services[2])}. ${services[3].startsWith('Configurados')?'Configured; external availability checked on each query.':'Tools service not installed.'} Personal preferences control queries; the model does not control these services.`;
 const browsing=text.match(/^Navegación: (.*)$/);if(browsing)return 'Browsing: '+t(browsing[1]);
 const profile=text.match(/^(.*?) \((presente, hash por verificar|tamaño incorrecto|no instalado)\)$/);
 if(profile)return profile[1]+' ('+({'presente, hash por verificar':'present, hash not verified','tamaño incorrecto':'incorrect size','no instalado':'not installed'}[profile[2]])+')';
 return text;
}
function render(root=document.body){if(!root||!loaded)return;const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let node;while(node=walker.nextNode()){if(protectedNode(node.parentElement))continue;const previous=originals.get(node),raw=previous&&node.data===previous.output?previous.raw:node.data;const output=chrome(raw);originals.set(node,{raw,output});if(node.data!==output)node.data=output}
 const elements=root.querySelectorAll?.('[title],[aria-label],[placeholder]')||[];for(const el of elements){if(protectedNode(el))continue;let saved=attributes.get(el)||{};for(const name of ['title','aria-label','placeholder'])if(el.hasAttribute(name)){const prior=saved[name],now=el.getAttribute(name),raw=prior&&prior.output===now?prior.raw:now,output=chrome(raw);saved[name]={raw,output};if(output!==now)el.setAttribute(name,output)}attributes.set(el,saved)}document.documentElement.lang=locale}
function set(value){locale=value==='en'?'en':'es';localStorage.setItem('jarvis-ui-language',locale);render();dispatchEvent(new CustomEvent('jarvis-language',{detail:locale}))}
window.jarvisI18n={t,render,set,get language(){return locale}};
const ready=fetch('/i18n/en.json',{credentials:'same-origin'}).then(r=>r.json()).then(data=>{translations=data;loaded=true});
addEventListener('DOMContentLoaded',async()=>{await ready;
 const observer=new MutationObserver(records=>{for(const record of records){const root=record.type==='characterData'?record.target.parentElement:record.target;if(!protectedNode(root))render(root)}});observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['title','aria-label','placeholder']});
 if(location.pathname==='/login'){const label=document.createElement('label');label.textContent='Idioma / Language';const select=document.createElement('select');select.id='login-language';select.innerHTML='<option value="es">Español</option><option value="en">English</option>';select.value=locale;select.onchange=()=>set(select.value);label.append(select);document.querySelector('#login').before(label)}
 if(typeof sessionReady!=='undefined')sessionReady.then(actor=>{set(actor.languages?.ui||'es');if(location.pathname==='/account'){const section=document.createElement('section');section.innerHTML='<h2>Idiomas / Languages</h2><form id="languages"><label>Idioma de la interfaz<select name="ui"><option value="es">Español</option><option value="en">English</option></select></label><small>Solo cambia los controles; no traduce el historial.</small><label>Idioma predeterminado de respuesta<select name="response"><option value="es">Español</option><option value="en">English</option></select></label><small>También se usa para reconocer la voz. Una instrucción explícita prevalece en la respuesta de ese turno.</small><button>Guardar idiomas</button></form>';
 const form=section.querySelector('form');for(const key of ['ui','response'])form.elements[key].value=actor.languages[key];form.onsubmit=async e=>{e.preventDefault();try{const data=await api('/api/languages',Object.fromEntries(new FormData(form)));set(data.languages.ui);document.querySelector('#notice').textContent=t('Preferencias guardadas')}catch(error){showError(error)}};document.querySelector('main').insertBefore(section,document.querySelector('main section'));render(section)}}).catch(()=>{});
 render();
});
})();'''
