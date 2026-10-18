function effectiveOptions(form,values,overrides={},scope='preferencias'){
 const names={auto:'Automática',manual:'Manual',disabled:'Desactivada',automatic:'Automática',requested:'Bajo petición',standard:'Estándar',extended:'Extendido'};
 for(const el of form.querySelectorAll('[name]')){const label=el.closest('label');if(!label||!(el.name in values))continue;let badge=label.querySelector('.effective');if(!badge){badge=document.createElement('span');badge.className='effective';label.append(badge)}const t=window.jarvisI18n?.t||((s)=>s);badge.textContent=t('Efectivo:')+' '+t(names[values[el.name]]||String(values[el.name]))+' / '+t(Object.hasOwn(overrides,el.name)?'propio':'heredado')}
}
function placeNotice(){} // Notices have stable, section-local positions.
function patchDiagnostic(pre,data){const text=JSON.stringify(data,null,2),detail=pre.closest('details');pre.jarvisLatest=text;
 if(!detail||!detail.open||!pre.textContent){if(pre.textContent!==text)pre.textContent=text}
 if(detail&&!detail.jarvisRefresh){const button=document.createElement('button');button.type='button';button.textContent=window.jarvisI18n?.t('Actualizar diagnóstico')||'Actualizar diagnóstico';button.onclick=()=>{pre.textContent=pre.jarvisLatest};detail.insertBefore(button,pre);detail.jarvisRefresh=true;detail.addEventListener('toggle',()=>{if(detail.open&&pre.textContent!==pre.jarvisLatest)pre.textContent=pre.jarvisLatest})}
}
