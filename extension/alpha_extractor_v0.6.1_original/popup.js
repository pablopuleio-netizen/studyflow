const status = document.querySelector('#status');
const buttons = [...document.querySelectorAll('button')];
async function run(all) {
  buttons.forEach(b => b.disabled = true);
  status.textContent = 'Relevando estructura visible…';
  try {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    if (!tab?.url?.startsWith('https://alpha-cr.com.ar/')) throw Error('Abrí una visita en alpha-cr.com.ar.');
    const injected = await chrome.scripting.executeScript({target:{tabId:tab.id},func:extract,args:[all]});
    if (!Array.isArray(injected) || injected.length === 0) {
      throw Error('Alpha no devolvió un resultado. Recargá la visita y probá nuevamente.');
    }
    const result = injected[0];
    if (!result || !Object.prototype.hasOwnProperty.call(result, 'result')) {
      throw Error('La captura terminó sin respuesta del formulario. Puede estar dentro de un marco no accesible o haberse actualizado la página.');
    }
    const data = result.result;
    if (data == null || typeof data !== 'object') {
      throw Error('Alpha devolvió una respuesta vacía. Probá Capturar formulario abierto y, si persiste, enviá el diagnóstico.');
    }
    if (data.error) throw Error(String(data.error));
    if (!Array.isArray(data.formularios)) {
      throw Error('La respuesta no contiene la lista de formularios esperada.');
    }
    const blob = new Blob([JSON.stringify(data,null,2)],{type:'application/json'});
    const href = URL.createObjectURL(blob);
    const a=document.createElement('a');a.href=href;
    a.download=`StudyFlow_Alpha_v06_${new Date().toISOString().slice(0,10)}.json`;
    a.click();setTimeout(()=>URL.revokeObjectURL(href),10000);
    const total=data.formularios.reduce((n,f)=>n+f.campos.length,0);
    status.textContent=`Listo: ${data.formularios.length} formulario(s), ${total} campos.\nAdvertencias: ${data.resumen.calidad.conAdvertencias}. JSON descargado.`;
  } catch(e){const message=e && typeof e.message==='string' ? e.message : String(e||'Error desconocido'); status.textContent='No se pudo completar: '+message;}
  finally{buttons.forEach(b => b.disabled = false);}
}
document.querySelector('#single').onclick=()=>run(false);
document.querySelector('#all').onclick=()=>run(true);

