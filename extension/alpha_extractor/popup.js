const status = document.querySelector('#status');
const buttons = [document.querySelector('#single'), document.querySelector('#all')];
const versionEl = document.querySelector('#ext-version');
if (versionEl && chrome.runtime && chrome.runtime.getManifest) {
  versionEl.textContent = 'v' + chrome.runtime.getManifest().version;
}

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
        protocolo,
        protocolo_alpha_id: resultado && (resultado.protocolo_alpha_id || undefined),
        protocolo_etiqueta_alpha: resultado && (resultado.protocolo_etiqueta_alpha || undefined),
        participante: codigo, visita: visita.visita, visita_id: String(visita.visita_id),
        fecha: visita.fecha, observado_en: visita.modificado || new Date().toISOString(),
        captura: visita.captura, fuente: 'alpha',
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

async function postEstructura(destino, usuario, paquete) {
  const respuesta = await fetch(destino + '/api/alpha-raw/estructura', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-Usuario-Id': usuario,
      'X-Origen': 'extension',
    },
    body: JSON.stringify(paquete),
  });
  const texto = await respuesta.text();
  let cuerpo = null;
  try {
    cuerpo = texto ? JSON.parse(texto) : null;
  } catch (_) {
    cuerpo = null;
  }
  return {
    ok: respuesta.ok,
    status: respuesta.status,
    texto,
    reutilizada: !!(cuerpo && cuerpo.reutilizada),
  };
}

function descargarJson(nombre, objeto) {
  const blob = new Blob([JSON.stringify(objeto, null, 2)], { type: 'application/json' });
  const href = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = href;
  a.download = nombre;
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 10000);
}

async function inyectarEstructura(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId },
    world: 'MAIN',
    files: ['estructura.js'],
  });
}

async function exportarEstructura() {
  const destino = document.querySelector('#destino').value.replace(/\/$/, '');
  const usuario = document.querySelector('#usuario').value;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !isAlphaUrl(tab.url || '')) {
    status.textContent = 'Abrí la ficha administrativa del protocolo en Alpha.';
    return;
  }
  const protocoloId = (tab.url || '').match(/\/admin\/protocols\/(\d+)/i)?.[1];
  if (!protocoloId) {
    status.textContent = 'Abrí /admin/protocols/{id} (ficha o hojas). No uses visitTracking de un paciente.';
    return;
  }
  status.textContent = 'Leyendo estructura del protocolo ' + protocoloId + '…';
  await inyectarEstructura(tab.id);
  const leido = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    world: 'MAIN',
    args: [protocoloId],
    func: id => (typeof exportarEstructuraProtocolo === 'function'
      ? exportarEstructuraProtocolo(id)
      : { error: 'sin_lector_estructura' }),
  });
  const resultado = leido && leido[0] && leido[0].result;
  if (!resultado || resultado.error) {
    status.textContent = 'No se pudo leer la estructura: ' + ((resultado && resultado.error) || 'sin respuesta');
    return;
  }
  const paquete = { documentos: resultado.documentos || [] };
  descargarJson(
    'StudyFlow_Alpha_estructura_' + protocoloId + '_' + new Date().toISOString().slice(0, 10) + '.json',
    paquete
  );

  let remoto = '';
  if (destino) {
    try {
      const envio = await postEstructura(destino, usuario, paquete);
      remoto = envio.ok
        ? (envio.reutilizada
          ? ' Sin cambios: se reutilizó la última corrida en studyflow_alpha.'
          : (' Guardado en studyflow_alpha: ' + envio.texto))
        : (' StudyFlow respondió ' + envio.status + ': ' + envio.texto);
    } catch (error) {
      remoto = ' No se pudo enviar a StudyFlow: ' + (error && error.message ? error.message : String(error));
    }
  }
  const meta = resultado.meta || {};
  status.textContent = 'Estructura descargada. Hojas activas: ' + (meta.hojas_activas || 0)
    + ', formularios: ' + (meta.formularios || 0)
    + ', catálogos: ' + (meta.catalogos || 0) + '.'
    + remoto;
}

