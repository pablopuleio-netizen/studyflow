async function sincronizar(protocolo) {
  const headers = _headersAlpha()
  const idNumerico = await _idProtocoloAlpha(protocolo, headers)
  if (idNumerico && idNumerico !== String(protocolo)) protocolo = idNumerico
  const visitas = []
  const omitidas = []
  let pagina = 1
  let paginas = 0
  while (pagina < 50) {
    const respuesta = await fetch(`/api/v1/visitTracking/${protocolo}/visitTracking?pageIndex=${pagina}&pageSize=5&sortField=numberinprotocol`, { headers })
    if (respuesta.status === 401 || respuesta.status === 403) return { error: 'sesion_vencida', paginas }
    if (!respuesta.ok) return { error: 'lectura_' + respuesta.status, paginas }
    let data = await respuesta.json()
    if (typeof data === 'string') data = JSON.parse(data)
    const filas = (data.patients && data.patients.data) || []
    paginas += 1
    for (const fila of filas) {
      for (const visita of fila.visits || []) {
        if (!fila.numberInProtocol || !visita.crossVersionId) {
          omitidas.push({ motivo: !fila.numberInProtocol ? 'sin_codigo' : 'sin_cross_version', visita_id: visita.id || null })
          continue
        }
        const formsRes = await fetch(`/api/v1/visitTracking/${protocolo}/visitTracking/${visita.crossVersionId}/patient/${encodeURIComponent(fila.numberInProtocol)}/forms`, { headers })
        if (formsRes.status === 401 || formsRes.status === 403) return { error: 'sesion_vencida', paginas, visitas }
        let forms = formsRes.ok ? await formsRes.json() : { forms: [] }
        if (typeof forms === 'string') forms = JSON.parse(forms)
        const lista = forms.forms || []
        const laboratorios = []
        const obligatoriosVacios = []
        const horarios = []
        const caminar = (campos, formulario, esLaboratorio) => {
          for (const campo of campos || []) {
            if (Array.isArray(campo.fields)) caminar(campo.fields, formulario, esLaboratorio)
            const clave = campo.id ? String(campo.id) : ''
            const valor = campo.value
            const vacio = valor == null || valor === '' || (Array.isArray(valor) && valor.length === 0)
            if (clave && campo.required === true && vacio) obligatoriosVacios.push({ formulario, clave })
            if (clave && campo._t === 'TimeField') {
              const coincidencia = typeof valor === 'string' ? (valor.match(/(\d{2}:\d{2}:\d{2})/) || []) : []
              const hora = coincidencia[1] || null
              const repetida = horarios.filter(item => item.formulario === formulario && item.clave === clave).length
              horarios.push({ formulario, clave: repetida ? clave + '#' + (repetida + 1) : clave, hora })
            }
            if (esLaboratorio && campo._t === 'FileUploadField' && valor && valor.path && valor.uploaded) {
              const validador = typeof valor.validatedBy === 'string' ? valor.validatedBy : (valor.validatedBy && valor.validatedBy.userId) || null
              laboratorios.push({ path: String(valor.path), uploaded: valor.uploaded, validated: valor.validated === true, validatedBy: validador })
            }
          }
        }
        for (const formulario of lista) caminar(formulario.fields || [], formulario.id ? String(formulario.id) : '', String(formulario.title || '').toLowerCase().includes('laborat'))
        const evoluciones = ((forms.visit && forms.visit.evolutions) || []).map(evo => ({
          id: evo.id,
          visitId: evo.visitId,
          created: evo.created,
          createdById: evo.createdById,
          modified: evo.modified,
          modifiedById: evo.modifiedById,
          crossVersionId: visita.crossVersionId,
        })).filter(evo => evo.id && evo.createdById && evo.created)
        visitas.push({
          numberInProtocol: String(fila.numberInProtocol),
          visita_id: visita.id,
          crossVersionId: visita.crossVersionId,
          formularios: lista.map(formulario => formulario.title).filter(Boolean),
          fecha: typeof visita.date === 'string' ? visita.date : null,
          laboratorios,
          obligatorios_vacios: obligatoriosVacios,
          horarios,
          evoluciones,
        })
      }
    }
    if (filas.length < 5) break
    pagina += 1
  }
  return { paginas, visitas, omitidas }
}