async function extract(scanAll) {
  const items=['Proceso de toma del consentimiento informado','Criterios de elegibilidad','Cuestionarios','Demografía','Antecedentes pre-especificados','Antecedentes médicos','Uso de sustancias','Medicación de interés','Medicación Concomitante','Signos vitales','Datos Antropométricos','Examen físico completo','Electrocardiograma','Laboratorio','Eventos Adversos'];
  const visible=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'&&getComputedStyle(e).display!=='none';};
  const clean=s=>(s||'').replace(/\s+/g,' ').replace(/\*/g,'').trim().slice(0,140);
  const central=e=>{const r=e.getBoundingClientRect();return visible(e)&&r.left>=innerWidth*.20&&r.left<innerWidth*.85;};
  const menu=()=>[...document.querySelectorAll('button,a,[role="button"]')].filter(visible);
  function activeName(){const m=menu().filter(e=>items.some(n=>clean(e.innerText).toLowerCase()===n.toLowerCase()));return m.find(e=>/active|selected|primary/i.test(String(e.className)))?.innerText.trim()||'Formulario visible';}
  function pathOf(el){const parts=[];let n=el;while(n&&n.nodeType===1&&parts.length<6&&n!==document.body){let s=n.tagName.toLowerCase();if(n.id){s+='#'+n.id;parts.unshift(s);break;}const cls=[...n.classList].filter(x=>!/(active|selected|focus|error)/i.test(x)).slice(0,2);if(cls.length)s+='.'+cls.join('.');const p=n.parentElement;if(p){const same=[...p.children].filter(x=>x.tagName===n.tagName);if(same.length>1)s+=`:nth-of-type(${same.indexOf(n)+1})`;}parts.unshift(s);n=p;}return parts.join(' > ');}
  function capture(name){
    const controls=[...document.querySelectorAll('input,select,textarea,[role="radio"],[role="checkbox"]')].filter(e=>central(e)&&!['hidden','password','submit','button','reset'].includes(e.type));
    const textNodes=[...document.querySelectorAll('label,.form-label,[class*="label"],legend,th')].filter(visible).map(e=>({el:e,text:clean(e.textContent),r:e.getBoundingClientRect()})).filter(x=>x.text&&x.text.length<=140&&!x.el.querySelector('input,select,textarea'));
    const headings=[...document.querySelectorAll('h1,h2,h3,h4,h5,h6,legend,[role="heading"],.card-title,.section-title')].filter(visible).map(e=>({el:e,text:clean(e.textContent),top:e.getBoundingClientRect().top})).filter(x=>x.text&&x.text.length<120);
    const labelFor=e=>{
      if(e.id){const l=document.querySelector(`label[for="${CSS.escape(e.id)}"]`);if(l)return clean(l.textContent);}
      const wrap=e.closest('label');if(wrap)return clean(wrap.textContent);
      const aria=e.getAttribute('aria-label')||e.getAttribute('title');if(aria)return clean(aria);
      const described=(e.getAttribute('aria-labelledby')||'').split(/\s+/).map(id=>document.getElementById(id)?.textContent).filter(Boolean).join(' ');if(described)return clean(described);
      const r=e.getBoundingClientRect();
      const near=textNodes.map(x=>({...x,dy:Math.abs(r.top-x.r.bottom),dx:Math.abs(r.left-x.r.left)})).filter(x=>x.dy<70&&x.dx<150).sort((a,b)=>a.dy-b.dy||a.dx-b.dx);
      return near[0]?.text||clean(e.getAttribute('placeholder'))||'';
    };
    const campos=controls.map((e,i)=>{
      const r=e.getBoundingClientRect(), label=labelFor(e);
      const heading=headings.filter(h=>h.top<=r.top+2).sort((a,b)=>b.top-a.top)[0]?.text||'';
      const section=e.closest('fieldset,[role="group"],.card,.panel,.form-section,section')||e.parentElement?.parentElement;
      const sectionTitle=clean(section?.querySelector('legend,h1,h2,h3,h4,h5,.card-title,.section-title')?.textContent)||heading;
      const selectOpts=e.tagName==='SELECT'?[...e.options].map(o=>clean(o.textContent)).filter(Boolean).slice(0,100):undefined;
      const unitCandidates=[...document.querySelectorAll('small,span,.input-group-text,.unit')].filter(visible).map(x=>({t:clean(x.textContent),r:x.getBoundingClientRect()})).filter(x=>x.t.length<=16&&Math.abs(x.r.top-r.top)<28&&x.r.left>=r.right-5&&x.r.left<r.right+150);
      const repeatAncestor=e.closest('tr,[class*="repeat"],[class*="repeater"],[class*="array"],[data-row],.input-group')||null;
      const row= e.closest('tr');
      const table=row?.closest('table');
      const tableHeaders=table?[...table.querySelectorAll('thead th,thead td')].map(x=>clean(x.textContent)).filter(Boolean):[];
      const required=!!e.required||e.getAttribute('aria-required')==='true'||!!e.closest('.form-group,.mb-3,.form-field')?.querySelector('.required,[class*="required"]');
      const type=e.tagName==='INPUT'?(e.type||'text'):e.getAttribute('role')||e.tagName.toLowerCase();
      const dateParts=e.tagName==='SELECT'&&/día|dia|mes|año|ano/i.test(label);
      const time=/hora|time/i.test(label);
      const name=label||'Sin etiqueta detectada';
      return {id:`f${i+1}`,etiqueta:name,grupo:sectionTitle||heading||'Sin grupo detectado',tipo:type,unidad:unitCandidates[0]?.t||null,obligatorio:required,opciones:selectOpts,
        atributos:{multiple:!!e.multiple,step:e.getAttribute('step')||null,min:e.getAttribute('min')||null,max:e.getAttribute('max')||null,accept:e.getAttribute('accept')||null},
        repetible:!!row||!!repeatAncestor,tabla:table?{encabezados:tableHeaders,selector:pathOf(table)}:null,parteFecha:dateParts,requiereHora:time,
        selectorEstructural:pathOf(e),confianzaEtiqueta:label?(e.labels?.length||e.id||e.getAttribute('aria-labelledby')?'alta':'media'):'baja'};
    });
    const tables=[...document.querySelectorAll('table')].filter(central).map(t=>({encabezados:[...t.querySelectorAll('thead th,thead td')].map(x=>clean(x.textContent)).filter(Boolean),filasVisibles:t.querySelectorAll('tbody tr').length,selector:pathOf(t),accionesCercanas:[...t.parentElement.querySelectorAll('button,[role="button"]')].filter(visible).map(x=>clean(x.textContent)).filter(Boolean)}));
    const fileInputs=[...document.querySelectorAll('input[type="file"]')].filter(central).map(e=>({tipo:'archivo',multiple:!!e.multiple,acepta:e.accept||null,selector:pathOf(e),label:labelFor(e)||'Sin etiqueta'}));
    const validationControls=[...document.querySelectorAll('input[type="checkbox"], [role="checkbox"]')].filter(central).map(e=>({etiqueta:labelFor(e)||'Sin etiqueta',contexto:clean(e.closest('.form-group,.form-check,.form-field,td')?.textContent),selector:pathOf(e)})).filter(x=>/valid|verific|revis|aprob/i.test(x.etiqueta+' '+x.contexto));
    const actions=[...document.querySelectorAll('button,[role="button"],a')].filter(central).map(e=>clean(e.innerText||e.getAttribute('aria-label'))).filter(t=>/^(agregar|añadir|nuevo|nueva|sí|si|no|editar|eliminar|quitar|validar|adjuntar|cargar)/i.test(t));
    const groups=[...new Set(campos.map(c=>c.grupo).filter(x=>x!=='Sin grupo detectado'))];
    const byGroup=Object.entries(campos.reduce((a,c)=>((a[c.grupo]??=[]).push(c.etiqueta),a),{})).map(([grupo,etiquetas])=>({grupo,cantidadCampos:etiquetas.length,etiquetas}));
    const duplicates=campos.reduce((a,c)=>((a[c.etiqueta]??=[]).push(c.id),a),{});
    const duplicateLabels=Object.entries(duplicates).filter(([k,v])=>k!=='Sin etiqueta detectada'&&v.length>1).map(([etiqueta,ids])=>({etiqueta,ids}));
    const unlabeled=campos.filter(c=>c.confianzaEtiqueta==='baja').map(c=>c.id);
    const warnings=[];if(unlabeled.length)warnings.push({tipo:'campos_sin_etiqueta',cantidad:unlabeled.length,ids:unlabeled});if(duplicateLabels.length)warnings.push({tipo:'etiquetas_repetidas',cantidad:duplicateLabels.length,detalle:duplicateLabels});
    if(campos.some(c=>c.repetible)&&!tables.length)warnings.push({tipo:'posible_repetidor_sin_tabla',detalle:'Hay controles dentro de filas o contenedores repetibles, pero no una tabla HTML detectada.'});
    return {nombre:name,campos,grupos,camposPorGrupo:byGroup,tablas,archivos:fileInputs,controlesValidacion:validationControls,acciones:[...new Set(actions)],
      relaciones:{dependencias:'No inferidas automáticamente en V6: requieren evidencia explícita de estructura/atributos para evitar falsos positivos.'},
      calidad:{totalCampos:campos.length,sinEtiqueta:unlabeled.length,etiquetasRepetidas:duplicateLabels.length,advertencias:warnings},
      diagnostico:{controlesVisibles:controls.length,nota:'Solo metadatos estructurales; no se leen valores introducidos ni contenido de archivos. No se activan controles ni se envían formularios.'}};
  }
  if(!scanAll)return {version:6,formularios:[capture(activeName())],nota:'V6: extracción estructural conservadora.'};
  const formularios=[];
  for(const name of items){const target=menu().find(e=>clean(e.innerText).toLowerCase()===name.toLowerCase());if(!target)continue;target.click();await new Promise(resolve=>setTimeout(resolve,650));formularios.push(capture(name));}
  const allFields=formularios.reduce((n,f)=>n+f.campos.length,0), warnings=formularios.filter(f=>f.calidad.advertencias.length).length;
  return {version:6,formularios,resumen:{formularios:formularios.length,totalCampos:allFields,calidad:{conAdvertencias:warnings}},nota:'V6 conserva selectores estructurales, grupos conservadores, tablas, adjuntos, controles de validación y advertencias. No lee valores clínicos ni contenido de archivos.'};
}
