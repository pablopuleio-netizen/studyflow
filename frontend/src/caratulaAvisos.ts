/** Composición ESQUEMAS + Calendar para lista, carátula e impresión. No muta Agenda. */

import {
  avisoRepiteConsentimiento,
  consolidarProcedimientosConsentimiento,
  esNombreConsentimiento,
} from './consentimientos'

const RUIDO = new Set([
  'hacer', 'tambien', 'también', 'para', 'esta', 'este', 'visita', 'del', 'de', 'la', 'el',
  'los', 'las', 'con', 'una', 'uno', 'que', 'por', 'en', 'al', 'y', 'o', 'segun', 'según',
  'calendar', 'alerta', 'operativa', 'revisar', 'indicar', 'pendiente',
])

const CORTOS = new Set(['ecg', 'imc', 'fsh', 'ip', 'hcru', 'iwrs', 'ae', 'eas', 'pk', 'fci', 'ci'])

/** Condición, horario u otra instrucción añadida por Calendar (ruta sin esquema). */
const INSTRUCCION = /\b(antes(?:\s+de)?|despu[eé]s(?:\s+de)?|luego|horario|a\s*las\s*\d|\d{1,2}:\d{2}|\d{1,2}\s*hs|am|pm|verificar|coordinar|traslad|rem[ií]s|llamar|avisar|tambi[eé]n|adem[aá]s|solo\s+si|si\s+corresponde|si\s+no\s+lleva|no\s+citar|fuera\s+de|reconsent|discontinuar|pendiente\s+de\s+concili)\b/i

/** Cancelaciones y otras alertas de sistema: sin etiqueta «Aviso de Calendar». */
const ALERTA_SISTEMA = /\b(cancelad|no\s+citar|fuera\s+de\s+ventana|discontinuar|reconsent|fallar\s+la\s+visita|ausente)\b/i

export function normalizarCaratula(texto: string) {
  return (texto || '')
    .toLocaleLowerCase('es')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ')
}

/** Misma cadena sin espacios: detecta palabras pegadas sin borrar dígitos ni letras. */
export function firmaSinEspaciosCaratula(texto: string) {
  return normalizarCaratula(texto).replace(/\s+/g, '')
}

/**
 * Igualdad de ítem completo (ignora mayúsculas, tildes, espacios, viñetas y punto final).
 * Si la única diferencia son espacios entre palabras (p. ej. SEACLIMATA vs SE ACLIMATA), coinciden.
 * Números, unidades, negaciones e instrucciones adicionales siguen formando parte de la firma.
 */
export function itemCoincideCaratula(a: string, b: string) {
  const na = normalizarCaratula(a)
  const nb = normalizarCaratula(b)
  if (!na || !nb) return false
  if (na === nb) return true
  return firmaSinEspaciosCaratula(na) === firmaSinEspaciosCaratula(nb)
}

export function esAlertaSistema(aviso: string) {
  const texto = (aviso || '').trim()
  if (!texto) return false
  if (ALERTA_SISTEMA.test(texto)) return true
  return /\b(matriz protocolar|identificador|modalidad operativa|no informa una visita|referencia calendar|pendiente de validar|no est[aá] confirmado|todav[ií]a no validado)\b/i.test(texto)
}

export function piezasCaratula(texto: string): string[] {
  return normalizarCaratula(texto)
    .split(' ')
    .filter(pieza => pieza && !RUIDO.has(pieza) && (pieza.length >= 4 || CORTOS.has(pieza)))
}

function avisoAgregaInstruccion(aviso: string, procedimiento: string): boolean {
  const matches = aviso.match(new RegExp(INSTRUCCION.source, 'gi')) || []
  if (!matches.length) return false
  const procNorm = normalizarCaratula(procedimiento)
  return matches.some(m => !procNorm.includes(normalizarCaratula(m)))
}

/** Indicación nueva de Calendar (condición / traslado / no citar), no un procedimiento. */
export function avisoEsIndicacionNueva(aviso: string): boolean {
  const texto = (aviso || '').trim()
  if (!texto) return false
  if (/\bno\s+citar\b|\bsi\s+no\s+lleva\b|\bfuera\s+de\s+ventana\b|\breconsent|\bdiscontinuar\b/i.test(texto)) return true
  return avisoAgregaInstruccion(texto, '')
}

/** El aviso solo repite el procedimiento (exacto o el mismo contenido, sin instrucción extra). */
export function avisoRepiteProcedimiento(aviso: string, procedimiento: string): boolean {
  const a = normalizarCaratula(aviso).replace(/^(alerta( operativa)?|revisar|indicar?)\s+/, '')
  const p = normalizarCaratula(procedimiento)
  if (!a || !p) return false
  if (a === p) return true
  if (avisoAgregaInstruccion(aviso, procedimiento)) return false
  const pa = piezasCaratula(a)
  const pp = piezasCaratula(p)
  if (!pa.length || !pp.length) return false
  const setP = new Set(pp)
  if (pa.every(pieza => setP.has(pieza) || [...setP].some(otra => otra.includes(pieza) || pieza.includes(otra)))) {
    return true
  }
  if (p.includes(a) || a.includes(p)) return !avisoAgregaInstruccion(aviso, procedimiento)
  return false
}

export type CaratulaAvisosFiltrados = {
  avisos: string[]
  enfatizados: string[]
  avisosEtiquetaCalendar: string[]
}

/**
 * Con esquema: coincidencia de ítem completo → se omite el aviso y no se realza el procedimiento.
 * Indicación propia o línea mezclada → se conserva el texto; lleva etiqueta «Aviso de Calendar»
 * salvo alertas de sistema (cancelaciones, etc.).
 */