async function simularVerificacion(protocolo) {
  const token = (() => {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i)
      if (!key || !key.includes('user:')) continue
      try {
        const objeto = JSON.parse(localStorage.getItem(key))
        if (objeto && objeto.access_token) return objeto.access_token
      } catch (error) {}
    }
    return null
  })()
  if (!token) return { error: 'sesion_vencida' }
  const headers = { Authorization: 'Bearer ' + token, Accept: 'application/json' }
  const condiciones = [
    { origen: '8836fbe6-2ac3-4922-81cd-8d4bf30bf706', destinos: ['987879c3-7bef-40be-a3a8-d08ed6745379', '8827cbaf-0b7e-45f0-aafe-9e6614b6d529', 'b30ea2d7-0326-4794-90fe-2e4ee509bb27'] },
    { origen: '8827cbaf-0b7e-45f0-aafe-9e6614b6d529', destinos: ['b30ea2d7-0326-4794-90fe-2e4ee509bb27'] },
    { origen: '7629fb58-679c-488e-bf28-d70d7c92b136', destinos: ['7ca15170-d6a4-40b6-8c3a-e62094585fe0', 'ef2a346b-6e9f-43bf-a9e3-5523729e80ac', '6f89eb82-fe5f-4363-946b-8f908a67a590'] },
    { origen: 'ef2a346b-6e9f-43bf-a9e3-5523729e80ac', destinos: ['6f89eb82-fe5f-4363-946b-8f908a67a590'] },
    { origen: '08f6b45d-261b-4f26-be36-b1ad5164d8e2', destinos: ['a709cae8-278d-459e-99d3-679addc45ce3'] },
  ]
  const origenes = new Set(condiciones.map(item => item.origen))
  const destinos = new Set(condiciones.flatMap(item => item.destinos))
  const esNo = valor => valor === false || valor === 'no' || valor === 'No' || valor === 'NO'
  const visitas = []
  let pagina = 1
  while (pagina < 50) {
    const respuesta = await fetch(`/api/v1/visitTracking/${protocolo}/visitTracking?pageIndex=${pagina}&pageSize=5&sortField=numberinprotocol`, { headers })
    if (respuesta.status === 401 || respuesta.status === 403) return { error: 'sesion_vencida', paginas: pagina - 1 }
    if (!respuesta.ok) return { error: 'lectura_' + respuesta.status }
    let data = await respuesta.json()
    if (typeof data === 'string') data = JSON.parse(data)
    const filas = (data.patients && data.patients.data) || []
    for (const fila of filas) {
      for (const visita of fila.visits || []) {
        if (!fila.numberInProtocol || !visita.crossVersionId) continue
        const formsRes = await fetch(`/api/v1/visitTracking/${protocolo}/visitTracking/${visita.crossVersionId}/patient/${encodeURIComponent(fila.numberInProtocol)}/forms`, { headers })
        if (formsRes.status === 401 || formsRes.status === 403) return { error: 'sesion_vencida' }
        if (!formsRes.ok) continue
        let forms = await formsRes.json()
        if (typeof forms === 'string') forms = JSON.parse(forms)
        const valores = {}
        const vacios = new Set()
        const dias = {}
        const vistos = new Set()
        const caminar = campos => {
          for (const campo of campos || []) {
            if (Array.isArray(campo.fields)) caminar(campo.fields)
            const id = campo.id ? String(campo.id) : ''
            if (!id) continue
            if (origenes.has(id) && !(id in valores)) valores[id] = campo.value
            const vacio = campo.value == null || campo.value === '' || (Array.isArray(campo.value) && campo.value.length === 0)
            if (destinos.has(id) && campo.required === true && vacio) vacios.add(id)
            if (campo._t === 'TimeField' && typeof campo.value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(campo.value)) {
              let clave = id
              let n = 2
              while (vistos.has(clave)) { clave = id + '#' + n; n += 1 }
              vistos.add(clave)
              dias[clave] = campo.value.slice(0, 10)
            }
          }
        }
        for (const formulario of forms.forms || []) caminar(formulario.fields || [])
        const ocultos = new Set()
        let cambio = true
        while (cambio) {
          cambio = false
          for (const condicion of condiciones) {
            if (ocultos.has(condicion.origen) || (condicion.origen in valores && esNo(valores[condicion.origen]))) {
              for (const destino of condicion.destinos) if (!ocultos.has(destino)) { ocultos.add(destino); cambio = true }
            }
          }
        }
        const visibilidad = []
        for (const clave of vacios) {
          let estado = 'incompleto'
          if (ocultos.has(clave)) estado = 'oculto'
          else if (condiciones.some(item => item.destinos.includes(clave) && !ocultos.has(item.origen) && !(item.origen in valores))) estado = 'indeterminado'
          visibilidad.push({ clave, estado })
        }
        visitas.push({ visita_id: visita.id, fecha: typeof visita.date === 'string' ? visita.date.slice(0, 10) : null, visibilidad, dias })
      }
    }
    if (filas.length < 5) break
    pagina += 1
  }
  return { dry_run: true, protocolo, visitas }
}

