/** Agrupa FCI/CI: un consentimiento, dos acciones (inicio/firma). Conserva orígenes. */

export type ConsentimientoHallazgo = {
  texto: string
  condicion: string
  tipo: 'consentimiento' | 'reconsentimiento'
  accion: 'firmar' | 'revisar' | 'ninguna'
  opcional: boolean
  etiqueta: string
}

export type PasoConsentimiento = { clave: string; etiqueta: string }

export type HorarioConsentimiento = { procedimiento: string; hora: string }

function normalizar(texto: string) {
  return (texto || '')
    .toLocaleLowerCase('es')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ')
}

export function limpiarEtiquetaConsentimiento(nombre: string) {
  return (nombre || '').replace(/:\s*$/, '').trim()
}

/** Fragmento que solo nombra la acción, no un consentimiento distinto. */
export function esFragmentoAccionConsentimiento(texto: string) {
  const n = normalizar(texto)
  if (!n) return false
  if (/^(inicio|firma|iniciar|iniciar consentimiento|registrar firma|registrar firma del consentimiento|fci inicio|fci firma)(\s+\d+)?$/.test(n)) return true
  if (/^(alerta fci ci|alerta fci|fci ci)\b/.test(n) && /\b(inicio|firma)\b/.test(n) && !/\bextensi|principal|opcional|reconsent/.test(n)) {
    return /^(alerta fci ci|alerta fci|fci ci)\s+(inicio|firma)$/.test(n)
  }
  return /·\s*(inicio|firma)$/i.test(texto) || /\b(inicio|firma)\s*$/i.test(n) && /fci|consentimiento|\bci\b/.test(n) && /·/.test(texto)
}

export function familiaConsentimiento(texto: string) {
  const limpio = limpiarEtiquetaConsentimiento(texto)
  const n = normalizar(limpio)
  if (!n) return ''
  if (/opcional/.test(n)) return `opcional:${n.replace(/\bopcional\b/g, '').trim() || n}`
  if (/reconsent|re consent/.test(n)) return 'reconsentimiento'
  if (/extensi/.test(n)) return 'fci-extension'
  if (/fci principal|consentimiento principal/.test(n)) return 'fci-principal'
  if (/^(fci|consentimiento|firmar fci|firmo fci|firmar ci|firmo ci|ci global)\b/.test(n) && !/extensi|opcional|reconsent/.test(n)) return 'fci-principal'
  if (esFragmentoAccionConsentimiento(limpio)) return 'fci-accion-suelta'
  if (/\bfci\b|\bci\b|consentimiento/.test(n)) return `fci:${n}`
  return ''
}

export function esNombreConsentimiento(texto: string) {
  return Boolean(familiaConsentimiento(texto))
}

export function tituloConsentimiento(texto: string) {
  const limpio = limpiarEtiquetaConsentimiento(texto)
  const familia = familiaConsentimiento(limpio)
  if (familia === 'fci-extension') return 'FCI de extensión'
  if (familia === 'fci-principal') return 'FCI'
  if (familia === 'reconsentimiento') return 'Reconsentimiento'
  if (familia.startsWith('opcional:')) return limpio || 'FCI opcional'
  if (esFragmentoAccionConsentimiento(limpio)) return 'FCI'
  return limpio
}

