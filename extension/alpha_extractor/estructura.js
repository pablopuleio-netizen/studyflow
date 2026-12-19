/* Lectura administrativa de un protocolo Alpha. Solo GET. Sin visitTracking ni pacientes. */

const CATALOGOS = [
  'RoutesOfAdministration',
  'Units',
  'Frequencies',
  'Intensity',
  'Actions',
  'RelationWithDrugs',
];

function tokenAlpha() {
  for (const store of [localStorage, sessionStorage]) {
    for (let i = 0; i < store.length; i++) {
      const key = store.key(i);
      if (!key) continue;
      try {
        const objeto = JSON.parse(store.getItem(key));
        const token = objeto && (objeto.access_token || objeto.accessToken);
        if (typeof token === 'string' && token.length > 20) return token;
      } catch (error) {}
    }
  }
  return null;
}

async function leerJson(url, headers) {
  const respuesta = await fetch(url, { headers });
  if (respuesta.status === 401 || respuesta.status === 403) {
    const err = new Error('sesion_perdida');
    err.status = respuesta.status;
    throw err;
  }
  if (!respuesta.ok) {
    const err = new Error('lectura_' + respuesta.status + ':' + url);
    err.status = respuesta.status;
    throw err;
  }
  let data = await respuesta.json();
  if (typeof data === 'string') {
    try { data = JSON.parse(data); } catch (error) { /* dejar string */ }
  }
  return data;
}

function protocoloDesdeUrl(url) {
  const m = String(url || '').match(/\/admin\/protocols\/(\d+)/i);
  return m ? m[1] : '';
}

function filasHojas(listado) {
  if (!listado) return [];
  if (Array.isArray(listado.visitsTemplates)) return listado.visitsTemplates;
  if (Array.isArray(listado.data)) return listado.data;
  if (Array.isArray(listado.items)) return listado.items;
  return [];
}

function versionesActivasPorHoja(filas) {
  const porHoja = new Map();
  for (const fila of filas) {
    if (!fila || fila.crossVersionId == null) continue;
    const clave = String(fila.crossVersionId);
    const lista = porHoja.get(clave) || [];
    lista.push(fila);
    porHoja.set(clave, lista);
  }
  const elegidas = [];
  for (const lista of porHoja.values()) {
    const vigentes = lista.filter(f => f.state === 1 || String(f.stateName || '').toLowerCase() === 'activa' || String(f.stateName || '').toLowerCase() === 'vigente');
    const candidatas = vigentes.length ? vigentes : lista;
    candidatas.sort((a, b) => Number(b.version || 0) - Number(a.version || 0));
    elegidas.push(candidatas[0]);
  }
  return elegidas;
}

async function listarForms(protocoloId, crossVersionId, headers) {
  const rutas = [
    `/api/v1/protocols/${protocoloId}/visitsTemplates/${crossVersionId}/forms`,
    `/api/v1/protocols/${protocoloId}/visitsTemplates/${crossVersionId}/forms/`,
  ];
  for (const ruta of rutas) {
    try {
      const data = await leerJson(ruta, headers);
      if (Array.isArray(data)) return data;
      if (Array.isArray(data.forms)) return data.forms;
      if (Array.isArray(data.data)) return data.data;
    } catch (error) {
      if (error.message === 'sesion_perdida') throw error;
    }
  }
  return [];
}

async function detalleForm(protocoloId, crossVersionId, formId, headers) {
  const rutas = [
    `/api/v1/protocols/${protocoloId}/visitsTemplates/${crossVersionId}/forms/${formId}`,
    `/api/v1/protocols/${protocoloId}/visitsTemplates/${crossVersionId}/forms/${formId}/`,
  ];
  for (const ruta of rutas) {
    try {
      return await leerJson(ruta, headers);
    } catch (error) {
      if (error.message === 'sesion_perdida') throw error;
    }
  }
  return null;
}

async function catalogosAlpha(headers) {
  const salida = {};
  for (const codigo of CATALOGOS) {
    const rutas = [
      `/api/v1/masterData/${codigo}`,
      `/api/v1/masterdata/${codigo}`,
      `/api/v1/catalogs/${codigo}`,
    ];
    for (const ruta of rutas) {
      try {
        const data = await leerJson(ruta, headers);
        const items = Array.isArray(data) ? data : (data.data || data.items || data[codigo] || null);
        if (Array.isArray(items)) {
          salida[codigo] = items;
          break;
        }
      } catch (error) {
        if (error.message === 'sesion_perdida') throw error;
      }
    }
  }
  return salida;
}