function codigoEnPantalla() {
  const textos = [document.title || '']
  for (const nodo of document.querySelectorAll('h1, h2')) textos.push(nodo.textContent || '')
  const patron = /\b[A-Z0-9][A-Z0-9]{1,14}(?:[ ._-][A-Z0-9]{1,14}){0,6}\b/g
  for (const texto of textos) {
    const candidatos = String(texto).toUpperCase().match(patron) || []
    const codigo = candidatos.find(item => item.includes('-') || item.includes(' '))
    if (codigo) return codigo.trim()
  }
  return ''
}

function codigoEnObjeto(dato) {
  if (!dato || typeof dato !== 'object') return ''
  const preferidas = ['protocolCode', 'codigo', 'code', 'acronym', 'shortName', 'displayName', 'protocolName', 'title', 'titulo', 'name']
  const vistos = [dato]
  while (vistos.length) {
    const actual = vistos.shift()
    if (!actual || typeof actual !== 'object') continue
    for (const clave of preferidas) {
      const valor = actual[clave]
      const texto = typeof valor === 'string' ? valor.trim() : ''
      if (/[A-Za-z]/.test(texto) && /^[A-Za-z0-9][A-Za-z0-9 ._-]{2,60}$/.test(texto)) return texto
    }
    for (const valor of Object.values(actual)) {
      if (valor && typeof valor === 'object') vistos.push(valor)
      if (vistos.length > 40) break
    }
  }
  return ''
}

function _parecePatrocinador(texto) {
  const t = String(texto || '').trim()
  if (!t) return true
  // Nombres largos con espacios / Inc. / Ltd. no son códigos de estudio.
  if (/\b(inc\.?|ltd\.?|llc|corp\.?|gmbh|s\.?a\.?)\b/i.test(t)) return true
  if (t.split(/\s+/).length >= 2 && !/[0-9]/.test(t) && t.length > 18) return true
  return false
}

async function identidadProtocoloAlpha(protocoloId, headers) {
  const alphaId = String(protocoloId || '').trim()
  let etiqueta = ''
  const rutas = [`/api/v1/protocols/${alphaId}`, `/api/v1/protocol/${alphaId}`]
  for (const ruta of rutas) {
    const respuesta = await fetch(ruta, { headers })
    if (!respuesta.ok) continue
    let data = await respuesta.json()
    if (typeof data === 'string') { try { data = JSON.parse(data) } catch (error) { data = null } }
    etiqueta = codigoEnObjeto(data) || ''
    break
  }
  if (!etiqueta) etiqueta = codigoEnPantalla() || ''
  // Código estable = Alpha ID. La etiqueta (Amgen Inc., etc.) queda como metadata.
  // Excepción conocida vinculada en StudyFlow:
  const conocidos = { '28': 'J2A-MC-GZVA' }
  const codigo = conocidos[alphaId] || alphaId
  return {
    protocolo_alpha_id: alphaId,
    protocolo: codigo,
    protocolo_etiqueta_alpha: etiqueta || ('Alpha ' + alphaId),
    patrocinador: _parecePatrocinador(etiqueta) ? etiqueta : null,
  }
}

async function codigoDeProtocolo(protocolo, headers) {
  const id = await identidadProtocoloAlpha(protocolo, headers)
  return id.protocolo || String(protocolo || '')
}