export function filtrarAvisosCaratula(
  procedimientos: string[],
  avisos: string[],
  opciones: { enfatizarCoincidencias?: boolean } = {},
): CaratulaAvisosFiltrados {
  const enfatizar = Boolean(opciones.enfatizarCoincidencias)
  const enfatizados = new Set<string>()
  const visibles: string[] = []
  const etiquetaCalendar: string[] = []
  for (const aviso of avisos) {
    const texto = (aviso || '').trim()
    if (!texto) continue
    const matchExacto = procedimientos.find(proc => itemCoincideCaratula(texto, proc))
    if (matchExacto) {
      if (enfatizar) enfatizados.add(matchExacto)
      continue
    }
    if (enfatizar) {
      const matchFuzzy = procedimientos.find(proc => avisoRepiteProcedimiento(texto, proc))
      if (matchFuzzy) {
        enfatizados.add(matchFuzzy)
        continue
      }
    }
    visibles.push(texto)
    // Etiqueta solo con esquema confirmado (sin realce de coincidencias).
    if (!enfatizar && !esAlertaSistema(texto)) etiquetaCalendar.push(texto)
  }
  return { avisos: visibles, enfatizados: [...enfatizados], avisosEtiquetaCalendar: etiquetaCalendar }
}

export type VistaOperativa = {
  procedimientos: string[]
  avisos: string[]
  avisosEtiquetaCalendar: string[]
  enfatizados: string[]
  motivo: string
  origen: 'esquemas' | 'calendar' | 'vacio'
}

function limpiarTextoAviso(aviso: string) {
  return (aviso || '').trim().replace(/^(alerta( operativa)?|revisar|indicar?)\s*:\s*/i, '').trim() || (aviso || '').trim()
}

/**
 * ESQUEMAS es la base. Calendar solo aporta información nueva.
 * Sin esquema: se muestran procedimientos previstos e indicaciones de Calendar por separado.
 */
export function componerVistaOperativa(args: {
  procedimientosEsquemas?: string[]
  procedimientosCalendar?: string[]
  avisosCalendar?: string[]
  motivoEsquemas?: string
}): VistaOperativa {
  const esquemas = [...new Set((args.procedimientosEsquemas || []).map(item => (item || '').trim()).filter(Boolean))]
  const calBase = [...new Set((args.procedimientosCalendar || []).map(item => (item || '').trim()).filter(Boolean))]
  const avisosIn = [...new Set((args.avisosCalendar || []).map(item => (item || '').trim()).filter(Boolean))]
  const motivo = (args.motivoEsquemas || '').trim()

  function sinEnfasisConsentimiento(nombres: string[]) {
    return nombres.filter(nombre => !esNombreConsentimiento(nombre))
  }

  function avisosSinFciDuplicado(avisos: string[], procedimientos: string[]) {
    return avisos.filter(aviso => !avisoRepiteConsentimiento(aviso, [], procedimientos))
  }

  if (esquemas.length) {
    const procedimientos = consolidarProcedimientosConsentimiento(esquemas)
    const filtrado = filtrarAvisosCaratula(procedimientos, avisosIn, { enfatizarCoincidencias: false })
    const avisos = avisosSinFciDuplicado(filtrado.avisos, procedimientos)
    const etiquetar = new Set(filtrado.avisosEtiquetaCalendar)
    return {
      procedimientos,
      avisos,
      avisosEtiquetaCalendar: avisos.filter(aviso => etiquetar.has(aviso)),
      enfatizados: [],
      motivo: '',
      origen: 'esquemas',
    }
  }

  const procedimientos = consolidarProcedimientosConsentimiento([...calBase])
  const enfatizados = new Set<string>()
  const avisos: string[] = []

  for (const aviso of avisosIn) {
    if (avisoRepiteConsentimiento(aviso, [], procedimientos)) continue
    // Primero coincidencia completa: evita que «horario»/instrucciones del propio
    // procedimiento lo manden a aviso en negrita (p. ej. EA´s … con horario).
    const matchExacto = procedimientos.find(proc => itemCoincideCaratula(aviso, proc))
    if (matchExacto) continue
    if (avisoEsIndicacionNueva(aviso)) {
      avisos.push(aviso)
      continue
    }
    const match = procedimientos.find(proc => avisoRepiteProcedimiento(aviso, proc))
    if (match) {
      if (!esNombreConsentimiento(match)) enfatizados.add(match)
      continue
    }
    const texto = limpiarTextoAviso(aviso)
    if (!texto) continue
    if (esNombreConsentimiento(texto)) {
      const consolidados = consolidarProcedimientosConsentimiento([...procedimientos, texto])
      procedimientos.splice(0, procedimientos.length, ...consolidados)
      continue
    }
    // Sin esquema: Calendar no convierte cualquier alerta en procedimiento previsto.
    avisos.push(aviso)
  }

  if (procedimientos.length) {
    const finales = consolidarProcedimientosConsentimiento(procedimientos)
    return {
      procedimientos: finales,
      avisos: avisosSinFciDuplicado(avisos, finales),
      avisosEtiquetaCalendar: [],
      enfatizados: sinEnfasisConsentimiento([...enfatizados]),
      motivo: '',
      origen: 'calendar',
    }
  }

  return {
    procedimientos: [],
    avisos: avisosIn.filter(aviso => !avisoRepiteConsentimiento(aviso)),
    avisosEtiquetaCalendar: [],
    enfatizados: [],
    motivo: motivo || (avisosIn.length ? '' : 'Sin esquema ni indicaciones de Calendar'),
    origen: 'vacio',
  }
}