export function clavesHorarioConsentimiento(nombre: string) {
  const limpio = limpiarEtiquetaConsentimiento(nombre)
  const varios = limpio.match(/\+\s*(\d+)\s*horarios?/i)
  if (varios) {
    const cantidad = Math.max(1, Number(varios[1]) || 1)
    const base = limpio.replace(/\+\s*\d+\s*horarios?/i, '').replace(/\s+/g, ' ').trim() || limpio
    return Array.from({ length: cantidad }, (_, indice) => `${base} · horario ${indice + 1}`)
  }
  const n = limpio.toLocaleLowerCase('es')
  const mencionaFci = /fci|consentimiento|\bci\b|c\.?\s*i\.?/.test(n)
  const esPrincipal = /fci\s*principal/.test(n)
    || (/^\s*fci\b/.test(n) && !/extensi|reconsent|opcional/.test(n))
    || (/^\s*consentimiento\b/.test(n) && !/reconsent|opcional/.test(n))
    || (/^\s*firmar\s+fci\b/.test(n) && !/extensi|opcional/.test(n))
  if (esPrincipal) return ['FCI Inicio', 'FCI Firma']
  if (/extensi/.test(n) && !/opcional/.test(n)) return ['FCI de extensión · inicio', 'FCI de extensión · firma']
  // Principal, extensión y opcionales: siempre inicio + firma.
  if (mencionaFci) {
    const titulo = tituloConsentimiento(limpio)
    return [`${titulo} · inicio`, `${titulo} · firma`]
  }
  return [limpio]
}

/** Alias históricos / duplicados bajo los que pudo guardarse el horario. */
export function aliasClavesConsentimiento(clave: string): string[] {
  const limpio = limpiarEtiquetaConsentimiento(clave)
  const n = normalizar(limpio)
  const salida = new Set<string>([limpio])
  const esInicio = /inicio/.test(n) && !/firma/.test(n)
  const esFirma = /firma/.test(n) && !/inicio/.test(n)
  const familia = familiaConsentimiento(limpio.replace(/\s*·\s*(inicio|firma)\s*$/i, '').trim() || limpio)

  if (familia === 'fci-principal' || /^fci (inicio|firma)/i.test(limpio) || familia === 'fci-accion-suelta') {
    if (esInicio) ['FCI Inicio', 'Inicio', 'Inicio de consentimiento', 'FCI · inicio', 'FCI de extensión · inicio'].forEach(x => salida.add(x))
    if (esFirma) ['FCI Firma', 'Firma', 'Firma del consentimiento', 'FCI · firma', 'FCI de extensión · firma'].forEach(x => salida.add(x))
  }
  if (familia === 'fci-extension' || /extensi/.test(n)) {
    if (esInicio) {
      ;[
        'FCI de extensión · inicio',
        'FCI DE EXTENSION · inicio',
        'FCI DE EXTENSIÓN · inicio',
        'Inicio',
        'FCI Inicio',
        'Inicio de consentimiento',
      ].forEach(x => salida.add(x))
    }
    if (esFirma) {
      ;[
        'FCI de extensión · firma',
        'FCI DE EXTENSION · firma',
        'FCI DE EXTENSIÓN · firma',
        'Firma',
        'FCI Firma',
        'Firma del consentimiento',
      ].forEach(x => salida.add(x))
    }
  }
  // Opcionales: antes se guardaba una sola marca con el nombre completo.
  if (familia.startsWith('opcional:') || /opcional/.test(n)) {
    const base = limpio.replace(/\s*·\s*(inicio|firma)\s*$/i, '').trim()
    if (esInicio && base) salida.add(base)
  }
  if (/·\s*inicio$/i.test(limpio)) salida.add(limpio.replace(/\s*·\s*inicio$/i, ' · inicio'))
  if (/·\s*firma$/i.test(limpio)) salida.add(limpio.replace(/\s*·\s*firma$/i, ' · firma'))
  return [...salida]
}

export function etiquetasPasosConsentimiento(nombre: string): PasoConsentimiento[] {
  const titulo = tituloConsentimiento(nombre)
  const claves = clavesHorarioConsentimiento(nombre)
  const familia = familiaConsentimiento(nombre)
  const etiquetaCorta = familia === 'fci-extension' || familia === 'fci-principal' || familia.startsWith('opcional:') || titulo === 'FCI'
  return claves.map((clave, indice) => {
    if (/^FCI Inicio(?:\s+\d+)?$/i.test(clave)) return { clave, etiqueta: 'Iniciar consentimiento' }
    if (/^FCI Firma(?:\s+\d+)?$/i.test(clave)) return { clave, etiqueta: 'Registrar firma' }
    if (/·\s*inicio$/i.test(clave)) return { clave, etiqueta: etiquetaCorta ? 'Iniciar consentimiento' : `Iniciar consentimiento · ${titulo}` }
    if (/·\s*firma$/i.test(clave)) return { clave, etiqueta: etiquetaCorta ? 'Registrar firma' : `Registrar firma · ${titulo}` }
    if (/·\s*horario\s*1$/i.test(clave)) return { clave, etiqueta: `Iniciar consentimiento · ${titulo}` }
    if (/·\s*horario\s*\d+$/i.test(clave)) return { clave, etiqueta: `${titulo} · horario ${indice + 1}` }
    return { clave, etiqueta: indice === 0 ? 'Iniciar consentimiento' : 'Registrar firma' }
  })
}