function _tokenDeStore(store) {
  const claves = []
  for (let i = 0; i < store.length; i++) {
    const key = store.key(i)
    if (key) claves.push(key)
  }
  const ordenadas = claves.sort((a, b) => Number(/user:|oidc/i.test(b)) - Number(/user:|oidc/i.test(a)))
  for (const key of ordenadas) {
    let objeto = null
    try { objeto = JSON.parse(store.getItem(key)) } catch (error) { objeto = null }
    if (!objeto || typeof objeto !== 'object') continue
    const token = objeto.access_token || objeto.accessToken || (objeto.token && objeto.token.access_token)
    if (typeof token === 'string' && token.length > 20) return token
  }
  return null
}

function _tokenAlpha() {
  try {
    return _tokenDeStore(localStorage) || _tokenDeStore(sessionStorage)
  } catch (error) {
    return null
  }
}

function _headersAlpha() {
  const headers = { Accept: 'application/json' }
  const token = _tokenAlpha()
  if (token) headers.Authorization = 'Bearer ' + token
  return headers
}

async function _fetchAlpha(url, headers) {
  const respuesta = await fetch(url, { headers, credentials: 'include' })
  if ((respuesta.status === 401 || respuesta.status === 403) && headers.Authorization) {
    const sinBearer = { Accept: headers.Accept || 'application/json' }
    return fetch(url, { headers: sinBearer, credentials: 'include' })
  }
  return respuesta
}

async function _idProtocoloAlpha(protocolo, headers) {
  const crudo = String(protocolo || '').trim()
  if (/^\d+$/.test(crudo)) return crudo
  const buscado = crudo.toUpperCase().replace(/[^A-Z0-9]/g, '')
  const enUrl = String(location.pathname || '').match(/\/protocols\/(\d+)/)
  const pantalla = (codigoEnPantalla() || '').toUpperCase().replace(/[^A-Z0-9]/g, '')
  if (enUrl && buscado && (pantalla.includes(buscado) || buscado.includes(pantalla))) return enUrl[1]
  let pagina = 1
  while (pagina < 20) {
    const respuesta = await _fetchAlpha(`/api/v1/protocols/?pageIndex=${pagina}&pageSize=50&sortField=Created&sortOrder=desc`, headers)
    if (!respuesta.ok) break
    let data = await respuesta.json()
    if (typeof data === 'string') { try { data = JSON.parse(data) } catch (error) { break } }
    const filas = Array.isArray(data) ? data : (data.data || data.items || data.protocols || [])
    for (const fila of filas) {
      if (!fila || fila.id == null) continue
      const texto = [fila.protocolNumber, fila.code, fila.codigo, fila.title, fila.name]
        .filter(Boolean).join(' ').toUpperCase().replace(/[^A-Z0-9]/g, '')
      if (buscado && texto.includes(buscado)) return String(fila.id)
    }
    if (filas.length < 50) break
    pagina += 1
  }
  return enUrl ? enUrl[1] : crudo
}

function _capturaLocalDeForms(formsLista) {
  const armado = globalThis.StudyFlowCaptura
    ? StudyFlowCaptura.medicionesDeFormularios(formsLista || [])
    : { formularios: [] }
  const forms = armado.formularios || []
  if (!forms.length) return { captura_local: 'sin_forms', captura: armado }
  const hayValor = forms.some(f => (f.campos || []).some(c => c && c.valor != null && String(c.valor).trim() !== '')
    || (f.tomas || []).some(t => t && (t.sistolica || t.diastolica || t.fc || t.hora)))
  if (!hayValor) return { captura_local: 'vacia', captura: armado }
  const titulos = forms.map(f => String(f.nombre || '').toLowerCase()).join(' ')
  const parcial = !(titulos.includes('antropometr') && titulos.includes('signos'))
  return { captura_local: parcial ? 'parcial' : 'con_valores', captura: armado }
}