async function exportarTodosProtocolos() {
  const destino = document.querySelector('#destino').value.replace(/\/$/, '');
  const usuario = document.querySelector('#usuario').value;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !isAlphaUrl(tab.url || '')) {
    status.textContent = 'Abrí Alpha en la pestaña activa (ideal: /admin/protocols).';
    return;
  }
  status.textContent = 'Listando protocolos y exportando estructuras… puede tardar. No cierres el popup.';
  await inyectarEstructura(tab.id);
  const leido = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    world: 'MAIN',
    func: () => (typeof exportarEstructuraTodosProtocolos === 'function'
      ? exportarEstructuraTodosProtocolos()
      : { error: 'sin_lector_estructura' }),
  });
  const resultado = leido && leido[0] && leido[0].result;
  if (!resultado || resultado.error) {
    status.textContent = 'No se pudo exportar el listado: ' + ((resultado && resultado.error) || 'sin respuesta');
    return;
  }
  const fecha = new Date().toISOString().slice(0, 10);
  const resumen = {
    total: resultado.total,
    ok: resultado.ok,
    fallidos: resultado.fallidos,
    protocolos: (resultado.protocolos || []).map(p => ({
      protocolo_id: p.protocolo_id,
      error: p.error,
      meta: p.meta,
    })),
  };
  descargarJson('StudyFlow_Alpha_estructura_todos_' + fecha + '.json', {
    generados: fecha,
    resumen,
    paquetes: (resultado.protocolos || [])
      .filter(p => !p.error)
      .map(p => ({ protocolo_id: p.protocolo_id, documentos: p.documentos })),
  });

  let guardados = 0;
  let reutilizados = 0;
  let erroresRemotos = 0;
  if (destino) {
    for (const item of resultado.protocolos || []) {
      if (item.error || !item.documentos) {
        erroresRemotos += 1;
        continue;
      }
      status.textContent = 'Guardando en studyflow_alpha: protocolo ' + item.protocolo_id
        + ' (' + (guardados + reutilizados + 1) + '/' + resultado.ok + ')…';
      try {
        const envio = await postEstructura(destino, usuario, { documentos: item.documentos });
        if (envio.ok) {
          if (envio.reutilizada) reutilizados += 1;
          else guardados += 1;
        } else erroresRemotos += 1;
      } catch (error) {
        erroresRemotos += 1;
      }
    }
  }

  const fallidosAlpha = (resultado.protocolos || []).filter(p => p.error);
  status.textContent = 'Todos: ' + resultado.ok + '/' + resultado.total + ' leídos en Alpha.'
    + (destino
      ? (' Nuevos: ' + guardados + '. Sin cambios: ' + reutilizados + '.')
      : '')
    + (erroresRemotos ? (' Errores al guardar: ' + erroresRemotos + '.') : '')
    + (fallidosAlpha.length
      ? (' Fallaron en Alpha: ' + fallidosAlpha.map(p => p.protocolo_id + '=' + p.error).join(', '))
      : '');
}

async function publicarInventario() {
  const destino = document.querySelector('#destino').value.replace(/\/$/, '');
  const usuario = document.querySelector('#usuario').value;
  const participante = document.querySelector('#participante').value.trim();
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !isAlphaUrl(tab.url)) {
    status.textContent = 'Abrí Alpha (listado de visitas del protocolo) en la pestaña activa.';
    return;
  }
  const protocoloAlpha = protocoloDeListado(tab.url) || '28';
  status.textContent = 'Leyendo inventario autorizado…';
  await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: 'MAIN', files: ['bridge.js', 'colaborativa.js'] });
  const leido = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    world: 'MAIN',
    args: [protocoloAlpha, participante],
    func: (protocoloId, codigo) => (typeof inventarioProtocolo === 'function'
      ? inventarioProtocolo(protocoloId, codigo || '', { con_forms: true })
      : { error: 'sin_inventario' })
  });
  const resultado = leido && leido[0] && leido[0].result;
  if (!resultado || resultado.error) {
    status.textContent = 'Inventario: ' + ((resultado && resultado.error) || 'sin respuesta');
    return;
  }
  const headers = { 'Content-Type': 'application/json', 'X-Usuario-Id': usuario };
  const body = {
    protocolo: resultado.protocolo,
    protocolo_alpha_id: resultado.protocolo_alpha_id || protocoloAlpha,
    participante: participante || null,
    procedencia: 'extension_alpha',
    url_listado: tab.url,
    paginacion: resultado.paginacion,
    visitas: resultado.visitas || [],
  };
  const resp = await fetch(destino + '/api/clinical/sincronizacion/inventario', {
    method: 'POST', headers, body: JSON.stringify(body),
  });
  if (!resp.ok) {
    status.textContent = 'No se pudo guardar inventario: HTTP ' + resp.status;
    return;
  }
  const data = await resp.json();
  const pag = (data.paginacion || {});
  status.textContent = 'Inventario ' + data.protocolo
    + ' · visitas ' + ((data.resumen && data.resumen.visitas) || 0)
    + ' · participantes ' + ((data.resumen && data.resumen.participantes) || 0)
    + ' · denominador ' + (pag.denominador_confiable ? 'confiable' : 'NO confiable (' + (pag.corte || '?') + ')')
    + '. Cobertura ≠ cumplimiento.';
}