function preferirTextoConsentimiento(a: string, b: string) {
  const score = (texto: string) => {
    let s = 0
    const n = normalizar(texto)
    if (/extensi|principal|opcional|reconsent|fci|consentimiento/.test(n)) s += 10
    if (esFragmentoAccionConsentimiento(texto)) s -= 20
    if (/·\s*(inicio|firma)$/i.test(texto)) s -= 5
    s += Math.min(texto.length, 40) / 40
    return s
  }
  return score(a) >= score(b) ? a : b
}

/**
 * Agrupa hallazgos duplicados (FCI de extensión + inicio + firma) en un consentimiento.
 * Conserva consentimientos realmente distintos.
 */
export function agruparConsentimientos(hallazgos: ConsentimientoHallazgo[]): ConsentimientoHallazgo[] {
  const grupos = new Map<string, ConsentimientoHallazgo>()
  const sueltos: ConsentimientoHallazgo[] = []

  for (const item of hallazgos) {
    if (!item || item.accion === 'ninguna') continue
    const familia = familiaConsentimiento(item.texto)
    if (familia === 'fci-accion-suelta') {
      sueltos.push(item)
      continue
    }
    const clave = familia || normalizar(item.texto)
    const previo = grupos.get(clave)
    if (!previo) {
      grupos.set(clave, {
        ...item,
        texto: tituloConsentimiento(item.texto) === 'FCI' || tituloConsentimiento(item.texto) === 'FCI de extensión'
          ? tituloConsentimiento(item.texto)
          : preferirTextoConsentimiento(item.texto, tituloConsentimiento(item.texto)),
      })
      // Canonicalize known families to stable titles
      const actual = grupos.get(clave)!
      if (clave === 'fci-extension') actual.texto = 'FCI de extensión'
      if (clave === 'fci-principal') actual.texto = /firmar fci|firmo fci/i.test(item.texto) ? 'Firmar FCI' : 'FCI'
      if (clave === 'reconsentimiento') actual.texto = preferirTextoConsentimiento(item.texto, 'Reconsentimiento')
      continue
    }
    previo.texto = clave === 'fci-extension'
      ? 'FCI de extensión'
      : preferirTextoConsentimiento(previo.texto, item.texto)
    if (previo.accion === 'revisar' && item.accion === 'firmar') previo.accion = 'firmar'
    if (!previo.condicion && item.condicion) previo.condicion = item.condicion
    if (item.opcional) previo.opcional = true
    if (item.tipo === 'reconsentimiento') previo.tipo = 'reconsentimiento'
  }

  // Acciones sueltas se absorben en principal o extensión si ya hay uno; si no, en FCI genérico.
  if (sueltos.length) {
    const destino = grupos.get('fci-extension') || grupos.get('fci-principal')
    if (destino) {
      if (destino.accion === 'revisar' && sueltos.some(s => s.accion === 'firmar')) destino.accion = 'firmar'
    } else {
      grupos.set('fci-principal', {
        texto: 'FCI',
        condicion: sueltos.find(s => s.condicion)?.condicion || '',
        tipo: 'consentimiento',
        accion: sueltos.some(s => s.accion === 'firmar') ? 'firmar' : 'revisar',
        opcional: sueltos.some(s => s.opcional),
        etiqueta: 'Revisar consentimiento',
      })
    }
  }

  return [...grupos.values()]
}

