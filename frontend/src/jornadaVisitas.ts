import type { Visit } from './types'

export type MarcoJornada = {
  key: string
  jornadaId: string
  cierre: Visit
  inicio: Visit
  visitas: Visit[]
}

export type EntradaAgenda = { tipo: 'simple'; visit: Visit } | { tipo: 'jornada'; marco: MarcoJornada }

export function esBloqueCierre(visit: Visit) {
  return (visit.jornada_orden || 0) === 0 || /\bcierre\b/i.test(visit.visit || '')
}

export function esBloqueInicioExtension(visit: Visit) {
  return (visit.jornada_orden || 0) === 1 || (/\bextensi/i.test(visit.visit || '') && /\binicio\b/i.test(visit.visit || ''))
}

export function etiquetaBloqueJornada(visit: Visit) {
  if (esBloqueCierre(visit)) return 'Cierre W72'
  if (esBloqueInicioExtension(visit)) return 'Inicio V1 de extensión'
  return visit.visit || 'Visita'
}

export function idExtensionPendiente(visit: Visit) {
  return esBloqueInicioExtension(visit) && (!(visit.participant_id || '').trim() || visit.identifier_status === 'pendiente_extension')
}

export function agruparEntradasAgenda(visitas: Visit[]): EntradaAgenda[] {
  const usadas = new Set<string>()
  const salida: EntradaAgenda[] = []
  const porJornada = new Map<string, Visit[]>()
  for (const visit of visitas) {
    const jid = (visit.jornada_id || '').trim()
    if (!jid) continue
    porJornada.set(jid, [...(porJornada.get(jid) || []), visit])
  }
  for (const visit of visitas) {
    if (usadas.has(visit.id)) continue
    const jid = (visit.jornada_id || '').trim()
    const grupo = jid ? porJornada.get(jid) || [] : []
    if (jid && grupo.length >= 2) {
      const ordenadas = [...grupo].sort((a, b) => (a.jornada_orden || 0) - (b.jornada_orden || 0))
      const cierre = ordenadas.find(esBloqueCierre) || ordenadas[0]
      const inicio = ordenadas.find(esBloqueInicioExtension) || ordenadas[1]
      for (const item of ordenadas) usadas.add(item.id)
      salida.push({
        tipo: 'jornada',
        marco: { key: jid, jornadaId: jid, cierre, inicio, visitas: ordenadas },
      })
      continue
    }
    usadas.add(visit.id)
    salida.push({ tipo: 'simple', visit })
  }
  return salida
}

export function hermanosJornada(visitas: Visit[], seleccionada: Visit | null | undefined): Visit[] {
  if (!seleccionada) return []
  const jid = (seleccionada.jornada_id || '').trim()
  if (!jid) return [seleccionada]
  const grupo = visitas.filter(item => (item.jornada_id || '') === jid).sort((a, b) => (a.jornada_orden || 0) - (b.jornada_orden || 0))
  return grupo.length ? grupo : [seleccionada]
}
