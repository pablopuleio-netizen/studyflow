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

/** Condición, horario u otra instrucción añadida por Calendar. */
const INSTRUCCION = /\b(antes(?:\s+de)?|despu[eé]s(?:\s+de)?|luego|horario|a\s*las\s*\d|\d{1,2}:\d{2}|\d{1,2}\s*hs|am|pm|verificar|coordinar|traslad|rem[ií]s|llamar|avisar|tambi[eé]n|adem[aá]s|solo\s+si|si\s+corresponde|si\s+no\s+lleva|no\s+citar|fuera\s+de|reconsent|discontinuar|pendiente\s+de\s+concili)\b/i

export function normalizarCaratula(texto: string) {
  return (texto || '')
    .toLocaleLowerCase('es')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ')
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
}

/**
 * Si el aviso repite un procedimiento del checklist, se omite el aviso y se enfatiza el ítem.
 * Si agrega condición/horario/instrucción, se conserva el texto completo del aviso.
 */
export function filtrarAvisosCaratula(procedimientos: string[], avisos: string[]): CaratulaAvisosFiltrados {
  const enfatizados = new Set<string>()
  const visibles: string[] = []
  for (const aviso of avisos) {
    const texto = (aviso || '').trim()
    if (!texto) continue
    const match = procedimientos.find(proc => avisoRepiteProcedimiento(texto, proc))
    if (match) {
      enfatizados.add(match)
      continue
    }
    visibles.push(texto)
  }
  return { avisos: visibles, enfatizados: [...enfatizados] }
}

export type VistaOperativa = {
  procedimientos: string[]
  avisos: string[]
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
    const filtrado = filtrarAvisosCaratula(procedimientos, avisosIn)
    return {
      procedimientos,
      avisos: avisosSinFciDuplicado(filtrado.avisos, procedimientos),
      enfatizados: sinEnfasisConsentimiento(filtrado.enfatizados),
      motivo: '',
      origen: 'esquemas',
    }
  }

  const procedimientos = consolidarProcedimientosConsentimiento([...calBase])
  const enfatizados = new Set<string>()
  const avisos: string[] = []

  for (const aviso of avisosIn) {
    if (avisoRepiteConsentimiento(aviso, [], procedimientos)) continue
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
      enfatizados: sinEnfasisConsentimiento([...enfatizados]),
      motivo: '',
      origen: 'calendar',
    }
  }

  return {
    procedimientos: [],
    avisos: avisosIn.filter(aviso => !avisoRepiteConsentimiento(aviso)),
    enfatizados: [],
    motivo: motivo || (avisosIn.length ? '' : 'Sin esquema ni indicaciones de Calendar'),
    origen: 'vacio',
  }
}