export function fusionarYAgruparConsentimientos(
  base: ConsentimientoHallazgo[],
  extras: ConsentimientoHallazgo[] = [],
) {
  const mapa = new Map<string, ConsentimientoHallazgo>()
  for (const item of [...base, ...extras]) {
    if (!item || item.accion === 'ninguna') continue
    const clave = normalizar(limpiarEtiquetaConsentimiento(item.texto))
    const previo = mapa.get(clave)
    if (!previo || (previo.accion === 'revisar' && item.accion === 'firmar')) mapa.set(clave, item)
  }
  const hallazgos = agruparConsentimientos([...mapa.values()])
  const firmar = hallazgos.filter(item => item.accion === 'firmar')
  const revisar = hallazgos.filter(item => item.accion === 'revisar')
  return {
    hallazgos,
    firmar,
    revisar,
    requiereFirma: firmar.length > 0,
    requiereRevision: revisar.length > 0 || firmar.length > 0,
  }
}

export function horaDeClave(horarios: HorarioConsentimiento[], citaId: string, clave: string, citaKey = 'cita_id') {
  void citaKey
  for (const alias of aliasClavesConsentimiento(clave)) {
    const fila = horarios.find(item => item.procedimiento === alias)
    // caller filters by cita
    if (fila?.hora) return { hora: fila.hora, alias }
  }
  return { hora: '', alias: clave }
}

/** Une filas sueltas de inicio/firma / FCI · acción en una sola fila de carátula/lista. */
export function consolidarProcedimientosConsentimiento(procedimientos: string[]): string[] {
  const salida: string[] = []
  let vioExtension = false
  let vioPrincipal = false
  for (const raw of procedimientos) {
    const nombre = (raw || '').trim()
    if (!nombre) continue
    const familia = familiaConsentimiento(nombre)
    if (familia === 'fci-extension' || (esFragmentoAccionConsentimiento(nombre) && /extensi/i.test(nombre))) {
      if (!vioExtension) {
        salida.push('FCI de extensión')
        vioExtension = true
      }
      continue
    }
    if (familia === 'fci-accion-suelta') {
      // se absorbe en principal/extensión al final
      continue
    }
    if (familia === 'fci-principal') {
      if (!vioPrincipal) {
        salida.push(/firmar fci|firmo fci/i.test(nombre) ? 'Firmar FCI' : 'FCI')
        vioPrincipal = true
      }
      continue
    }
    if (esFragmentoAccionConsentimiento(nombre) || /·\s*(inicio|firma)$/i.test(nombre)) continue
    if (!salida.some(item => normalizar(item) === normalizar(nombre))) salida.push(nombre)
  }
  if (!vioExtension && !vioPrincipal) {
    // si solo había fragmentos sueltos, no inventamos FCI vacío: ya se filtraron
  }
  return salida
}

/** ¿El aviso de Calendar solo repite un FCI ya mostrado como bloque/procedimiento? */
export function avisoRepiteConsentimiento(aviso: string, consentimientos: ConsentimientoHallazgo[] = [], procedimientos: string[] = []) {
  const a = normalizar(aviso).replace(/^(alerta( fci)?( ci)?|alerta operativa)\s*/, '')
  if (!a) return false
  if (!/\bfci\b|\bci\b|consentimiento|extensi|inicio|firma/.test(a)) return false
  for (const item of consentimientos) {
    const t = normalizar(item.texto)
    if (a === t || a.includes(t) || t.includes(a)) return true
    if (familiaConsentimiento(aviso) === familiaConsentimiento(item.texto) && familiaConsentimiento(item.texto) !== '') return true
  }
  for (const proc of procedimientos) {
    if (!familiaConsentimiento(proc)) continue
    if (familiaConsentimiento(aviso) === familiaConsentimiento(proc)) return true
  }
  if (esFragmentoAccionConsentimiento(aviso)) return true
  return false
}
