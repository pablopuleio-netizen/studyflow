import fs from 'fs';
import path from 'path';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';
import { JSDOM } from 'jsdom';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const extractorSrc = fs.readFileSync(path.join(root, 'alpha_extractor', 'extractor.js'), 'utf8');
const referencePath = 'C:/Users/pulei/Downloads/StudyFlow_Alpha_formularios_2026-11-28 (5).json';
const results = [];

function check(name, condition, detail) {
  results.push({ name, ok: !!condition, detail: detail || '' });
}

const names = [
  'Proceso de toma del consentimiento informado',
  'Criterios de elegibilidad',
  'Cuestionarios',
  'Demografía',
  'Antecedentes pre-especificados',
  'Antecedentes médicos',
  'Uso de sustancias',
  'Medicación de interés',
  'Medicación Concomitante',
  'Signos vitales',
  'Datos Antropométricos',
  'Examen físico completo',
  'Electrocardiograma',
  'Laboratorio',
  'Eventos Adversos'
];

function panel(name, index) {
  if (index === 5 || index === 8) {
    return `<section data-form="${index}" style="display:none"><button type="button">Si</button><button type="button">No</button><button type="button">Agregar</button></section>`;
  }
  const rows = index === 9
    ? `<table><thead><tr><th>Hora</th><th>PA</th></tr></thead><tbody>
        <tr><td><input name="sv_hora_1" aria-label="Hora" value="09:00"></td><td><input name="sv_pa_1" aria-label="PA sistólica" value="120"></td><td><input aria-label="PA diastólica" value="80"></td><td><input aria-label="FC" value="70"></td></tr>
        <tr><td><input name="sv_hora_2" aria-label="Hora" value="10:00"></td><td><input name="sv_pa_2" aria-label="PA sistólica" value="130"></td><td><input aria-label="PA diastólica" value="85"></td><td><input aria-label="FC" value="72"></td></tr>
        <tr><td><input name="sv_hora_3" aria-label="Hora" value="11:00"></td><td><input aria-label="PA sistólica" value="128"></td><td><input aria-label="PA diastólica" value="82"></td><td><input aria-label="FC" value="74"></td></tr>
       </tbody></table>`
    : '';
  const consent = index === 0
    ? `<div>Fecha de toma del consentimiento
         <select name="mes"><option value="">mes</option><option value="10" selected>oct</option></select>
         <select name="dia"><option value="">dia</option><option value="5" selected>5</option></select>
         <select name="anio"><option value="">año</option><option value="2026" selected>2026</option></select>
       </div>
       <label>Horario de inicio de lectura del consentimiento<input value="16:00"></label>
       <label>Horario de fin del proceso<input value="16:45"></label>
       <select name="anio_suelto"><option>año</option><option value="2026" selected>2026</option></select>`
    : '';
  const early = index === 10 ? `<label>Horario del procedimiento<input value="08:00"></label>` : '';
  const conditional = index === 12
    ? `<div data-show-if="ecg=anormal"><input name="ecg_detalle" aria-label="Detalle" data-show-if="ecg=anormal"></div>`
    : '';
  const files = index === 13
    ? `<input type="file" name="lab_pdf" aria-label="Informe de laboratorio">
       <label>Fecha de revisión<input value="2020-01-01"></label>
       <label>Archivo validado <input type="checkbox" name="lab_ok" checked></label>
       <label>Archivo validado segundo <input type="checkbox" name="lab_ok_2"></label>`
    : '';
  const extra = Array.from({ length: index + 1 }, (_, n) => `<label>Campo ${n}<input name="f${index}_${n}"></label>`).join('');
  const shadow = index === 0 ? '<div id="shadow-host"></div>' : '';
  return `<section data-form="${index}" style="display:${index === 0 ? 'block' : 'none'}">${consent}${early}${rows}${conditional}${files}${extra}${shadow}</section>`;
}

const html = `<!doctype html><html><body>
<nav>${names.map((name, i) => `<button type="button" data-key="${i}">${name}</button>`).join('')}</nav>
<main>${names.map((name, i) => panel(name, i)).join('')}</main>
<div data-x="1100"><p>Evolución del Participante. Signos vitales 120/80 y 130/85. Electrocardiograma dentro de lo esperado. Firmado por: Gatto Maria Gabriela. Fecha creación: 05/10/2026 17:36</p></div>
</body></html>`;

