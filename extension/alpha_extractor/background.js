/**
 * Orquestación de sincronización histórica fuera del popup.
 * Sobrevive al cierre del popup; requiere pestaña Alpha abierta (puede estar en segundo plano).
 * No modifica el motor DOM de extracción.
 */
importScripts('colaborativa.js');

const SYNC_STATE_KEY = 'sf_sync_runner';
const ALARM_KEEPALIVE = 'sf-sync-keepalive';
const ALARM_RESUME = 'sf-sync-resume';

async function getConfig() {
  const data = await chrome.storage.local.get(['destino', 'usuario', 'alphaTabId']);
  return {
    destino: String(data.destino || 'http://localhost:8000').replace(/\/$/, ''),
    usuario: String(data.usuario || '1'),
    alphaTabId: data.alphaTabId || null,
  };
}

async function setStatus(texto) {
  await chrome.storage.local.set({
    [SYNC_STATE_KEY]: { status: texto, updated_at: Date.now(), running: corriendo },
  });
}

function headersDe(usuario) {
  return { 'Content-Type': 'application/json', 'X-Usuario-Id': String(usuario) };
}

async function postJson(url, headers, body) {
  const resp = await fetch(url, { method: 'POST', headers, body: JSON.stringify(body || {}) });
  const text = await resp.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (_) { data = { raw: text }; }
  return { ok: resp.ok, status: resp.status, data };
}

async function getJson(url, headers) {
  const resp = await fetch(url, { method: 'GET', headers });
  const text = await resp.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (_) { data = { raw: text }; }
  return { ok: resp.ok, status: resp.status, data };
}

function claveVisita(protoAlpha, participante, visitaId) {
  return [String(protoAlpha || ''), String(participante || ''), String(visitaId || '')].join('|');
}

function setHechas(trabajo) {
  const hechas = new Set();
  const detalle = (trabajo && trabajo.detalle) || {};
  for (const item of detalle.visitas_hechas || []) hechas.add(String(item));
  if (trabajo && trabajo.cursor_participante && trabajo.cursor_visita) {
    const proto = detalle.protocolo_alpha_actual || '';
    hechas.add(claveVisita(proto, trabajo.cursor_participante, trabajo.cursor_visita));
    hechas.add(claveVisita('', trabajo.cursor_participante, trabajo.cursor_visita));
  }
  return hechas;
}

function yaHecha(hechas, protoAlpha, participante, visitaId) {
  const exact = claveVisita(protoAlpha, participante, visitaId);
  if (hechas.has(exact)) return true;
  const sufijo = '|' + String(participante || '') + '|' + String(visitaId || '');
  for (const h of hechas) {
    if (String(h).endsWith(sufijo) && String(h).startsWith(String(protoAlpha || ''))) return true;
  }
  // Compatibilidad checkpoints antiguos sin alpha id.
  if (hechas.has(claveVisita('', participante, visitaId))) return true;
  return false;
}

async function asegurarScripts(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId },
    world: 'MAIN',
    files: ['bridge.js', 'colaborativa.js', 'estructura.js'],
  });
}

async function listarProtocolos(tabId) {
  const leido = await chrome.scripting.executeScript({
    target: { tabId },
    world: 'MAIN',
    func: () => (typeof listarIdsProtocolos === 'function'
      ? listarIdsProtocolos()
      : { error: 'sin_listado_protocolos' }),
  });
  return leido && leido[0] && leido[0].result;
}

async function inventarioDe(tabId, protocoloAlpha, participante) {
  const leido = await chrome.scripting.executeScript({
    target: { tabId },
    world: 'MAIN',
    args: [String(protocoloAlpha), String(participante || '')],
    func: (protocoloId, codigo) => (typeof inventarioProtocolo === 'function'
      ? inventarioProtocolo(protocoloId, codigo || '', { con_forms: true })
      : { error: 'sin_inventario' }),
  });
  return leido && leido[0] && leido[0].result;
}

async function postProgreso(destino, headers, syncId, payload) {
  return postJson(destino + '/api/clinical/sincronizacion/' + syncId + '/progreso', headers, payload);
}

