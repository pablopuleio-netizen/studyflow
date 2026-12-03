const status = document.querySelector('#status');
const buttons = [document.querySelector('#single'), document.querySelector('#all')];

function isAlphaUrl(url) {
  try {
    const host = new URL(url).hostname;
    return host === 'alpha-cr.com.ar' || host.endsWith('.alpha-cr.com.ar');
  } catch {
    return false;
  }
}

function summarize(data) {
  const forms = Array.isArray(data.formularios) ? data.formularios : [];
  const total = forms.reduce((n, f) => n + (Array.isArray(f.campos) ? f.campos.length : 0), 0);
  const warnings = data.resumen?.calidad?.conAdvertencias ?? 0;
  return { forms: forms.length, total, warnings };
}

function isSessionFrame(data) {
  const url = data && data.diagnostico && data.diagnostico.url || '';
  return /identity\.alpha-cr\.com\.ar|\/connect\/checksession/i.test(url);
}

function choosePayload(injected) {
  if (!Array.isArray(injected) || injected.length === 0) {
    return {
      ok: false,
      etapa: 'inyeccion',
      error: 'Chrome no devolvió ningún frame. La página puede haber navegado durante la captura.'
    };
  }
  const frames = injected.map((entry, index) => ({
    index,
    frameId: entry && entry.frameId,
    hasResult: !!(entry && Object.prototype.hasOwnProperty.call(entry, 'result') && entry.result != null),
    etapa: entry && entry.result && entry.result.etapa,
    error: entry && entry.result && entry.result.error,
    url: entry && entry.result && entry.result.diagnostico && entry.result.diagnostico.url,
    controles: entry && entry.result && entry.result.diagnostico && entry.result.diagnostico.controlesVisibles
  }));
  const payloads = injected
    .map(entry => entry && entry.result)
    .filter(data => data && typeof data === 'object');
  if (!payloads.length) {
    return {
      ok: false,
      etapa: 'inyeccion',
      error: 'Todos los frames devolvieron una respuesta nula. El script no llegó a ejecutarse en el documento del formulario.',
      diagnostico: { frames }
    };
  }
  const usable = payloads.filter(data => data.ok !== false && Array.isArray(data.formularios) && !isSessionFrame(data));
  if (!usable.length) {
    const failed = payloads.find(data => data.ok === false && !isSessionFrame(data)) || payloads.find(isSessionFrame) || payloads[0];
    const sessionOnly = isSessionFrame(failed) && failed.ok !== false;
    return {
      ok: false,
      etapa: sessionOnly ? 'contexto' : (failed.etapa || 'captura'),
      error: sessionOnly
        ? 'La captura salió del frame de sesión de Alpha, no de la visita. Recargá la visita y volvé a capturar.'
        : (failed.error || 'La captura falló dentro de la página.'),
      diagnostico: Object.assign({}, failed.diagnostico || {}, { frames })
    };
  }
  usable.sort((a, b) => {
    const fields = data => (data.formularios || []).reduce((n, f) => n + ((f.campos && f.campos.length) || 0), 0);
    return fields(b) - fields(a);
  });
  const data = usable[0];
  data.diagnostico = data.diagnostico || {};
  data.diagnostico.framesInspeccionados = injected.length;
  data.diagnostico.framesConRespuesta = payloads.length;
  return data;
}

async function run(all) {
  buttons.forEach(b => { b.disabled = true; });
  status.textContent = 'Relevando estructura visible…';
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id) throw Error('No hay una pestaña activa.');
    if (!isAlphaUrl(tab.url || '')) throw Error('Abrí una visita en alpha-cr.com.ar.');

    let injected;
    try {
      await chrome.scripting.executeScript({
        target: { tabId: tab.id, allFrames: true },
        files: ['extractor.js']
      });
      injected = await chrome.scripting.executeScript({
        target: { tabId: tab.id, allFrames: true },
        func: scanAll => {
          const fn = globalThis.__SF_EXTRACT__;
          if (typeof fn !== 'function') {
            return {
              ok: false,
              etapa: 'inyeccion',
              error: 'El extractor no quedó registrado en este frame.'
            };
          }
          return fn(scanAll);
        },
        args: [all]
      });
    } catch (injectionError) {
      const message = injectionError && injectionError.message ? injectionError.message : String(injectionError);
      throw Error('Permiso o inyección: ' + message);
    }

    const data = choosePayload(injected);
    if (!data || data.ok === false) {
      const etapa = data && data.etapa ? data.etapa : 'inyeccion';
      const message = data && data.error ? data.error : 'Respuesta vacía de Chrome.';
      throw Error('[' + etapa + '] ' + message);
    }
    if (!Array.isArray(data.formularios)) {
      throw Error('[formato] La respuesta no contiene la lista de formularios.');
    }

    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const href = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = href;
    a.download = 'StudyFlow_Alpha_v08_' + new Date().toISOString().slice(0, 10) + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 10000);
    const stats = summarize(data);
    status.textContent = 'Listo: ' + stats.forms + ' formulario(s), ' + stats.total + ' campos.\nAdvertencias: ' + stats.warnings + '. JSON descargado.';
  } catch (e) {
    const message = e && typeof e.message === 'string' ? e.message : String(e || 'Error desconocido');
    status.textContent = 'No se pudo completar: ' + message;
  } finally {
    buttons.forEach(b => { b.disabled = false; });
  }
}

function protocoloDeListado(url) {
  const coincidencia = String(url || '').match(/\/admin\/protocols\/(\d+)\/section\/visittracking/i);
  return coincidencia ? coincidencia[1] : '';
}