const dom = new JSDOM(html, { pretendToBeVisual: true, runScripts: 'dangerously' });
const { window } = dom;
window.innerWidth = 1400;
window.HTMLElement.prototype.getBoundingClientRect = function () {
  const marked = this.closest && this.closest('[data-x]');
  const x = Number((this.getAttribute && this.getAttribute('data-x')) || (marked && marked.getAttribute('data-x')) || 420);
  return { width: 120, height: 24, top: 80, left: x, right: x + 120, bottom: 104, x, y: 80 };
};
window.document.querySelectorAll('nav button').forEach(button => {
  button.addEventListener('click', () => {
    window.document.querySelectorAll('[data-form]').forEach(section => {
      section.style.display = 'none';
    });
    const panelNode = window.document.querySelector(`[data-form="${button.dataset.key}"]`);
    panelNode.style.display = 'block';
    button.setAttribute('aria-selected', 'true');
  });
});
const host = window.document.querySelector('[data-form="0"] #shadow-host') || window.document.getElementById('shadow-host');
const shadow = host.attachShadow({ mode: 'open' });
shadow.innerHTML = '<input name="sombra" aria-label="Campo en sombra">';
const script = window.document.createElement('script');
script.textContent = extractorSrc;
window.document.body.appendChild(script);
if (typeof window.__SF_EXTRACT__ !== 'function') throw new Error('El extractor no se registró en la ventana de prueba');

const open = await window.__SF_EXTRACT__(false);
check('formulario abierto responde objeto', open && open.ok === true && Array.isArray(open.formularios), open && open.error);
check('formulario abierto tiene campos', open.formularios[0].campos.length > 0, String(open.formularios[0].campos.length));
check('ids estables', open.formularios[0].campos.every(field => /^sf_[0-9a-f]+$/.test(field.id)));
const again = await window.__SF_EXTRACT__(false);
check('ids no cambian en una segunda captura', again.formularios[0].campos[0].id === open.formularios[0].campos[0].id);
check('lee el horario de fin', open.formularios[0].campos.some(field => field.valor === '16:45'));
check('fecha del consentimiento en tres listas', open.formularios[0].campos.filter(field => field.valor === 'oct' || field.valor === '5' || field.valor === '2026').length >= 3);

const all = await window.__SF_EXTRACT__(true);
check('recorrido de 15 secciones', all.formularios.length === 15, String(all.formularios.length) + ' omitidos ' + JSON.stringify(all.diagnostico.omitidos));
const vitales = all.formularios.find(form => form.nombre === 'Signos vitales');
check('tres tomas de signos', vitales.tomas.length === 3 && vitales.tomas[0].sistolica === '120' && vitales.tomas[2].fc === '74', JSON.stringify(vitales.tomas));
check('repeticiones legitimas', vitales.calidad.advertencias.every(item => item.tipo !== 'etiquetas_mal_asociadas'));
check('tabla detectada', vitales.tablas.length === 1);
const ecg = all.formularios.find(form => form.nombre === 'Electrocardiograma');
check('dependencia solo con atributo', ecg.relaciones.dependencias.length === 1, JSON.stringify(ecg.relaciones.dependencias));
const lab = all.formularios.find(form => form.nombre === 'Laboratorio');
check('adjunto', lab.archivos.length === 1);
check('validación tildada y destildada', lab.controlesValidacion.some(item => item.estado === 'tildado') && lab.controlesValidacion.some(item => item.estado === 'destildado'));
const validationTotal = all.formularios.reduce((n, form) => n + form.controlesValidacion.length, 0);
check('radar por informe', all.radarLaboratorio.informes.length === validationTotal && lab.controlesValidacion.length === 2, String(all.radarLaboratorio.informes.length));
const antecedentes = all.formularios.find(form => form.nombre === 'Antecedentes médicos');
const concomitante = all.formularios.find(form => form.nombre === 'Medicación Concomitante');
check('antecedentes sin registros visibles', antecedentes.estadoSeccion === 'sin_registros_visibles' && antecedentes.campos.length === 0);
check('medicación concomitante sin registros visibles', concomitante.estadoSeccion === 'sin_registros_visibles');
check('evolución capturada', all.evolucionLibre.capturado === true && /gatto/i.test(all.evolucionLibre.firma || ''));
check('contraste de tomas', all.auditores.coherencia.hallazgos.some(item => item.regla === 'conteo_de_tomas_distinto_al_narrado' && item.severidad === 'revision'));
check('procedimiento anterior al consentimiento', all.auditores.temporal.hallazgos.some(item => item.regla === 'procedimiento_anterior_al_consentimiento' && item.severidad === 'revision'));
const validated = all.radarLaboratorio.informes.find(item => item.estado === 'tildado');
const pending = all.radarLaboratorio.informes.find(item => item.estado === 'destildado');
check('validado no alerta', validated.efecto === 'sin_alerta');
check('siete días sin validar', pending.efecto === 'alertar_medico_y_study_coordinators', pending.motivo);
check('documental ejecutado', all.auditores.documental.estado === 'ejecutado');
const total = all.formularios.reduce((n, form) => n + form.campos.length, 0);
check('formulario extenso suma campos', total > 100, String(total));
check('resumen presente', all.resumen.totalCampos === total);