async function importarResultado(destino, headers, trabajo, resultado, protocoloAlpha, acumulado, hechas) {
  if (!resultado || resultado.error === 'sesion_perdida' || resultado.error === '401') {
    return { error: '401' };
  }
  if (resultado.error === '429') {
    return { error: '429', backoff_seg: resultado.backoff_seg || 30 };
  }
  if (resultado.error) return { error: resultado.error };

  const codigoProtocolo = String(resultado.protocolo || protocoloAlpha || '');
  const etiquetaAlpha = resultado.protocolo_etiqueta_alpha || null;
  const visitasInv = (resultado.visitas || []).length;

  const invBody = {
    protocolo: codigoProtocolo,
    protocolo_alpha_id: resultado.protocolo_alpha_id || protocoloAlpha,
    protocolo_etiqueta_alpha: etiquetaAlpha,
    participante: trabajo.participante || null,
    procedencia: 'extension_alpha',
    paginacion: resultado.paginacion,
    visitas: resultado.visitas || [],
  };
  const invResp = await postJson(destino + '/api/clinical/sincronizacion/inventario', headers, invBody);
  const inv = invResp.ok ? invResp.data : null;

  await postProgreso(destino, headers, trabajo.id, {
    protocolo_alpha_id: String(protocoloAlpha),
    protocolo_etiqueta_alpha: etiquetaAlpha,
    protocolos_totales: acumulado.protocolosTotales || undefined,
    visitas_inventariadas_actual: visitasInv,
    visitas_procesadas_actual: 0,
    inventario_consulta_id: inv && inv.id,
  });

  const porPersona = new Map();
  for (const visita of resultado.visitas || []) {
    const codigo = String(visita.numberInProtocol || '');
    if (!codigo) continue;
    if (trabajo.participante && codigo !== String(trabajo.participante)) continue;
    if (!porPersona.has(codigo)) porPersona.set(codigo, []);
    porPersona.get(codigo).push(visita);
  }

  let visitasProcProto = 0;
  const codigos = [...porPersona.keys()];
  for (let i = 0; i < codigos.length; i++) {
    const codigo = codigos[i];
    const visitas = porPersona.get(codigo);
    await postJson(destino + '/api/clinical/historico/cola', headers, {
      protocolo: codigoProtocolo,
      protocolo_alpha_id: String(protocoloAlpha),
      protocolo_etiqueta_alpha: etiquetaAlpha,
      participante: codigo,
      visitas,
    });
    for (const visita of visitas) {
      const visitaId = String(visita.visita_id || '');
      const clave = claveVisita(protocoloAlpha, codigo, visitaId);
      if (yaHecha(hechas, protocoloAlpha, codigo, visitaId)) {
        visitasProcProto += 1;
        continue;
      }
      if (!visita.captura || !(visita.captura.formularios || []).length) {
        hechas.add(clave);
        visitasProcProto += 1;
        await postProgreso(destino, headers, trabajo.id, {
          protocolo_alpha_id: String(protocoloAlpha),
          protocolo_etiqueta_alpha: etiquetaAlpha,
          participante_unico: codigo,
          visita_unica: clave,
          visitas_procesadas_actual: visitasProcProto,
          visitas_inventariadas_actual: visitasInv,
          cursor_participante: codigo,
          cursor_visita: visitaId,
          inventario_consulta_id: inv && inv.id,
        });
        continue;
      }
      const paquete = StudyFlowCaptura.armarPaquete({
        protocolo: codigoProtocolo,
        protocolo_alpha_id: String(protocoloAlpha),
        protocolo_etiqueta_alpha: etiquetaAlpha,
        participante: codigo,
        visita: visita.visita,
        visita_id: visitaId,
        fecha: visita.fecha,
        observado_en: visita.modificado || new Date().toISOString(),
        captura: visita.captura,
        fuente: 'alpha',
      });
      const envio = await postJson(destino + '/api/clinical/historico/captura', headers, paquete);
      if (!envio.ok) {
        acumulado.errores += 1;
        await postProgreso(destino, headers, trabajo.id, {
          errores: 1,
          protocolo_alpha_id: String(protocoloAlpha),
          protocolo_etiqueta_alpha: etiquetaAlpha,
          visitas_procesadas_actual: visitasProcProto,
          visitas_inventariadas_actual: visitasInv,
          cursor_participante: codigo,
          cursor_visita: visitaId,
        });
        continue;
      }
      const informe = envio.data || {};
      acumulado.nuevas += informe.creados || 0;
      acumulado.actualizadas += informe.actualizados || 0;
      acumulado.sinCambio += informe.sin_cambio || 0;
      hechas.add(clave);
      visitasProcProto += 1;
      await postProgreso(destino, headers, trabajo.id, {
        protocolo_alpha_id: String(protocoloAlpha),
        protocolo_etiqueta_alpha: etiquetaAlpha,
        participante_unico: codigo,
        visita_unica: clave,
        capturas_nuevas: informe.creados || 0,
        capturas_actualizadas: informe.actualizados || 0,
        capturas_sin_cambio: informe.sin_cambio || 0,
        visitas_procesadas_actual: visitasProcProto,
        visitas_inventariadas_actual: visitasInv,
        cursor_participante: codigo,
        cursor_visita: visitaId,
        inventario_consulta_id: inv && inv.id,
      });
    }
  }
  acumulado.ultimoInventario = inv;
  acumulado.visitasProc += visitasProcProto;
  return { ok: true, inv, visitasInv, visitasProcProto, etiquetaAlpha, codigoProtocolo };
}