async function inventarioProtocolo(protocolo, participante, opciones) {
  const opts = opciones || {}
  const conForms = opts.con_forms !== false
  const headers = _headersAlpha()
  protocolo = await _idProtocoloAlpha(protocolo, headers)
  const identidad = await identidadProtocoloAlpha(protocolo, headers)
  const codigoProtocolo = identidad.protocolo || String(protocolo || '')
  const visitas = []
  let pagina = 1
  let paginas = 0
  let filasLeidas = 0
  let corte = 'cap'
  let totalAlpha = null
  const pageSize = 5
  while (pagina < 50) {
    const respuesta = await _fetchAlpha(`/api/v1/visitTracking/${protocolo}/visitTracking?pageIndex=${pagina}&pageSize=${pageSize}&sortField=numberinprotocol`, headers)
    if (respuesta.status === 401 || respuesta.status === 403) return { error: 'sesion_perdida', paginas, visitas }
    if (respuesta.status === 429) return { error: '429', paginas, visitas, backoff_seg: 30 }
    if (!respuesta.ok) return { error: 'lectura_' + respuesta.status, paginas, visitas }
    let data = await respuesta.json()
    if (typeof data === 'string') data = JSON.parse(data)
    const patients = data.patients || {}
    const filas = patients.data || []
    if (totalAlpha == null && (patients.totalCount != null || patients.total != null)) {
      totalAlpha = Number(patients.totalCount != null ? patients.totalCount : patients.total)
    }
    paginas += 1
    filasLeidas += filas.length
    for (const fila of filas) {
      if (!fila.numberInProtocol) continue
      if (participante && String(fila.numberInProtocol) !== String(participante)) continue
      for (const visita of fila.visits || []) {
        if (!visita.crossVersionId && !visita.id) continue
        let captura_local = 'desconocido'
        let captura = null
        const estado_alpha = visita.status || visita.state || visita.visitStatus || null
        if (conForms && visita.crossVersionId) {
          const formsRes = await _fetchAlpha(`/api/v1/visitTracking/${protocolo}/visitTracking/${visita.crossVersionId}/patient/${encodeURIComponent(fila.numberInProtocol)}/forms`, headers)
          if (formsRes.status === 401 || formsRes.status === 403) return { error: 'sesion_perdida', paginas, visitas }
          if (formsRes.status === 429) return { error: '429', paginas, visitas, backoff_seg: 30 }
          let forms = formsRes.ok ? await formsRes.json() : { forms: [] }
          if (typeof forms === 'string') forms = JSON.parse(forms)
          const local = _capturaLocalDeForms(forms.forms || [])
          captura_local = local.captura_local
          captura = local.captura
        }
        visitas.push({
          numberInProtocol: String(fila.numberInProtocol),
          visita_id: visita.id,
          visita: visita.alias || visita.title || String(visita.id || visita.crossVersionId),
          crossVersionId: visita.crossVersionId,
          fecha: typeof visita.date === 'string' ? visita.date.slice(0, 10) : null,
          modificado: visita.modified || visita.updated || null,
          estado_alpha,
          captura_local,
          captura,
        })
      }
    }
    if (filas.length < pageSize) {
      corte = 'short_page'
      break
    }
    pagina += 1
  }
  const denominador_confiable = corte === 'short_page' && (totalAlpha == null || filasLeidas === totalAlpha)
  return {
    visitas,
    protocolo: codigoProtocolo,
    protocolo_alpha_id: String(identidad.protocolo_alpha_id || protocolo),
    protocolo_etiqueta_alpha: identidad.protocolo_etiqueta_alpha || null,
    paginacion: {
      page_size: pageSize,
      paginas_leidas: paginas,
      filas_leidas: filasLeidas,
      total_alpha: totalAlpha,
      corte,
      denominador_confiable,
    },
  }
}

async function lecturasDelParticipante(protocolo, participante) {
  const inv = await inventarioProtocolo(protocolo, participante, { con_forms: true })
  if (inv.error) return inv
  return { visitas: inv.visitas, protocolo: inv.protocolo, paginacion: inv.paginacion }
}

async function monitorear(protocolo) {
  const base = await sincronizar(protocolo)
  if (base.error) return base
  return {
    paginas: base.paginas,
    omitidas: base.omitidas,
    visitas: base.visitas.map(visita => ({
      numberInProtocol: visita.numberInProtocol,
      visita_id: visita.visita_id,
      crossVersionId: visita.crossVersionId,
      fecha: visita.fecha,
      laboratorios: visita.laboratorios,
      obligatorios_vacios: visita.obligatorios_vacios,
      horarios: visita.horarios,
      evoluciones: visita.evoluciones,
    })),
  }
}