async function exportarEstructuraProtocolo(protocoloId) {
  const token = tokenAlpha();
  if (!token) return { error: 'sesion_perdida' };
  const headers = { Authorization: 'Bearer ' + token, Accept: 'application/json' };
  let protocolo;
  try {
    protocolo = await leerJson(`/api/v1/protocols/${protocoloId}`, headers);
  } catch (error) {
    return { error: error.message || 'protocolo' };
  }
  if (typeof protocolo !== 'object' || protocolo == null) return { error: 'protocolo_invalido' };

  let hojasRaw;
  try {
    hojasRaw = await leerJson(
      `/api/v1/protocols/${protocoloId}/visitsTemplates/allversions/?pageIndex=1&pageSize=500&sortField=Created&sortOrder=desc`,
      headers
    );
  } catch (error) {
    return { error: error.message || 'hojas' };
  }

  const activas = versionesActivasPorHoja(filasHojas(hojasRaw));
  const formulariosDocs = [];
  for (const hoja of activas) {
    const lista = await listarForms(protocoloId, hoja.crossVersionId, headers);
    const detalles = [];
    for (const item of lista) {
      const id = item && (item.id != null ? item.id : item.formId);
      if (id == null) continue;
      const detalle = await detalleForm(protocoloId, hoja.crossVersionId, id, headers);
      if (detalle && typeof detalle === 'object') detalles.push(detalle);
      else if (item.fields || item._Fields) detalles.push(item);
    }
    if (detalles.length) {
      formulariosDocs.push({ visitId: hoja.id, forms: detalles });
    }
  }

  let catalogos = {};
  try {
    catalogos = await catalogosAlpha(headers);
  } catch (error) {
    if (error.message === 'sesion_perdida') return { error: 'sesion_perdida' };
  }

  const documentos = [protocolo, hojasRaw, ...formulariosDocs];
  if (Object.keys(catalogos).length) documentos.push(catalogos);
  return {
    documentos,
    meta: {
      protocolo_id: Number(protocoloId),
      hojas_activas: activas.length,
      formularios: formulariosDocs.reduce((n, d) => n + (d.forms || []).length, 0),
      catalogos: Object.keys(catalogos).length,
    },
  };
}

async function listarIdsProtocolos() {
  const token = tokenAlpha();
  if (!token) return { error: 'sesion_perdida' };
  const headers = { Authorization: 'Bearer ' + token, Accept: 'application/json' };
  const ids = [];
  let pagina = 1;
  while (pagina < 100) {
    let data;
    try {
      data = await leerJson(
        `/api/v1/protocols/?pageIndex=${pagina}&pageSize=50&sortField=Created&sortOrder=desc`,
        headers
      );
    } catch (error) {
      return { error: error.message || 'listado' };
    }
    const filas = Array.isArray(data)
      ? data
      : (data.data || data.items || data.protocols || []);
    for (const fila of filas) {
      if (fila && fila.id != null) ids.push(Number(fila.id));
    }
    const pageSize = Number(data.pageSize || 50);
    if (filas.length < pageSize) break;
    pagina += 1;
  }
  return { ids: [...new Set(ids)], headers };
}

async function exportarEstructuraTodosProtocolos() {
  const listado = await listarIdsProtocolos();
  if (listado.error) return listado;
  if (!listado.ids.length) return { error: 'sin_protocolos', protocolos: [], total: 0 };

  let catalogos = {};
  try {
    catalogos = await catalogosAlpha(listado.headers);
  } catch (error) {
    if (error.message === 'sesion_perdida') return { error: 'sesion_perdida' };
  }

  const protocolos = [];
  for (const id of listado.ids) {
    const uno = await exportarEstructuraProtocolo(String(id));
    if (uno.error) {
      protocolos.push({ protocolo_id: id, error: uno.error, documentos: null, meta: null });
      continue;
    }
    const documentos = Array.isArray(uno.documentos) ? uno.documentos.slice() : [];
    const tieneCatalogos = documentos.some(doc => doc && typeof doc === 'object' && (
      doc.RoutesOfAdministration || doc.Units || doc.Frequencies
    ));
    if (!tieneCatalogos && Object.keys(catalogos).length) documentos.push(catalogos);
    protocolos.push({
      protocolo_id: id,
      error: null,
      documentos,
      meta: uno.meta || null,
    });
  }
  return {
    total: listado.ids.length,
    ok: protocolos.filter(p => !p.error).length,
    fallidos: protocolos.filter(p => p.error).length,
    protocolos,
  };
}

globalThis.exportarEstructuraProtocolo = exportarEstructuraProtocolo;
globalThis.exportarEstructuraTodosProtocolos = exportarEstructuraTodosProtocolos;
globalThis.listarIdsProtocolos = listarIdsProtocolos;
globalThis.protocoloDesdeUrlEstructura = protocoloDesdeUrl;