async function _importarResultadoSync(destino, headers, trabajo, resultado, protocoloAlpha, acumulado) {
  if (!resultado || resultado.error === 'sesion_perdida' || resultado.error === '401') {
    return { error: '401' };
  }
  if (resultado.error === '429') {
    return { error: '429', backoff_seg: resultado.backoff_seg || 30 };
  }
  if (resultado.error) {
    return { error: resultado.error };
  }
  const invBody = {
    protocolo: resultado.protocolo || trabajo.protocolo,
    protocolo_alpha_id: resultado.protocolo_alpha_id || protocoloAlpha,
    participante: trabajo.participante || null,
    procedencia: 'extension_alpha',
    paginacion: resultado.paginacion,
    visitas: resultado.visitas || [],
  };
  const invResp = await fetch(destino + '/api/clinical/sincronizacion/inventario', {
    method: 'POST', headers, body: JSON.stringify(invBody),
  });
  const inv = invResp.ok ? await invResp.json() : null;
  const porPersona = new Map();
  for (const visita of resultado.visitas || []) {
    const codigo = String(visita.numberInProtocol || '');
    if (!codigo) continue;
    if (trabajo.participante && codigo !== String(trabajo.participante)) continue;
    if (!porPersona.has(codigo)) porPersona.set(codigo, []);
    porPersona.get(codigo).push(visita);
  }
  const protocolo = String(resultado.protocolo || trabajo.protocolo || '');
  const codigos = [...porPersona.keys()];
  for (let i = 0; i < codigos.length; i++) {
    const codigo = codigos[i];
    const visitas = porPersona.get(codigo);
    await fetch(destino + '/api/clinical/historico/cola', {
      method: 'POST', headers, body: JSON.stringify({ protocolo, participante: codigo, visitas }),
    });
    for (const visita of visitas) {
      acumulado.visitasProc += 1;
      if (!visita.captura || !(visita.captura.formularios || []).length) continue;
      const paquete = StudyFlowCaptura.armarPaquete({
        protocolo, participante: codigo, visita: visita.visita, visita_id: String(visita.visita_id),
        fecha: visita.fecha, observado_en: visita.modificado || new Date().toISOString(),
        captura: visita.captura, fuente: 'alpha',
      });
      const envio = await fetch(destino + '/api/clinical/historico/captura', { method: 'POST', headers, body: JSON.stringify(paquete) });
      if (!envio.ok) { acumulado.errores += 1; continue; }
      const informe = await envio.json();
      acumulado.nuevas += informe.creados || 0;
      acumulado.actualizadas += informe.actualizados || 0;
      acumulado.sinCambio += informe.sin_cambio || 0;
      await fetch(destino + '/api/clinical/sincronizacion/' + trabajo.id + '/progreso', {
        method: 'POST', headers, body: JSON.stringify({
          participantes_procesados: acumulado.participantes + i + 1,
          visitas_procesadas: acumulado.visitasProc,
          capturas_nuevas: informe.creados || 0,
          capturas_actualizadas: informe.actualizados || 0,
          capturas_sin_cambio: informe.sin_cambio || 0,
          total_estimado: acumulado.totalEstimado || (resultado.visitas || []).length,
          cursor_participante: codigo,
          cursor_visita: String(visita.visita_id || ''),
          inventario_consulta_id: inv && inv.id,
        }),
      });
    }
    acumulado.participantes += 1;
  }
  acumulado.ultimoInventario = inv;
  acumulado.totalVisitasAlpha += (resultado.visitas || []).length;
  return { ok: true, inv };
}

async function refrescarEstadoSyncBg() {
  const data = await chrome.storage.local.get(['sf_sync_runner']);
  const runner = data && data.sf_sync_runner;
  if (runner && runner.status) status.textContent = runner.status;
}

async function procesarSincronizaciones() {
  const destino = document.querySelector('#destino').value.replace(/\/$/, '');
  const usuario = document.querySelector('#usuario').value;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !isAlphaUrl(tab.url)) {
    status.textContent = 'Abrí Alpha con sesión autorizada (podés dejarla en segundo plano).';
    return;
  }
  await chrome.storage.local.set({ destino, usuario, alphaTabId: tab.id });
  status.textContent = 'Iniciando sync en segundo plano… Podés cerrar este popup.';
  const resp = await chrome.runtime.sendMessage({
    type: 'sf-run-sync',
    payload: { destino, usuario, tabId: tab.id },
  });
  if (resp && resp.mensaje) status.textContent = resp.mensaje;
  else if (resp && resp.motivo === 'ya_en_curso') status.textContent = 'Sync ya corriendo en segundo plano.';
  else if (resp && resp.motivo) status.textContent = 'Sync: ' + resp.motivo;
  else await refrescarEstadoSyncBg();
}

refrescarEstadoSyncBg().catch(() => {});
setInterval(() => { refrescarEstadoSyncBg().catch(() => {}); }, 2000);

document.querySelector('#estructura-todos').onclick = () => exportarTodosProtocolos().catch(error => {
  status.textContent = String(error.message || error);
});
document.querySelector('#estructura').onclick = () => exportarEstructura().catch(error => {
  status.textContent = String(error.message || error);
});
document.querySelector('#cola').onclick = () => publicarCola().catch(error => { status.textContent = String(error.message || error); });
document.querySelector('#inventario').onclick = () => publicarInventario().catch(error => { status.textContent = String(error.message || error); });
document.querySelector('#sync-jobs').onclick = () => procesarSincronizaciones().catch(error => { status.textContent = String(error.message || error); });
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