const shadowFields = open.formularios[0].campos.filter(field => field.referenciaEstructural === 'sombra');
check('shadow DOM abierto', shadowFields.length === 1, String(shadowFields.length));

window.__SF_BUSY__ = true;
const busy = await window.__SF_EXTRACT__(false);
check('captura duplicada bloqueada', busy.ok === false && busy.etapa === 'concurrencia');
window.__SF_BUSY__ = false;

const originalClosest = window.Element.prototype.closest;
window.Element.prototype.closest = () => { throw new Error('fallo de DOM simulado'); };
const failed = await window.__SF_EXTRACT__(false);
window.Element.prototype.closest = originalClosest;
check('error de captura con etapa', failed.ok === false && failed.etapa === 'captura' && /fallo de DOM/.test(failed.error), failed.error);

const require = createRequire(import.meta.url);
globalThis.document = {
  querySelector: () => ({ textContent: '', onclick: null }),
  querySelectorAll: () => []
};
require(path.join(root, 'alpha_extractor', 'popup.js'));
const { choosePayload, isAlphaUrl } = globalThis.__SF_POPUP_TEST__;
check('host Alpha', isAlphaUrl('https://alpha-cr.com.ar/visita') && !isAlphaUrl('https://example.com'));
const empty = choosePayload([]);
check('respuesta sin frames', empty.ok === false && empty.etapa === 'inyeccion');
const nulled = choosePayload([{ frameId: 0, result: null }]);
check('frame nulo', nulled.ok === false && nulled.etapa === 'inyeccion');
const permission = choosePayload([{ frameId: 0, result: { ok: false, etapa: 'contexto', error: 'sin documento' } }]);
check('error de frame conservado', permission.etapa === 'contexto' && /sin documento/.test(permission.error));
const picked = choosePayload([
  { frameId: 0, result: { ok: true, formularios: [{ campos: [] }] } },
  { frameId: 1, result: { ok: true, formularios: [{ campos: [{ id: 'a' }, { id: 'b' }] }] } }
]);
check('elige el frame con más campos', picked.formularios[0].campos.length === 2);
const session = choosePayload([
  { frameId: 0, result: { ok: true, formularios: [{ campos: [{ id: 'a' }] }], diagnostico: { url: 'https://alpha-cr.com.ar/admin/protocols/28/visitTracking/1' } } },
  { frameId: 1, result: { ok: true, formularios: [], diagnostico: { url: 'https://identity.alpha-cr.com.ar/connect/checksession' } } }
]);
check('ignora el frame de sesión', session.formularios[0].campos.length === 1);

if (fs.existsSync(referencePath)) {
  const reference = JSON.parse(fs.readFileSync(referencePath, 'utf8'));
  const refFields = reference.formularios.reduce((n, form) => n + form.campos.length, 0);
  check('referencia 15 formularios y 169 campos', reference.formularios.length === 15 && refFields === 169, refFields + ' campos');
} else {
  check('referencia JSON disponible', false, 'archivo no encontrado');
}

const failedTests = results.filter(item => !item.ok);
results.forEach(item => console.log((item.ok ? 'PASS' : 'FAIL') + ' ' + item.name + (item.detail ? ' — ' + item.detail : '')));
console.log(results.filter(item => item.ok).length + '/' + results.length);
if (failedTests.length) process.exit(1);