async function publicarCola() {
  const destino = document.querySelector('#destino').value.replace(/\/$/, '');
  const usuario = document.querySelector('#usuario').value;
  const participante = document.querySelector('#participante').value.trim();
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !isAlphaUrl(tab.url)) {
    status.textContent = 'Abrí Alpha en la pestaña activa. La lectura de las otras visitas no la usa.';
    return;
  }
  const protocoloAlpha = protocoloDeListado(tab.url) || '28';
  if (!protocoloDeListado(tab.url) && !participante) {
    status.textContent = 'Para capturar a todos, abrí el listado de visitas del protocolo y dejá Participante vacío.';
    return;
  }
  status.textContent = participante ? 'Leyendo visitas…' : 'Leyendo todos los participantes del listado…';
  await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', files: ['bridge.js', 'colaborativa.js'] });
  const leido = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    world: 'MAIN',
    args: [protocoloAlpha, participante],
    func: (protocoloId, codigo) => (typeof lecturasDelParticipante === 'function' ? lecturasDelParticipante(protocoloId, codigo) : { error: 'sin_lector' })
  });
  const resultado = leido && leido[0] && leido[0].result;
  if (!resultado || resultado.error) {
    status.textContent = 'No se pudo leer: ' + ((resultado && resultado.error) || 'sin respuesta');
    return;
  }
  const protocolo = String(resultado.protocolo || '').trim();
  if (!protocolo) {
    status.textContent = 'No se reconoció el código de este protocolo.';
    return;
  }
  const headers = { 'Content-Type': 'application/json', 'X-Usuario-Id': usuario };
  const porPersona = new Map();
  for (const visita of resultado.visitas || []) {
    const codigo = String(visita.numberInProtocol || participante || '');
    if (!codigo) continue;
    if (!porPersona.has(codigo)) porPersona.set(codigo, []);
    porPersona.get(codigo).push(visita);
  }
  if (!porPersona.size) {
    status.textContent = '0 de 0 visitas capturadas';
    return;
  }
  const codigos = [...porPersona.keys()];
  let avance = { texto: '' };
  let personas = 0;
  for (const codigo of codigos) {
    personas += 1;
    status.textContent = 'Participante ' + personas + ' de ' + codigos.length;
    const visitas = porPersona.get(codigo);
    const cola = await fetch(destino + '/api/clinical/historico/cola', {
      method: 'POST', headers, body: JSON.stringify({ protocolo, participante: codigo, visitas })
    });
    if (cola.ok) avance = await cola.json();
    for (const visita of visitas) {
      if (!visita.captura || !(visita.captura.formularios || []).length) continue;
      const paquete = StudyFlowCaptura.armarPaquete({
        protocolo, participante: codigo, visita: visita.visita, visita_id: String(visita.visita_id),
        fecha: visita.fecha, observado_en: visita.modificado || new Date().toISOString(),
        captura: visita.captura
      });
      const envio = await fetch(destino + '/api/clinical/historico/captura', { method: 'POST', headers, body: JSON.stringify(paquete) });
      if (envio.ok) avance = await envio.json();
    }
  }
  const resumen = codigos.length === 1
    ? protocolo + ' · ' + (avance.texto || 'Cola actualizada')
    : protocolo + ' · ' + codigos.length + ' participantes encolados. En Clínica consultá con este mismo protocolo. El último: ' + (avance.texto || 'cola actualizada');
  status.textContent = resumen;
}

document.querySelector('#cola').onclick = () => publicarCola().catch(error => { status.textContent = String(error.message || error); });
document.querySelector('#single').onclick = () => run(false);
document.querySelector('#all').onclick = () => run(true);

const simular = document.querySelector('#simular');
const sincronizar = document.querySelector('#sincronizar');
document.querySelector('#confirmar').onchange = event => {
  simular.disabled = !event.target.checked;
  sincronizar.disabled = !event.target.checked;
};

async function puente(dryRun) {
  const destino = document.querySelector('#destino').value;
  if (!destino.startsWith('https://') && !destino.startsWith('http://localhost')) {
    status.textContent = 'StudyFlow tiene que ser HTTPS, salvo en localhost.';
    return;
  }
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!isAlphaUrl(tab.url)) {
    status.textContent = 'Abrí Alpha en la pestaña activa.';
    return;
  }
  simular.disabled = true;
  sincronizar.disabled = true;
  status.textContent = dryRun ? 'Simulando…' : 'Sincronizando…';
  const injected = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', files: ['bridge.js'] });
  const leido = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', func: () => sincronizar(28) });
  const resultado = leido && leido[0] && leido[0].result;
  if (!resultado || resultado.error) {
    status.textContent = 'No se leyó Alpha: ' + ((resultado && resultado.error) || 'sin respuesta');
    simular.disabled = false;
    sincronizar.disabled = false;
    return;
  }
  const cuerpo = { dry_run: dryRun, protocolo: 'J2A-MC-GZVA', paginas: resultado.paginas, visitas: resultado.visitas, omitidas: resultado.omitidas || [], error: resultado.error || null };
  const respuesta = await fetch(destino.replace(/\/$/, '') + '/api/clinical/laboratorio/puente', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': document.querySelector('#usuario').value },
    body: JSON.stringify(cuerpo),
  });
  const texto = await respuesta.text();
  status.textContent = respuesta.ok ? texto : 'StudyFlow respondió ' + respuesta.status + ': ' + texto;
  simular.disabled = false;
  sincronizar.disabled = false;
  void injected;
}

simular.onclick = () => puente(true);
sincronizar.onclick = () => puente(false);
globalThis.__SF_POPUP_TEST__ = { choosePayload, summarize, isAlphaUrl };