let corriendo = false;

async function resolverTabAlpha(cfg, opts) {
  let tabId = (opts && opts.tabId) || cfg.alphaTabId;
  if (!tabId) {
    const tabs = await chrome.tabs.query({ url: ['https://alpha-cr.com.ar/*', 'https://*.alpha-cr.com.ar/*'] });
    tabId = tabs && tabs[0] && tabs[0].id;
  }
  return tabId || null;
}

async function obtenerTrabajo(destino, headers) {
  // tomar_trabajo recupera pendiente/en_curso stale/interrumpida/parcial sin crear sync nueva.
  await postJson(destino + '/api/clinical/sincronizacion/extension/heartbeat', headers, {});
  const tomado = await postJson(destino + '/api/clinical/sincronizacion/extension/tomar', headers, {});
  return tomado.ok && tomado.data ? tomado.data.trabajo : null;
}

async function correrSincronizacion(opts) {
  if (corriendo) {
    await setStatus('Ya hay una sincronización en curso en segundo plano.');
    return { ok: false, motivo: 'ya_en_curso' };
  }
  corriendo = true;
  const inicioMs = Date.now();
  let trabajoId = null;
  let destino = null;
  let headers = null;
  try {
    const cfg = await getConfig();
    destino = (opts && opts.destino) || cfg.destino;
    const usuario = (opts && opts.usuario) || cfg.usuario;
    headers = headersDe(usuario);
    const tabId = await resolverTabAlpha(cfg, opts);

    if (!tabId) {
      await setStatus('Abrí Alpha con sesión autorizada (puede quedar en segundo plano).');
      await postJson(destino + '/api/clinical/sincronizacion/extension/heartbeat', headers, {});
      return { ok: false, motivo: 'sin_pestana_alpha' };
    }
    await chrome.storage.local.set({ destino, usuario, alphaTabId: tabId });

    await setStatus('Conectando extensión…');
    const trabajo = await obtenerTrabajo(destino, headers);
    if (!trabajo) {
      await setStatus('Extensión conectada. No hay sincronizaciones pendientes.');
      return { ok: true, trabajo: null };
    }
    trabajoId = trabajo.id;

    // Soft-fix identidad de filas ya importadas (sin borrar/fusionar).
    try {
      await postJson(destino + '/api/clinical/sincronizacion/' + trabajo.id + '/reclasificar-identidad', headers, {});
    } catch (_) {}

    await setStatus('Sync #' + trabajo.id + ' en segundo plano (podés cerrar el popup)…');
    await asegurarScripts(tabId);
    try {
      await chrome.alarms.create(ALARM_KEEPALIVE, { periodInMinutes: 0.5 });
    } catch (_) {
      try { await chrome.alarms.create(ALARM_KEEPALIVE, { periodInMinutes: 1 }); } catch (__) {}
    }

    const hechas = setHechas(trabajo);
    const protocolosHechos = new Set(
      ((trabajo.detalle || {}).protocolos_completados || []).map(String)
    );
    const acumulado = {
      nuevas: 0,
      actualizadas: 0,
      sinCambio: 0,
      errores: 0,
      visitasProc: 0,
      ultimoInventario: null,
      protocolosTotales: 0,
    };
    const part = trabajo.participante || '';
    let protocolosAlpha = [];

    if (trabajo.alcance === 'centro') {
      const idsPayload = await listarProtocolos(tabId);
      if (!idsPayload || idsPayload.error === 'sesion_perdida') {
        await postProgreso(destino, headers, trabajo.id, { evento: '401' });
        await setStatus('Sesión Alpha no autorizada. Renová la sesión y reanudá.');
        return { ok: false, motivo: '401' };
      }
      if (idsPayload.error) {
        await postProgreso(destino, headers, trabajo.id, {
          evento: 'error', motivo: idsPayload.error,
        });
        await setStatus('Error listando protocolos: ' + idsPayload.error);
        return { ok: false, motivo: idsPayload.error };
      }
      protocolosAlpha = (idsPayload.ids || []).map(String);
      acumulado.protocolosTotales = protocolosAlpha.length;
      await postProgreso(destino, headers, trabajo.id, {
        protocolos_totales: protocolosAlpha.length,
        protocolos_pendientes: protocolosAlpha.filter((id) => !protocolosHechos.has(id)),
      });
    } else {
      let codigoTrabajo = String(trabajo.protocolo_alpha_id || trabajo.protocolo || '');
      if (!/^\d+$/.test(codigoTrabajo)) {
        const cat = await getJson(
          destino + '/api/clinical/sincronizacion/catalogo?q=' + encodeURIComponent(trabajo.protocolo || codigoTrabajo),
          headers
        );
        const lista = (cat.data && cat.data.protocolos) || [];
        const q = String(trabajo.protocolo || codigoTrabajo).toLowerCase();
        const hit = lista.find((p) => {
          const codigo = String(p.codigo || '').toLowerCase();
          const etiqueta = String(p.etiqueta || '').toLowerCase();
          return codigo === q || etiqueta === q || etiqueta.includes(q) || String(p.alpha_id) === codigoTrabajo;
        });
        if (hit && /^\d+$/.test(String(hit.alpha_id || ''))) codigoTrabajo = String(hit.alpha_id);
      }
      protocolosAlpha = [codigoTrabajo || '28'];
      acumulado.protocolosTotales = 1;
      await postProgreso(destino, headers, trabajo.id, { protocolos_totales: 1 });
    }

    for (let p = 0; p < protocolosAlpha.length; p++) {
      const protocoloAlpha = protocolosAlpha[p];
      if (protocolosHechos.has(protocoloAlpha)) {
        await setStatus('Sync #' + trabajo.id + ' · omite protocolo Alpha ' + protocoloAlpha + ' (ya completado)');
        continue;
      }
      const pendientes = protocolosAlpha.filter((id) => !protocolosHechos.has(id));
      await setStatus(
        'Sync #' + trabajo.id
        + ' · protocolos ' + protocolosHechos.size + '/' + protocolosAlpha.length
        + ' · Alpha ' + protocoloAlpha
        + ' — popup se puede cerrar'
      );
      await postProgreso(destino, headers, trabajo.id, {
        protocolo_alpha_id: protocoloAlpha,
        protocolos_totales: protocolosAlpha.length,
        protocolos_pendientes: pendientes,
        visitas_procesadas_actual: 0,
      });

      const resultado = await inventarioDe(tabId, protocoloAlpha, part);
      const out = await importarResultado(
        destino, headers, trabajo, resultado, protocoloAlpha, acumulado, hechas
      );
      if (out.error === '401') {
        await postProgreso(destino, headers, trabajo.id, { evento: '401' });
        await setStatus('Sesión Alpha no autorizada. Renová la sesión y reanudá.');
        return { ok: false, motivo: '401' };
      }
      if (out.error === '429') {
        await postProgreso(destino, headers, trabajo.id, {
          evento: '429', backoff_seg: out.backoff_seg || 30,
        });
        await setStatus('Alpha 429: backoff. Reanudá más tarde.');
        return { ok: false, motivo: '429' };
      }
      if (out.error) {
        acumulado.errores += 1;
        await postProgreso(destino, headers, trabajo.id, {
          errores: 1,
          protocolo_alpha_id: protocoloAlpha,
          protocolos_totales: protocolosAlpha.length,
        });
        continue;
      }
      protocolosHechos.add(protocoloAlpha);
      await postProgreso(destino, headers, trabajo.id, {
        protocolo_completado: protocoloAlpha,
        protocolo_alpha_id: protocoloAlpha,
        protocolo_etiqueta_alpha: out.etiquetaAlpha,
        protocolos_totales: protocolosAlpha.length,
        protocolos_pendientes: protocolosAlpha.filter((id) => !protocolosHechos.has(id)),
        visitas_inventariadas_actual: out.visitasInv,
        visitas_procesadas_actual: out.visitasProcProto,
        inventario_consulta_id: acumulado.ultimoInventario && acumulado.ultimoInventario.id,
      });
    }

    const pendientesFinal = protocolosAlpha.filter((id) => !protocolosHechos.has(id));
    const segs = Math.round((Date.now() - inicioMs) / 1000);
    const eventoFinal = pendientesFinal.length || acumulado.errores
      ? (pendientesFinal.length ? 'parcial' : 'completada')
      : 'completada';
    await postProgreso(destino, headers, trabajo.id, {
      evento: eventoFinal,
      protocolos_totales: protocolosAlpha.length,
      protocolos_pendientes: pendientesFinal,
      errores: 0,
      motivo: pendientesFinal.length
        ? ('Pendientes: Alpha ' + pendientesFinal.join(', '))
        : undefined,
      inventario_consulta_id: acumulado.ultimoInventario && acumulado.ultimoInventario.id,
    });
    const msg = 'Sync #' + trabajo.id + ' ' + eventoFinal + ' en ' + segs + 's'
      + ' · protocolos ' + protocolosHechos.size + '/' + protocolosAlpha.length
      + ' · visitas +' + acumulado.visitasProc
      + ' · nuevas ' + acumulado.nuevas
      + ' · act. ' + acumulado.actualizadas
      + ' · sin cambio ' + acumulado.sinCambio
      + ' · err ' + acumulado.errores;
    await setStatus(msg);
    return { ok: true, trabajo, mensaje: msg };
  } catch (error) {
    const texto = String(error && error.message || error);
    if (trabajoId && destino && headers) {
      try {
        await postProgreso(destino, headers, trabajoId, {
          evento: 'interrumpida',
          motivo: 'Extensión: ' + texto.slice(0, 160),
        });
      } catch (_) {}
    }
    await setStatus('Error en sync en segundo plano: ' + texto);
    return { ok: false, motivo: texto };
  } finally {
    corriendo = false;
    try { await chrome.alarms.clear(ALARM_KEEPALIVE); } catch (_) {}
    try { await chrome.alarms.clear(ALARM_RESUME); } catch (_) {}
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  // Solo arranca por acción explícita del popup («Procesar sincronizaciones pendientes»).
  if (!msg || msg.type !== 'sf-run-sync') return;
  correrSincronizacion(msg.payload || {}).then(sendResponse);
  return true;
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM_KEEPALIVE && corriendo) {
    // Keepalive solo mientras hay una sync iniciada a mano.
    getConfig().then(async (cfg) => {
      try {
        await postJson(
          cfg.destino + '/api/clinical/sincronizacion/extension/heartbeat',
          headersDe(cfg.usuario),
          {},
        );
      } catch (_) {}
      await setStatus('Sync en curso (keepalive)…');
    }).catch(() => {});
  }
  // Sin rearranque automático (ALARM_RESUME / startup): no hay solicitudes a Alpha solas.
});

chrome.runtime.onInstalled.addListener(() => {
  try { chrome.alarms.clear(ALARM_RESUME); } catch (_) {}
  try { chrome.alarms.clear(ALARM_KEEPALIVE); } catch (_) {}
});
