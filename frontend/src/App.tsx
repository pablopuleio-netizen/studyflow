import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, ClipboardCheck, Filter, Printer, RefreshCw, Search, ShieldCheck, Users } from 'lucide-react'
import type { CoordinationItem, DayAgenda, Visit } from './types'
import { AuditoriaHub } from './AuditoriaHub'
import { Estadisticas } from './Estadisticas'
import { RevisionFicticia } from './RevisionFicticia'
import { Clinica } from './Clinica'
import { UsuariosAdmin } from './UsuariosAdmin'
import { MiCuenta } from './MiCuenta'
import { AtencionMedica } from './AtencionMedica'
import { Caratulas, HojaTrabajo, HojasLista, camposHora, pieHoja, plantillaHoja, type VisitaDia } from './Caratulas'
import { esModalidadTelefonica, resolverModalidadLista } from './modalidadOperativa'
import { medicalListText, sanitizeMedicalText } from './medicalView.js'
import { agruparEntradasAgenda, etiquetaBloqueJornada, hermanosJornada, idExtensionPendiente } from './jornadaVisitas'
import { componerVistaOperativa } from './caratulaAvisos'
import {
  agruparConsentimientos,
  aliasClavesConsentimiento,
  avisoRepiteConsentimiento,
  clavesHorarioConsentimiento as clavesHorarioConsentimientoBase,
  consolidarProcedimientosConsentimiento,
  etiquetasPasosConsentimiento as etiquetasPasosConsentimientoBase,
  esNombreConsentimiento,
  familiaConsentimiento,
  fusionarYAgruparConsentimientos,
  limpiarEtiquetaConsentimiento,
  tituloConsentimiento,
  type ConsentimientoHallazgo as ConsentimientoHallazgoModulo,
} from './consentimientos'
import { corregirVista, puedeVerVista, vistaInicial, type VistaApp } from './vistasPorRol'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

function comoLista<T>(valor: unknown): T[] {
  return Array.isArray(valor) ? valor as T[] : []
}

function normalizarVisitas(visitas: Visit[] | null | undefined): Visit[] {
  if (!Array.isArray(visitas)) return []
  return visitas.map(visita => ({
    ...visita,
    id: visita?.id || '',
    protocol: visita?.protocol || '',
    participant_id: visita?.participant_id || '',
    participant_name: visita?.participant_name || '',
    visit: visita?.visit || '',
    physician: visita?.physician || '',
    alerts: Array.isArray(visita?.alerts) ? visita.alerts : [],
    calendar_indications: Array.isArray(visita?.calendar_indications) ? visita.calendar_indications : [],
  }))
}

function isoDate(value: Date) {
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${value.getFullYear()}-${month}-${day}`
}

function shiftDate(iso: string, days: number) {
  const value = new Date(`${iso}T12:00:00`)
  value.setDate(value.getDate() + days)
  return isoDate(value)
}

function maskPhone(value: string) {
  const digits = value.replace(/\D/g, '')
  if (!digits) return 'No informado'
  if (digits.length <= 4) return '****'
  return `${'*'.repeat(digits.length - 4)}${digits.slice(-4)}`
}

function remisLabel(value: CoordinationItem['remis']) {
  if (value === 'si') return 'Sí'
  if (value === 'no') return 'No'
  return 'No informado'
}

function formatHeading(iso: string) {
  const [year, month, day] = iso.slice(0, 10).split('-').map(Number)
  const text = new Date(Date.UTC(year, month - 1, day, 15)).toLocaleDateString('es-AR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'America/Argentina/Buenos_Aires' })
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function esVisitaTelefonica(visita: Visit, coordination: CoordinationItem[] = []) {
  const coord = coordination.find(item => item.participant_id === visita.participant_id && item.visit === visita.visit)
  return esModalidadTelefonica(resolverModalidadLista({
    operational_modality: visita.operational_modality || coord?.operational_modality,
    modality: visita.modality,
    protocol_modality: visita.protocol_modality,
    protocol: visita.protocol,
    participant_name: visita.participant_name,
  }))
}

function nombreVisible(visit: Visit, coordination: CoordinationItem[]) {
  const coord = coordination.find(item => item.participant_id === visit.participant_id && item.visit === visit.visit)
  const crudo = visit.participant_name || coord?.participant_name || ''
  const limpio = crudo.replace(/(?:\+?\d[\d\s().-]{6,}\d)/g, ' ').replace(/\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b/g, ' ').replace(/\s+/g, ' ').trim()
  return limpio || 'No informado'
}

/** V y «visita» son sinónimos: V19, V19B, visita 19 → marca usable. */
function marcaNumeroVisita(texto: string) {
  const hallazgo = (texto || '').match(/\b(?:visita|v)\s*(\d+)[a-z]?\b/i)
  return hallazgo ? `V${Number(hallazgo[1])}` : ''
}

function tieneNumeroVisita(texto: string) {
  return Boolean(marcaNumeroVisita(texto))
}

function esVisitaUno(texto: string) {
  if (/\bextensi/i.test(texto || '')) return false
  return marcaNumeroVisita(texto) === 'V1'
}

function visitaVisible(texto: string) {
  const t = texto || ''
  // RETEST sin V#: en Agenda / Lista / Atención se muestra como visita no programada.
  if (!tieneNumeroVisita(t) && (/\bre[\s-]*test\b|\bretest\b/i.test(t) || /actividad operativa:\s*(?:laboratorio\s*[—-]?\s*)?retest/i.test(t))) {
    return 'Visita no programada'
  }
  if (/\blaboratorio\b/i.test(t) && !tieneNumeroVisita(t)) return 'Laboratorio'
  return t
}

function medicoLista(value: string) {
  const texto = value.trim()
  if (/^(no definido|sin m[eé]dico|sin asignar)$/i.test(texto)) return ''
  return texto
}

function textoOperativoVisita(visit: Visit, coord?: CoordinationItem) {
  return [
    visit.visit,
    visit.visit_motivo,
    visit.calendar_reference,
    visit.window_status,
    visit.operational_type,
    ...(visit.calendar_indications || []),
    ...(visit.alerts || []).map(alerta => alerta.message),
    coord?.logistics_notes || '',
  ].filter(Boolean).join('\n')
}

function alertasUtiles(visit: Visit, coord?: CoordinationItem) {
  const texto = textoOperativoVisita(visit, coord)
  const salida: string[] = []
  for (const alerta of visit.alerts || []) {
    const msg = typeof alerta === 'string' ? alerta : (alerta.message || '')
    if (!msg) continue
    if (/matriz protocolar|identificador|modalidad operativa|no informa una visita|referencia calendar/i.test(msg)) continue
    if (/no citar|fallar|discontinuar|reconsent|fuera de ventana/i.test(msg) || msg.length >= 12) {
      salida.push(msg)
    }
  }
  if (/fuera de ventana/i.test(texto) && !salida.some(item => /fuera de ventana/i.test(item))) salida.push('Fuera de ventana')
  if (/reconsent/i.test(texto) && !salida.some(item => /reconsent/i.test(item))) salida.push('Revisar reconsentimiento')
  if (/\bdiscontinuar\b/i.test(texto) && !salida.some(item => /discontinuar/i.test(item))) salida.push('Revisar indicación de discontinuación')
  for (const aviso of avisosRepeticionCalendario(visit, coord)) salida.push(aviso)
  // Los FCI/CI se muestran en el bloque de consentimiento; acá solo queda instrucción adicional.
  return [...new Set(salida)].filter(aviso => !avisoRepiteConsentimiento(aviso))
}

function protocoloPorDefinir(visit: Visit) {
  const numero = (visit.visit || '').match(/\bV(\d+)\b/i)
  if (!numero || numero[1] !== '1') return false
  const protocolo = (visit.protocol || '').trim()
  return !protocolo || /por definir|a definir|sin protocolo/i.test(protocolo)
}

const LISTA_FICTICIA: Record<string, { telefono: string; remis: string; nacimiento: string }> = {
  'f-1': { telefono: '11 0000-0001', remis: 'Sí · 08:10', nacimiento: '01/01/1980' },
  'f-2': { telefono: '11 0000-0002', remis: 'No', nacimiento: '02/02/1981' },
  'f-3': { telefono: '', remis: '', nacimiento: '' },
}

function telefonoLista(visit: Visit, _coordination: CoordinationItem[]) {
  if (LISTA_FICTICIA[visit.id]) return LISTA_FICTICIA[visit.id].telefono || 'No informado'
  if (visit.screening_estado === 'ambigua') return 'No informado'
  return visit.screening_estado === 'vinculada' && visit.screening_telefono ? visit.screening_telefono : 'No informado'
}

function remisLista(visit: Visit, coordination: CoordinationItem[]) {
  if (LISTA_FICTICIA[visit.id]) return LISTA_FICTICIA[visit.id].remis || 'No informado'
  const propios = coordination.filter(item => item.participant_id && item.participant_id === visit.participant_id)
  const esta = propios.find(item => item.visit === visit.visit)
  const definidos = [esta, ...propios.filter(item => item !== esta)].filter((item): item is CoordinationItem => Boolean(item && (item.remis === 'si' || item.remis === 'no')))
  const distintos = new Set(definidos.map(item => item.remis))
  if (distintos.size !== 1) return 'No informado'
  if (definidos[0].remis === 'no') return 'No'
  const texto = [visit.visit, ...(visit.calendar_indications || []), ...(visit.alerts || []).map(alerta => alerta.message), definidos[0].logistics_notes || ''].join(' ')
  const hora = texto.match(/\bremis\b(?:[^.\n]{0,24})(\d{1,2}:\d{2})/i)
  return hora ? `Sí · ${hora[1]}` : 'Sí'
}

function nacimientoLista(visit: Visit) {
  if (LISTA_FICTICIA[visit.id]) return LISTA_FICTICIA[visit.id].nacimiento || 'No informado'
  if (visit.screening_estado === 'ambigua') return 'No informado'
  return visit.screening_estado === 'vinculada' && visit.screening_nacimiento ? visit.screening_nacimiento : 'No informado'
}

function identidadCita(visit: Visit, asignaciones: { cita_id: string; codigo: string; visita?: string }[]) {
  const asig = asignaciones.find(item => item.cita_id === visit.id)
  const pendiente = !asig?.codigo && protocoloPorDefinir(visit)
  const protocolo = asig?.codigo || (pendiente ? 'Protocolo por definir' : visit.protocol || '')
  const cruda = pendiente ? 'V1 · Protocolo por definir' : (asig?.visita || visit.visit || visit.operational_type || '')
  const visita = visitaVisible(cruda.trim())
  let motivo = (visit.visit_motivo || '').trim()
  const textoRetest = [cruda, visit.operational_type, ...(visit.calendar_indications || [])].join(' ')
  if (visita === 'Visita no programada' && !motivo && visitaSinEsquemaEsperado(textoRetest)) motivo = 'Retest'
  return {
    protocolo,
    visita,
    motivo,
    referencia: (visit.calendar_reference || '').trim(),
  }
}

function etiquetaVisitaIdentidad(identidad: { visita: string; motivo?: string }) {
  const motivo = (identidad.motivo || '').trim()
  if (!motivo) return identidad.visita
  if (identidad.visita.toLocaleLowerCase('es').includes(motivo.toLocaleLowerCase('es'))) return identidad.visita
  return `${identidad.visita} · ${motivo}`
}

function visitasAgenda(visits: Visit[], coordination: CoordinationItem[], asignaciones: { cita_id: string; codigo: string; visita?: string }[] = []): VisitaDia[] {
  return visits.map(visit => {
    const coord = coordination.find(item => item.participant_id === visit.participant_id && item.visit === visit.visit)
    const identidad = identidadCita(visit, asignaciones)
    const id = (visit.participant_id || '').trim()
    const pendienteExt = idExtensionPendiente(visit)
    const revisar = Boolean(id) && visit.identifier_status !== 'confirmado' && visit.identifier_status !== 'alfanumerico' && visit.identifier_status !== 'pendiente_extension'
    return {
      citaId: visit.id,
      medico: medicoLista(visit.physician || ''),
      protocolo: identidad.protocolo,
      visita: identidad.visita,
      participante: id || (pendienteExt ? 'ID de extensión pendiente' : 'ID sin informar'),
      nombre: nombreVisible(visit, coordination),
      modalidad: resolverModalidadLista({
        operational_modality: visit.operational_modality || coord?.operational_modality,
        modality: visit.modality,
        protocol_modality: visit.protocol_modality,
        protocol: identidad.protocolo || visit.protocol,
        participant_name: visit.participant_name || nombreVisible(visit, coordination),
      }),
      discontinuado: /\bdiscontinuad[oa]\b/i.test([visit.visit, visit.operational_type, ...(visit.calendar_indications || [])].join(' ')),
      indicaciones: visit.calendar_indications || [],
      alertas: alertasUtiles(visit, coord),
      telefono: telefonoLista(visit, coordination),
      remis: remisLista(visit, coordination),
      nacimiento: nacimientoLista(visit),
      horarioCalendario: '',
      motivoCita: identidad.motivo || '',
      referenciaCalendario: identidad.referencia || '',
      aviso: pendienteExt ? 'ID de extensión pendiente' : (revisar ? 'ID en revisión' : ''),
      auditoria: revisar ? `Identificador: ${visit.identifier_status || 'sin estado'}.` : '',
      jornadaId: visit.jornada_id || '',
      jornadaOrden: visit.jornada_orden || 0,
      jornadaBloque: visit.jornada_id ? etiquetaBloqueJornada(visit) : '',
    }
  })
}

/** Une ESQUEMAS (base) con avisos/indicaciones nuevas de Calendar para lista e impresión. */
function enriquecerVisitaLista(visita: VisitaDia, cruda: Visit | undefined, guia: GuiaAplicada | undefined, coord?: CoordinationItem): VisitaDia {
  const avisosCalendar = cruda ? alertasUtiles(cruda, coord) : (visita.alertas || [])
  const procsCal = cruda ? procedimientosDesdeCalendario(cruda, coord) : []
  const desdeEsquemas = Boolean(guia && !guia.motivo && guia.cargado?.etiqueta !== 'calendar' && (guia.procedimientos || []).length > 0)
  const vista = componerVistaOperativa({
    procedimientosEsquemas: desdeEsquemas ? guia?.procedimientos || [] : [],
    procedimientosCalendar: desdeEsquemas ? [] : (guia?.procedimientos?.length ? guia.procedimientos : procsCal),
    avisosCalendar,
    motivoEsquemas: guia?.motivo || visita.motivo || '',
  })
  const cargado = guia?.cargado ?? visita.cargado
  return {
    ...visita,
    motivo: vista.motivo || undefined,
    procedimientos: vista.procedimientos,
    items: vista.procedimientos.map(nombre => ({ nombre, condicion: '' })),
    alertas: vista.avisos,
    enfatizados: vista.enfatizados,
    avisosEtiquetaCalendar: vista.avisosEtiquetaCalendar,
    origenOperativo: vista.origen,
    cargado,
    modalidad: resolverModalidadLista({
      modality: visita.modalidad,
      protocol: visita.protocolo,
      participant_name: visita.nombre || cruda?.participant_name || '',
      seccionGuia: cargado?.seccion,
      operational_modality: cruda?.operational_modality || coord?.operational_modality,
      protocol_modality: cruda?.protocol_modality,
    }),
    auditoria: [visita.auditoria, guia?.auditoria].filter(Boolean).join(' '),
  }
}

type GuiaCandidata = { config_id: string; documento: string; version: string; seccion: string; estado_guia: string; modificado?: string; resumen?: string[] }
type CoberturaPaciente = { nombre: string; id: string }
type CoberturaFila = { protocolo: string; visita: string; cantidad: number; estado: string; candidatos: GuiaCandidata[]; seleccion: { config_id: string } | null; pacientes?: CoberturaPaciente[] }
type CoberturaBusqueda = { motivo: string; encontrados: GuiaCandidata[]; cercanos?: GuiaCandidata[]; ultimo_recurso?: boolean; sin_esquema_esperado?: boolean }
type ConsentimientoHallazgo = ConsentimientoHallazgoModulo
type CampoEditorEsquema = {
  key: string
  label: string
  condicion?: string
  tipo: 'hora' | 'fci-inicio' | 'fci-firma'
}

function visitaSinEsquemaEsperado(texto: string) {
  const t = (texto || '').toLocaleLowerCase('es')
  if (/\bre[\s-]*test\b|\bretest\b/.test(t)) return true
  if (/repeti\w*.{0,20}laborat|laborat\w*.{0,20}repeti|repite?\s+lab(?:oratorio)?\b/.test(t)) return true
  return false
}

function avisosRepeticionCalendario(visit: Visit, coord?: CoordinationItem) {
  const texto = textoOperativoVisita(visit, coord)
  if (!/(hay que repetir|debe repetir|deben repetir|repetir\b|repite[rn]?\b|a repetir|\bretest\b|\bre[\s-]*test\b)/i.test(texto)) return [] as string[]
  const avisos: string[] = []
  const vistos = new Set<string>()
  const patron = /([^.\n;|]{0,60}(?:hay que |debe(?:n)? )?(?:repeti\w+|retest|re[\s-]*test)[^.\n;|]{0,60})/gi
  for (const coincidencia of texto.matchAll(patron)) {
    const aviso = (coincidencia[1] || '').replace(/\s+/g, ' ').trim()
    const clave = aviso.toLocaleLowerCase('es')
    if (!aviso || vistos.has(clave)) continue
    vistos.add(clave)
    avisos.push(aviso)
  }
  if (avisos.length) return avisos
  if (visitaSinEsquemaEsperado(texto)) return ['RETEST (según Calendar)']
  return ['Hay que repetir (según Calendar)']
}

/** Qué dice Calendar para una excepción operativa (RETEST, CI, reconsentir, etc.). */
function detalleCalendarioVisita(visit: Visit, coord?: CoordinationItem) {
  const partes: string[] = []
  function agregar(texto: string) {
    const limpio = (texto || '').replace(/\s+/g, ' ').trim()
    if (!limpio) return
    const clave = limpio.toLocaleLowerCase('es')
    if (partes.some(item => item.toLocaleLowerCase('es') === clave)) return
    partes.push(limpio)
  }
  for (const aviso of avisosRepeticionCalendario(visit, coord)) agregar(aviso)
  for (const item of itemsRetestCalendario(visit, coord)) agregar(item)
  for (const consent of consentimientosDesdeCalendario(visit, coord)) {
    agregar(limpiarEtiquetaConsentimiento(consent.texto) || consent.texto)
  }
  for (const ind of visit.calendar_indications || []) {
    if (/reconsent|consent|fci|\bci\b|lab|muestra|repet|retest|discontin/i.test(ind)) agregar(ind)
  }
  for (const alerta of visit.alerts || []) {
    const msg = typeof alerta === 'string' ? alerta : (alerta.message || '')
    if (!/(reconsent|repet|retest|fci|firmar|discontin)/i.test(msg)) continue
    if (/(matriz|identificador|modalidad)/i.test(msg)) continue
    agregar(msg.replace(/^Calendar menciona\s+/i, '').replace(/;\s*alerta prioritaria.*$/i, '').trim())
  }
  return partes.join(' · ') || 'indicación operativa'
}

/** Qué hay que retestear según Calendar (analitos / procedimientos nombrados). */
function itemsRetestCalendario(visit: Visit, coord?: CoordinationItem) {
  const texto = textoOperativoVisita(visit, coord)
  const avisos = avisosRepeticionCalendario(visit, coord)
  const esRetest = visitaSinEsquemaEsperado(texto) || avisos.length > 0
  if (!esRetest) return [] as string[]
  const fuente = [texto, ...avisos].join('\n')
  const catalogo: [RegExp, string][] = [
    [/hemograma/i, 'Hemograma'],
    [/hepatograma/i, 'Hepatograma'],
    [/potasio/i, 'Potasio'],
    [/\b(?:egfr|tfge)\b/i, 'TFGe/EGFR'],
    [/cortisol/i, 'Cortisol'],
    [/orina/i, 'Orina'],
    [/embarazo/i, 'Embarazo'],
    [/glucemia|glucosa/i, 'Glucemia'],
    [/creatinina/i, 'Creatinina'],
    [/lipid|colesterol|triglic/i, 'Perfil lipídico'],
    [/\bmuestras?\b/i, 'Muestras'],
    [/\becg\b/i, 'ECG'],
  ]
  const hallados: string[] = []
  for (const [patron, etiqueta] of catalogo) {
    if (patron.test(fuente) && !hallados.includes(etiqueta)) hallados.push(etiqueta)
  }
  if (hallados.length) return hallados
  if (avisos.length) return avisos
  return ['Laboratorio (RETEST sin detalle en Calendar)']
}

function consentimientosDesdeCalendario(visit: Visit, coord?: CoordinationItem): ConsentimientoHallazgo[] {
  const texto = textoOperativoVisita(visit, coord)
  const fragmentos = texto.split(/[\n;/|]+/).map(item => item.trim()).filter(Boolean)
  const salida: ConsentimientoHallazgo[] = []
  const vistos = new Set<string>()
  for (const fragmento of fragmentos) {
    const hallazgo = clasificarConsentimiento(fragmento)
    if (!hallazgo || hallazgo.accion === 'ninguna') continue
    const clave = limpiarEtiquetaConsentimiento(hallazgo.texto).toLocaleLowerCase('es')
    if (vistos.has(clave)) continue
    vistos.add(clave)
    salida.push({ ...hallazgo, condicion: hallazgo.condicion || 'según Calendar' })
  }
  if (salida.length) return salida
  const normalizado = normalizarTextoGuia(texto)
  if (!/\bfci\b|\bci\b|consentimiento|reconsent/.test(normalizado)) return []
  const sintetico = clasificarConsentimiento(/\bfci\b/i.test(texto) ? 'Firmar FCI' : /reconsent/i.test(texto) ? 'Reconsentir' : 'Firmo CI', 'según Calendar')
  return sintetico && sintetico.accion !== 'ninguna' ? [sintetico] : []
}

function fusionarConsentimientos(base: ReturnType<typeof analizarConsentimientosGuia>, extras: ConsentimientoHallazgo[] = []) {
  return fusionarYAgruparConsentimientos(base.hallazgos, extras)
}

/** Procedimientos que Calendar pide aunque no haya sección en ESQUEMAS (RETEST, repetición, CI/FCI). */
function procedimientosDesdeCalendario(visit: Visit, coord?: CoordinationItem) {
  const texto = textoOperativoVisita(visit, coord)
  const t = texto.toLocaleLowerCase('es')
  const avisos = avisosRepeticionCalendario(visit, coord)
  const consents = consentimientosDesdeCalendario(visit, coord)
  const salida: string[] = []
  const pideLab = visitaSinEsquemaEsperado(texto)
    || avisos.some(aviso => /lab|sangre|orina|extracci/i.test(aviso))
    || /(?:repeti|hay que|debe).{0,40}(lab|sangre|orina|extracci)|(lab|sangre|orina|extracci).{0,40}(?:repeti|retest)/i.test(t)
  const pideEcg = avisos.some(aviso => /\becg\b/i.test(aviso))
    || /(?:repeti|hay que|debe|retest).{0,40}\becg\b|\becg\b.{0,40}(?:repeti|retest)/i.test(t)
  if (pideLab) salida.push('Laboratorio')
  if (pideEcg) salida.push('ECG')
  // Los FCI/CI no se expanden a filas · inicio/· firma en el checklist: van como un solo consentimiento.
  for (const item of consents.filter(consent => consent.accion === 'firmar')) {
    const titulo = tituloConsentimiento(item.texto)
    if (titulo && !salida.some(nombre => familiaConsentimiento(nombre) === familiaConsentimiento(titulo))) salida.push(titulo)
  }
  return consolidarProcedimientosConsentimiento([...new Set(salida)])
}

function correspondeCalendario(visit: Visit, paso: string, coord?: CoordinationItem) {
  const procs = procedimientosDesdeCalendario(visit, coord)
  if (paso === 'laboratorio') return procs.includes('Laboratorio')
  if (paso === 'ecg') return procs.includes('ECG')
  return false
}

function camposDesdeExcepcionCalendario(visit: Visit, coord?: CoordinationItem): CampoEditorEsquema[] {
  const campos: CampoEditorEsquema[] = []
  for (const clave of procedimientosDesdeCalendario(visit, coord)) {
    if (clave === 'FCI Inicio') campos.push({ key: clave, label: clave, condicion: 'según Calendar', tipo: 'fci-inicio' })
    else if (clave === 'FCI Firma') campos.push({ key: clave, label: clave, condicion: 'según Calendar', tipo: 'fci-firma' })
    else campos.push({ key: clave, label: clave, condicion: 'según Calendar', tipo: 'hora' })
  }
  return campos
}

function accionCobertura(estado: string) {
  if (estado === 'Sin esquema esperado') return ''
  if (estado === 'Protocolo sin vincular') return 'Buscar protocolo y guía'
  if (estado === 'Visita sin guía' || estado === 'Visita sin guía en Drive') return 'Buscar sección cercana'
  if (estado === 'Guía pendiente de validación' || estado === 'Varios documentos posibles') return 'Revisar guía'
  if (estado === 'Falta confirmar la visita') return 'Buscar sección cercana'
  return ''
}

function ordenPendiente(estado: string) {
  if (estado === 'Guía pendiente de validación') return 0
  if (estado === 'Visita sin guía' || estado === 'Visita sin guía en Drive') return 1
  if (estado === 'Protocolo sin vincular') return 2
  if (estado === 'Sin esquema esperado') return 9
  return 3
}

function formatCivil(iso: string) {
  const [year, month, day] = iso.slice(0, 10).split('-')
  return `${day}/${month}/${year}`
}

function CoberturaDrive({ filas, estado = 'lista', onActualizar, onUltimoRecurso }: {
  filas: CoberturaFila[]
  estado?: 'cargando' | 'lista' | 'error'
  onActualizar?: () => void
  onUltimoRecurso?: (fila: CoberturaFila) => void
}) {
  const [abierta, setAbierta] = useState<string | null>(null)
  const [detalle, setDetalle] = useState<Record<string, CoberturaBusqueda>>({})
  const [aviso, setAviso] = useState('')
  const ordenadas = [...comoLista<CoberturaFila>(filas)]
    .filter(fila => fila.estado !== 'vinculada'
      && fila.estado !== 'Sin esquema esperado'
      && fila.estado !== 'Procedimientos sin guía'
      && !visitaSinEsquemaEsperado(fila.visita)
      && !/visita\s+no\s+programada|\bunsch|turno\s+de\s+procedimiento/i.test(fila.visita))
    .sort((a, b) => ordenPendiente(a.estado) - ordenPendiente(b.estado) || a.protocolo.localeCompare(b.protocolo))
  function actuar(fila: CoberturaFila) {
    const clave = `${fila.protocolo}|${fila.visita}`
    setAbierta(clave)
    setAviso('')
    if (fila.estado === 'Guía pendiente de validación') {
      setDetalle(actual => ({ ...actual, [clave]: { motivo: '', encontrados: fila.candidatos, cercanos: [], ultimo_recurso: true } }))
      return
    }
    fetch(`${API}/api/clinical/caratulas/cobertura/buscar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ protocolo: fila.protocolo, visita: fila.visita }),
    }).then(response => response.json()).then(resultado => setDetalle(actual => ({ ...actual, [clave]: resultado }))).catch(() => setDetalle(actual => ({ ...actual, [clave]: { motivo: 'No se pudo consultar los archivos de procedimientos.', encontrados: [], cercanos: [], ultimo_recurso: true } })))
  }
  async function confirmarSeccion(fila: CoberturaFila, configId: string) {
    setAviso('')
    const respuesta = await fetch(`${API}/api/clinical/caratulas/cobertura/confirmar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ protocolo: fila.protocolo, visita: fila.visita, config_id: configId }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo confirmar la sección')
      return
    }
    setAbierta(null)
    onActualizar?.()
  }
  function tarjetaCandidata(fila: CoberturaFila, guia: GuiaCandidata, etiqueta: string) {
    return <div className="cobertura-candidata" key={`${etiqueta}|${guia.config_id}`}>
      <div>
        <p><strong>{etiqueta}</strong> · {guia.documento}</p>
        <p>Sección {guia.seccion}</p>
        <p>{guia.version}{guia.modificado ? ` · modificado ${guia.modificado}` : ''}</p>
        {guia.resumen && guia.resumen.length > 0 && <ol>{guia.resumen.slice(0, 6).map(item => <li key={item}>{item}</li>)}</ol>}
      </div>
      <button type="button" className="secondary" onClick={() => void confirmarSeccion(fila, guia.config_id)}>Usar esta sección</button>
    </div>
  }
  function muestraUltimoRecurso(fila: CoberturaFila, panel: CoberturaBusqueda | null) {
    if (panel?.sin_esquema_esperado) return false
    if (panel?.ultimo_recurso) return true
    return /sin guía|sin vincular|pendiente de validación|varios documentos|falta confirmar/i.test(fila.estado)
  }
  return <section className="audit-sheet cobertura-drive">
    <h2>Cobertura de Drive</h2>
    <p>Primero los pendientes con una acción. Nombre y número de paciente para ubicar la cita. La vigencia la confirma la SC. RETEST / repetir laboratorio pueden no tener sección en ESQUEMAS.</p>
    {aviso && <p className="auth-aviso">{aviso}</p>}
    {estado === 'cargando' && ordenadas.length === 0 && <p className="field-note">Consultando pendientes de vinculación…</p>}
    {estado === 'error' && ordenadas.length === 0 && <p className="auth-aviso">No se pudo cargar la cobertura de Drive. Se conserva la última consulta válida.</p>}
    {estado === 'lista' && ordenadas.length === 0 && <p>No hay pendientes de vinculación para esta fecha. La coincidencia única de la carpeta operativa ya está en la lista diaria.</p>}
    {ordenadas.length > 0 && <table className="sc-table cobertura-compacta"><thead><tr><th>Paciente</th><th>Protocolo · visita</th><th>Pendiente y rescate</th></tr></thead>
      <tbody>{ordenadas.map(fila => {
        const clave = `${fila.protocolo}|${fila.visita}`
        const accion = accionCobertura(fila.estado)
        const panel = abierta === clave ? detalle[clave] : null
        const pacientes = comoLista<CoberturaPaciente>(fila.pacientes)
        const rescate = muestraUltimoRecurso(fila, panel)
        return <tr key={clave}>
          <td className="cobertura-pacientes">{pacientes.length === 0 ? '—' : pacientes.map(item => {
            const nombre = sanitizeMedicalText(item.nombre || '').trim()
            const id = (item.id || '').trim()
            return <span className="cobertura-paciente" key={`${id}|${nombre}`}>
              <strong>{nombre || 'Sin nombre'}</strong>
              {id ? <small>{id}</small> : null}
            </span>
          })}</td>
          <td>
            <strong>{fila.protocolo}</strong>
            <small>{fila.visita} · {fila.cantidad} visita{fila.cantidad === 1 ? '' : 's'}</small>
          </td>
          <td>
            <div className="cobertura-rescate">
              <span className="estado-etiqueta pendiente" title={fila.estado}>{fila.estado}</span>
              {accion && !panel && <button type="button" className="coord-btn rescate" onClick={() => actuar(fila)}>{accion}</button>}
              {accion && panel && <button type="button" className="coord-btn secundario" onClick={() => setAbierta(null)}>Plegar búsqueda</button>}
              {rescate && onUltimoRecurso && <button type="button" className="coord-btn secundario" onClick={() => onUltimoRecurso(fila)}>Último recurso</button>}
            </div>
            {fila.seleccion && <small className="estado-etiqueta hecho">Alias confirmado</small>}
            {panel && <div className="cobertura-panel">
              {panel.motivo && <p>{panel.motivo}</p>}
              {(panel.encontrados || []).map(guia => tarjetaCandidata(fila, guia, 'Coincidencia'))}
              {(panel.cercanos || []).map(guia => tarjetaCandidata(fila, guia, 'Sección cercana'))}
              {panel.ultimo_recurso && !panel.sin_esquema_esperado && (
                <p className="field-note">Si ninguna sección sirve, usá «Último recurso» arriba para abrir la cita.</p>
              )}
              {panel.sin_esquema_esperado && <p className="field-note">No hace falta vincular esquema para RETEST / repetición de laboratorio.</p>}
            </div>}
          </td>
        </tr>
      })}</tbody>
    </table>}
  </section>
}

function tituloSeccion(texto: string) {
  return texto.trim().replace(/[:\s]+$/g, '').toLowerCase()
}

function sugerenciaMes(visita: string, filas: { codigo: string; alias: string; seccion: string }[] | unknown) {
  const lista = comoLista<{ codigo: string; alias: string; seccion: string }>(filas)
  const mes = (visita.match(/mes\s*(\d+)/i) || [])[1]
  if (!mes) return null
  const clave = `mes ${mes}`
  const coinciden = lista.filter(item => tituloSeccion(item.alias || '') === clave || tituloSeccion(item.seccion || '') === clave)
  return coinciden.length === 1 ? coinciden[0] : null
}

function VisitasAVerificar({ visitas }: { visitas: Visit[] }) {
  const filas = visitas.flatMap(visita => (visita.alerts || []).filter(alerta => /verificar en coordinación/i.test(alerta.message)).map(alerta => ({
    id: visita.id,
    nombre: sanitizeMedicalText(visita.participant_name || '').trim() || 'Sin nombre',
    paciente: (visita.participant_id || '').trim() || 'sin ID',
    texto: `${visita.protocol} · ${visita.visit}: ${alerta.message}`,
  })))
  if (filas.length === 0) return null
  return <section className="audit-sheet">
    <h2>Visitas a verificar</h2>
    <p>El mismo evento menciona otra visita. No se cargó una segunda sección hasta confirmarlo. Nombre y número de paciente para ubicar la cita.</p>
    {filas.map(fila => <p key={fila.id}><strong>{fila.nombre}</strong> · {fila.paciente} · {fila.texto}</p>)}
  </section>
}

type EstadoCalendarWrite = {
  visible?: boolean
  estado?: 'sin_conectar' | 'conectado' | 'requiere_reconexion' | string
  cuenta_google?: string
  mensaje?: string | null
  motivo?: string
  puede_agendar?: boolean
  cuenta_google_vinculada?: boolean
  aviso_solo_lectura?: string
}

function AgendarCalendar({ fecha, onCambio, onIrMiCuenta }: { fecha: string; onCambio: () => void; onIrMiCuenta: () => void }) {
  const [protocolo, setProtocolo] = useState('')
  const [participanteId, setParticipanteId] = useState('')
  const [nombre, setNombre] = useState('')
  const [visita, setVisita] = useState('')
  const [medico, setMedico] = useState('')
  const [horaInicio, setHoraInicio] = useState('09:00')
  const [horaFin, setHoraFin] = useState('')
  const [aviso, setAviso] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [conexion, setConexion] = useState<EstadoCalendarWrite | null>(null)

  useEffect(() => {
    let cancelado = false
    function cargar() {
      fetch(`${API}/api/clinical/calendar/escritura`)
        .then(async response => response.ok ? response.json() : null)
        .then(datos => { if (!cancelado) setConexion(datos) })
        .catch(() => { if (!cancelado) setConexion(null) })
    }
    cargar()
    function alVolver(evento: MessageEvent) {
      if (evento?.data?.type === 'studyflow-google-oauth') cargar()
    }
    window.addEventListener('message', alVolver)
    window.addEventListener('focus', cargar)
    return () => {
      cancelado = true
      window.removeEventListener('message', alVolver)
      window.removeEventListener('focus', cargar)
    }
  }, [])

  function guardar() {
    setGuardando(true)
    setAviso('Guardando en Calendar…')
    fetch(`${API}/api/clinical/calendar/agendar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({
        fecha,
        protocolo,
        participante_id: participanteId,
        nombre,
        visita,
        medico,
        hora_inicio: horaInicio,
        hora_fin: horaFin || undefined,
      }),
    }).then(async response => {
      const cuerpo = await response.json().catch(() => ({}))
      if (!response.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo agendar')
        return
      }
      setAviso(cuerpo.mensaje || 'Cita agendada')
      setParticipanteId('')
      setNombre('')
      setVisita('')
      onCambio()
    }).catch(() => setAviso('No se pudo agendar')).finally(() => setGuardando(false))
  }

  if (!conexion?.visible) return null
  const puedeAgendar = Boolean(conexion.puede_agendar)
  return (
    <section className="audit-sheet">
      <h2>Agendar en Calendar</h2>
      <p>
        Solo Study Coordinators de CEMEDIC. Cada acción usa el token del usuario en sesión.
        La cuenta Google se vincula en Mi cuenta; después se habilita Agendar/Reprogramar.
        Drive y Screening siguen en solo lectura.
      </p>
      {conexion.mensaje && <p className="auth-aviso">{conexion.mensaje}</p>}
      {conexion.aviso_solo_lectura && <p>{conexion.aviso_solo_lectura}</p>}
      {!puedeAgendar && (
        <p>
          <button type="button" className="secondary" onClick={onIrMiCuenta}>Ir a Mi cuenta</button>
        </p>
      )}
      <p><input value={protocolo} onChange={e => setProtocolo(e.target.value)} placeholder="Protocolo" aria-label="Protocolo" />
        <input value={participanteId} onChange={e => setParticipanteId(e.target.value)} placeholder="ID participante" aria-label="ID participante" />
        <input value={nombre} onChange={e => setNombre(e.target.value)} placeholder="Nombre" aria-label="Nombre" /></p>
      <p><input value={visita} onChange={e => setVisita(e.target.value)} placeholder="Visita (ej. V3)" aria-label="Visita" />
        <input value={medico} onChange={e => setMedico(e.target.value)} placeholder="Médico" aria-label="Médico" />
        <input type="time" value={horaInicio} onChange={e => setHoraInicio(e.target.value)} aria-label="Hora inicio" />
        <input type="time" value={horaFin} onChange={e => setHoraFin(e.target.value)} aria-label="Hora fin" /></p>
      <button className="secondary" type="button" disabled={guardando || !puedeAgendar || !protocolo.trim() || !horaInicio} onClick={guardar}>Agendar</button>
      {aviso && <p className={/lectura|solo tiene|permiso/i.test(aviso) ? 'auth-aviso' : undefined}>{aviso}</p>}
    </section>
  )
}

function ReprogramarCalendar({ visita, fechaActual, onCambio, variante = 'boton' }: {
  visita: Visit
  fechaActual: string
  onCambio: (fecha?: string) => void
  variante?: 'boton' | 'menu'
}) {
  const [abierto, setAbierto] = useState(false)
  const [fecha, setFecha] = useState(fechaActual)
  const [horaInicio, setHoraInicio] = useState('09:00')
  const [horaFin, setHoraFin] = useState('')
  const [aviso, setAviso] = useState('')
  const [guardando, setGuardando] = useState(false)
  if (!abierto) {
    return <button type="button" className={variante === 'menu' ? 'mas-acciones-item' : 'coord-btn secundario'} onClick={() => setAbierto(true)}>Reprogramar</button>
  }
  function guardar() {
    setGuardando(true)
    setAviso('Reprogramando en Calendar…')
    fetch(`${API}/api/clinical/calendar/reprogramar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({
        cita_id: visita.id,
        fecha,
        hora_inicio: horaInicio,
        hora_fin: horaFin || undefined,
      }),
    }).then(async response => {
      const cuerpo = await response.json().catch(() => ({}))
      if (!response.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo reprogramar')
        return
      }
      setAviso(cuerpo.mensaje || 'Cita reprogramada')
      setAbierto(false)
      onCambio(fecha)
    }).catch(() => setAviso('No se pudo reprogramar')).finally(() => setGuardando(false))
  }
  return <div className="reprogramar-calendar">
    <p><input type="date" value={fecha} onChange={e => setFecha(e.target.value)} aria-label="Nueva fecha" />
      <input type="time" value={horaInicio} onChange={e => setHoraInicio(e.target.value)} aria-label="Nueva hora" />
      <input type="time" value={horaFin} onChange={e => setHoraFin(e.target.value)} aria-label="Hora fin" /></p>
    <button type="button" className="coord-btn secundario" disabled={guardando || !fecha || !horaInicio} onClick={guardar}>Guardar en Calendar</button>
    <button type="button" className="coord-btn cerrar" onClick={() => setAbierto(false)}>Cancelar</button>
    {aviso && <p>{aviso}</p>}
  </div>
}

function JornadasExtension({ visitas, fecha, onCambio }: { visitas: Visit[]; fecha: string; onCambio: () => void }) {
  const entradas = agruparEntradasAgenda(visitas).filter(item => item.tipo === 'jornada')
  const [ids, setIds] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState<Record<string, string>>({})
  if (entradas.length === 0) return null
  function guardar(jornadaId: string) {
    const valor = (ids[jornadaId] || '').trim()
    if (!valor) return
    setAviso(actual => ({ ...actual, [jornadaId]: 'Guardando…' }))
    fetch(`${API}/api/clinical/caratulas/jornadas/id-extension`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ jornada_id: jornadaId, participante_extension: valor }),
    }).then(async response => {
      if (!response.ok) {
        const cuerpo = await response.json().catch(() => ({}))
        setAviso(actual => ({ ...actual, [jornadaId]: typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo guardar el ID' }))
        return
      }
      setAviso(actual => ({ ...actual, [jornadaId]: 'ID de extensión guardado' }))
      onCambio()
    }).catch(() => setAviso(actual => ({ ...actual, [jornadaId]: 'No se pudo guardar el ID' })))
  }
  return <section className="audit-sheet">
    <h2>Jornada MARITIME 2 · W72 + Extensión V1</h2>
    <p>El marco se puede abrir con el ID de extensión pendiente. El ID del estudio principal queda en el cierre.</p>
    {entradas.map(entrada => {
      if (entrada.tipo !== 'jornada') return null
      const { marco } = entrada
      const pendiente = idExtensionPendiente(marco.inicio)
      return <article key={marco.key}>
        <p>{sanitizeMedicalText(marco.cierre.participant_name)} · {marco.cierre.protocol}</p>
        <p>Cierre W72 · ID {marco.cierre.participant_id || 'sin informar'}</p>
        <p>Inicio V1 de extensión · {pendiente ? 'ID pendiente' : `ID ${marco.inicio.participant_id}`}</p>
        {pendiente && <>
          <p><input value={ids[marco.jornadaId] || ''} onChange={event => setIds(actual => ({ ...actual, [marco.jornadaId]: event.target.value }))} placeholder="ID de extensión" aria-label="ID de extensión" /></p>
          <button className="secondary" type="button" disabled={!(ids[marco.jornadaId] || '').trim() || aviso[marco.jornadaId] === 'Guardando…'} onClick={() => guardar(marco.jornadaId)}>Confirmar ID de extensión</button>
        </>}
        {aviso[marco.jornadaId] && <p>{aviso[marco.jornadaId]}</p>}
      </article>
    })}
  </section>
}

function ExcepcionesCita({ visitas, fecha, asignaciones, onCambio }: { visitas: Visit[]; fecha: string; asignaciones: { cita_id: string; visita?: string }[]; onCambio: () => void }) {
  const [opciones, setOpciones] = useState<Record<string, { codigo: string; alias: string; seccion: string }[]>>({})
  const [elegido, setElegido] = useState<Record<string, string>>({})
  const [previa, setPrevia] = useState<Record<string, { seccion: string; procedimientos: string[] }>>({})
  const [aviso, setAviso] = useState<Record<string, string>>({})
  const [confirmada, setConfirmada] = useState(false)
  const excepciones = visitas.filter(visita => {
    if (asignaciones.some(item => item.cita_id === visita.id && item.visita)) return false
    const protocolo = (visita.protocol || '').trim()
    if (protocolo === 'ZENITH' && sugerenciaMes(visita.visit, opciones[protocolo] || [])) return false
    const sinVisita = !tieneNumeroVisita(visita.visit || '')
    return protocolo === 'EASI' || (sinVisita && ['MARITIME -2/184', 'REDEFINE', 'ZENITH'].includes(protocolo))
  })
  useEffect(() => {
    excepciones.forEach(visita => {
      fetch(`${API}/api/clinical/caratulas/secciones-operativas?protocolo=${encodeURIComponent(visita.protocol)}`, { headers: { 'X-Usuario-Id': '1' } })
        .then(async response => response.ok ? response.json() : [])
        .then(filas => setOpciones(actual => ({ ...actual, [visita.protocol]: comoLista<{ codigo: string; alias: string; seccion: string }>(filas) })))
        .catch(() => setOpciones(actual => ({ ...actual, [visita.protocol]: [] })))
    })
  }, [visitas])
  useEffect(() => {
    excepciones.filter(visita => visita.protocol === 'ZENITH').forEach(visita => {
      const sugerida = sugerenciaMes(visita.visit, opciones[visita.protocol] || [])
      if (!sugerida) return
      fetch(`${API}/api/clinical/caratulas/guias-jornada`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
        body: JSON.stringify({ visitas: [{ protocolo: sugerida.codigo, visita: sugerida.alias }] }),
      }).then(async response => response.ok ? response.json() : [])
        .then(filas => {
          const lista = comoLista<{ procedimientos?: string[]; auditoria?: string }>(filas)
          setPrevia(actual => ({ ...actual, [visita.id]: { seccion: sugerida.seccion, procedimientos: lista[0]?.procedimientos || [] } }))
        }).catch(() => undefined)
    })
  }, [visitas, opciones])
  if (excepciones.length === 0) return null
  function guardar(visita: Visit, valorForzado = '') {
    const valor = elegido[visita.id] || valorForzado
    const [codigo, alias] = valor.split('|')
    if (!codigo) return
    setAviso(actual => ({ ...actual, [visita.id]: 'Guardando…' }))
    const visitaAsignada = alias && alias !== visita.visit ? alias : (tieneNumeroVisita(visita.visit) ? visita.visit : alias)
    fetch(`${API}/api/clinical/caratulas/resolver-cita`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ cita_id: visita.id, fecha, codigo, visita: visitaAsignada }),
    }).then(async response => {
      if (!response.ok) {
        const cuerpo = await response.json().catch(() => ({}))
        setAviso(actual => ({ ...actual, [visita.id]: cuerpo.detail || 'No se pudo asignar la visita' }))
        return
      }
      setAviso(actual => ({ ...actual, [visita.id]: 'Visita asignada' }))
      setConfirmada(true)
      onCambio()
    }).catch(() => setAviso(actual => ({ ...actual, [visita.id]: 'No se pudo asignar la visita' })))
  }
  return <section className="audit-sheet">
    <h2>Excepciones de esta fecha</h2>
    <p>La decisión queda en esta cita. No se guarda un alias global.</p>
    {confirmada && <p>Visita asignada</p>}
    {excepciones.map(visita => {
      const filas = comoLista<{ codigo: string; alias: string; seccion: string }>(opciones[visita.protocol])
      const sinVisita = !tieneNumeroVisita(visita.visit || '')
      const sugerida = visita.protocol === 'ZENITH' ? sugerenciaMes(visita.visit, filas) : null
      const valorSugerido = sugerida ? `${sugerida.codigo}|${sugerida.alias}` : ''
      const etiqueta = visita.protocol === 'EASI' || visita.protocol === 'MK' ? 'Resolver esta cita' : 'Asignar visita a esta cita'
      const opcionesVisibles = visita.protocol === 'ZENITH'
        ? (sugerida ? [sugerida] : [])
        : (sinVisita ? filas : filas.filter((item, indice, lista) => lista.findIndex(otro => otro.codigo === item.codigo) === indice))
      return <article key={visita.id}>
        <p>{visita.protocol} · {visita.visit}{visita.physician ? ` · ${visita.physician}` : ''}</p>
        {visita.protocol === 'ZENITH' && !sugerida && <p>Sin sección coincidente</p>}
        {sugerida && <p>Sugerencia: {tituloSeccion(sugerida.seccion).toUpperCase()}</p>}
        {previa[visita.id] && <div>
          <p>Sección {previa[visita.id].seccion}</p>
          <ol>{previa[visita.id].procedimientos.map(item => <li key={item}>{item}</li>)}</ol>
        </div>}
        <p><select value={elegido[visita.id] || valorSugerido} onChange={event => setElegido(actual => ({ ...actual, [visita.id]: event.target.value }))}>
          <option value="">{visita.protocol === 'ZENITH' && !sugerida ? 'Sin sección coincidente' : sinVisita ? 'Elegir sección' : 'Elegir protocolo'}</option>
          {opcionesVisibles.map(item => <option key={`${item.codigo}|${item.alias}`} value={`${item.codigo}|${sinVisita ? item.alias : ''}`}>{sinVisita ? `${item.codigo} · ${item.alias} · ${item.seccion}` : item.codigo}</option>)}
        </select></p>
        {aviso[visita.id] && <p>{aviso[visita.id]}</p>}
        <button className="secondary" type="button" disabled={!(elegido[visita.id] || valorSugerido) || aviso[visita.id] === 'Guardando…'} onClick={() => guardar(visita, valorSugerido)}>{etiqueta}</button>
      </article>
    })}
  </section>
}

function AsignarProtocolo({ visitas, fecha, asignaciones, onCambio }: { visitas: Visit[]; fecha: string; asignaciones: { cita_id: string; codigo: string }[]; onCambio: (filas: { cita_id: string; codigo: string }[]) => void }) {
  const pendientes = visitas.filter(visita => protocoloPorDefinir(visita) && !asignaciones.some(item => item.cita_id === visita.id))
  const [catalogo, setCatalogo] = useState<{ id: number; codigo: string }[]>([])
  const [elegido, setElegido] = useState<Record<string, string>>({})
  const [previa, setPrevia] = useState<Record<string, string>>({})
  useEffect(() => {
    fetch(`${API}/api/clinical/protocolos`, { headers: { 'X-Usuario-Id': '1' } })
      .then(async response => response.ok ? response.json() : [])
      .then(filas => setCatalogo(comoLista<{ id: number; codigo: string }>(filas)))
      .catch(() => setCatalogo([]))
  }, [])
  function revisar(cita: string, protocoloId: string) {
    setElegido(actual => ({ ...actual, [cita]: protocoloId }))
    const protocolo = catalogo.find(item => String(item.id) === protocoloId)
    if (!protocolo) return
    fetch(`${API}/api/clinical/caratulas/cobertura`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ pares: [{ protocolo: protocolo.codigo, visita: 'V1', cantidad: 1 }] }),
    }).then(async response => response.ok ? response.json() : [])
      .then(filas => {
        const lista = comoLista<CoberturaFila>(filas)
        const guia = lista[0]?.candidatos[0]
        setPrevia(actual => ({ ...actual, [cita]: guia ? `${protocolo.codigo} · V1 · ${guia.documento} · ${guia.version} · sección ${guia.seccion}` : `${protocolo.codigo} · V1 · sin guía vigente para esta visita` }))
      }).catch(() => undefined)
  }
  function confirmar(visita: Visit) {
    const protocoloId = Number(elegido[visita.id] || '')
    if (!protocoloId) return
    fetch(`${API}/api/clinical/caratulas/asignaciones-cita`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ cita_id: visita.id, fecha, protocolo_id: protocoloId }),
    }).then(() => fetch(`${API}/api/clinical/caratulas/asignaciones-cita?fecha=${fecha}`, { headers: { 'X-Usuario-Id': '1' } }))
      .then(async response => response.ok ? response.json() : [])
      .then(filas => onCambio(comoLista<{ cita_id: string; codigo: string }>(filas)))
      .catch(() => undefined)
  }
  if (pendientes.length === 0) return null
  return <section className="audit-sheet">
    <h2>V1 · Protocolo por definir</h2>
    <p>Pendientes con nombre y número de paciente.</p>
    {pendientes.map(visita => <article key={visita.id}>
      <p><strong>{sanitizeMedicalText(visita.participant_name || '').trim() || 'Sin nombre'}</strong> · {(visita.participant_id || '').trim() || 'sin ID'}</p>
      <p>V1 · Protocolo por definir{visita.physician ? ` · ${visita.physician}` : ''}</p>
      <p><select value={elegido[visita.id] || ''} onChange={event => revisar(visita.id, event.target.value)}>
        <option value="">Elegir protocolo</option>
        {catalogo.map(item => <option key={item.id} value={item.id}>{item.codigo}</option>)}
      </select></p>
      {previa[visita.id] && <p>{previa[visita.id]}</p>}
      <button className="secondary" type="button" disabled={!elegido[visita.id]} onClick={() => confirmar(visita)}>Asignar protocolo a esta visita</button>
    </article>)}
  </section>
}

type GuiaAplicada = { motivo: string; procedimientos: string[]; items?: { nombre: string; condicion: string }[]; auditoria: string; cargado?: VisitaDia['cargado'] }
type LlegadaDia = { paciente: string; nombre: string; fecha: string; hora: string; aviso: string }
type PasoDia = { cita_id: string; paso: string; nombre: string; etiqueta: string; hora: string; usuario_id: number; aviso: string; id?: number; eliminado?: boolean; horario_preservado?: string }
type HorarioDia = { cita_id: string; procedimiento: string; hora: string; usuario_id: number; eliminado?: boolean; origen?: string | null; paso_cita_id?: number | null }
type AvisoCircuitoItem = { id: number; fecha: string; cita_id: string; paciente: string; nombre: string; protocolo: string; visita: string; destinatario: string; texto: string; accion: string; usuario_id: number; creado_en: string }

function App() {
  const [day, setDay] = useState(() => isoDate(new Date()))
  const [agenda, setAgenda] = useState<DayAgenda>({ date: day, visits: [] })
  const [selected, setSelected] = useState<Visit | null>(null)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [notice, setNotice] = useState('')
  const [syncStatus, setSyncStatus] = useState('sin_datos')
  const [lastSync, setLastSync] = useState('')
  const [syncErrors, setSyncErrors] = useState<string[]>([])
  const [intervalMinutes, setIntervalMinutes] = useState(15)
  const [view, setView] = useState<VistaApp>('agenda')
  useEffect(() => {
    const on360 = () => setView('estadisticas')
    window.addEventListener('studyflow-abrir-360', on360 as EventListener)
    return () => window.removeEventListener('studyflow-abrir-360', on360 as EventListener)
  }, [])
  const [masAbierto, setMasAbierto] = useState(false)
  const [llegadas, setLlegadas] = useState<LlegadaDia[]>([])
  const [pasos, setPasos] = useState<PasoDia[]>([])
  const [horarios, setHorarios] = useState<HorarioDia[]>([])
  const [avisosCircuito, setAvisosCircuito] = useState<AvisoCircuitoItem[]>([])
  const [sesion, setSesion] = useState<{ nombre: string; vista_general: boolean; es_administrador?: boolean; roles?: string[]; requiere_mi_cuenta_google?: boolean; google_conectado?: boolean } | null>(null)
  const [medicos, setMedicos] = useState<string[]>([])
  const [medicoElegido, setMedicoElegido] = useState('')
  const [listaAbierta, setListaAbierta] = useState(false)
  const [abrirCoordVisita, setAbrirCoordVisita] = useState<string | null>(null)
  const [procedimientosDia, setProcedimientosDia] = useState<string[]>([])
  const [guiasDia, setGuiasDia] = useState<Record<string, GuiaAplicada>>({})
  const [diaGuia, setDiaGuia] = useState('')
  const [guiaRevision, setGuiaRevision] = useState(0)
  const diaRef = useRef(day)
  const guiaToken = useRef(0)
  diaRef.current = day
  const [cobertura, setCobertura] = useState<CoberturaFila[]>([])
  const [coberturaEstado, setCoberturaEstado] = useState<'cargando' | 'lista' | 'error'>('cargando')
  const coberturaPedido = useRef(0)
  const [asignacionesDia, setAsignacionesDia] = useState<{ cita_id: string; codigo: string }[]>([])
  const [coordination, setCoordination] = useState<CoordinationItem[]>([])
  const [lote, setLote] = useState<{ nombre: string; id: string; protocolo: string; visita: string; medico: string; procedimientos: string[]; avisos: string[]; avisosEtiquetaCalendar: string[]; enfatizados: string[]; origen: 'esquemas' | 'calendar' | 'vacio' }[]>([])
  const [resumenLote, setResumenLote] = useState<{ listas: number; retests: number; otrasCal: number; detalleCal: { nombre: string; id: string; protocolo: string; visita: string; detalle: string; tipo: 'retest' | 'calendar' }[]; fuera: { nombre: string; id: string; protocolo: string; visita: string; motivo: string }[] } | null>(null)
  const loteListo = useRef(false)
  const [revealed, setRevealed] = useState<string | null>(null)

  function applyAgenda(data: DayAgenda & { connected?: boolean; message?: string | null }) {
    if ((data.date || '').slice(0, 10) !== diaRef.current) return
    const visitas = normalizarVisitas(data.visits)
    const enCurso = data.sync_status === 'en_curso'
    const incompleta = enCurso || data.sync_status === 'error'
    if (!(incompleta && visitas.length === 0)) {
      setAgenda({ date: data.date, visits: visitas })
      setCoordination(Array.isArray(data.coordination) ? data.coordination : [])
      if (!enCurso) setSelected(visitas[0] ?? null)
    }
    setSyncStatus(data.sync_status || 'sin_datos')
    setLastSync(data.last_sync || '')
    setSyncErrors(Array.isArray(data.errors) ? data.errors : [])
    if (data.sync_interval_minutes) setIntervalMinutes(data.sync_interval_minutes)
    setNotice(data.message || '')
  }

  useEffect(() => {
    if (view !== 'coordinacion' && view !== 'atencion' && !listaAbierta) return
    fetch(`${API}/api/clinical/caratulas/asignaciones-cita?fecha=${day}`, { headers: { 'X-Usuario-Id': '1' } })
      .then(async response => response.ok ? response.json() : [])
      .then(filas => setAsignacionesDia(comoLista<{ cita_id: string; codigo: string }>(filas)))
      .catch(() => setAsignacionesDia([]))
  }, [view, day, listaAbierta])

  const claveCobertura = useMemo(() => {
    if (agenda.date !== day) return ''
    return agenda.visits.map(visita => {
      const identidad = identidadCita(visita, asignacionesDia)
      const cruda = visita.visit || ''
      const conLetra = cruda.match(/\b(?:visita|v)\s*(\d+[a-z]?)\b/i)
      const etiqueta = visitaSinEsquemaEsperado(textoOperativoVisita(visita)) || /visita\s+no\s+programada/i.test(identidad.visita)
        ? identidad.visita
        : (conLetra ? `V${conLetra[1].toUpperCase()}` : (identidad.visita || cruda || 'V?'))
      return `${identidad.protocolo || visita.protocol}|${etiqueta}|${visita.participant_id || ''}|${visita.id}`
    }).sort().join('\n')
  }, [agenda.date, agenda.visits, day, asignacionesDia])

  useEffect(() => {
    if (view !== 'coordinacion') return
    if (agenda.date !== day) {
      setCobertura([])
      setCoberturaEstado('cargando')
      return
    }
    const pedido = ++coberturaPedido.current
    const pares = [...agenda.visits.reduce((mapa, visita) => {
      const identidad = identidadCita(visita, asignacionesDia)
      const cruda = visita.visit || ''
      const conLetra = cruda.match(/\b(?:visita|v)\s*(\d+[a-z]?)\b/i)
      const etiqueta = visitaSinEsquemaEsperado(textoOperativoVisita(visita)) || /visita\s+no\s+programada/i.test(identidad.visita)
        ? identidad.visita
        : (conLetra ? `V${conLetra[1].toUpperCase()}` : (identidad.visita || cruda || 'V?'))
      const clave = `${identidad.protocolo || visita.protocol}|${etiqueta}`
      const actual = mapa.get(clave) || { protocolo: identidad.protocolo || visita.protocol, visita: etiqueta, cantidad: 0, pacientes: [] as CoberturaPaciente[] }
      actual.cantidad += 1
      actual.pacientes.push({
        nombre: sanitizeMedicalText(visita.participant_name || '').trim(),
        id: (visita.participant_id || '').trim(),
      })
      mapa.set(clave, actual)
      return mapa
    }, new Map<string, { protocolo: string; visita: string; cantidad: number; pacientes: CoberturaPaciente[] }>()).values()]
    const pacientesPorPar = new Map(pares.map(par => [`${par.protocolo}|${par.visita}`, par.pacientes]))
    if (pares.length === 0) {
      // Sin citas aún (p. ej. sync en curso): no declarar “sin pendientes”.
      if (syncStatus === 'en_curso' || syncStatus === 'sin_datos') {
        setCoberturaEstado('cargando')
        return
      }
      if (pedido !== coberturaPedido.current) return
      setCobertura([])
      setCoberturaEstado('lista')
      return
    }
    setCoberturaEstado(actual => (actual === 'lista' ? 'lista' : 'cargando'))
    fetch(`${API}/api/clinical/caratulas/cobertura`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ pares: pares.map(({ protocolo, visita, cantidad }) => ({ protocolo, visita, cantidad })) }),
    }).then(async response => {
      if (pedido !== coberturaPedido.current) return null
      if (!response.ok) throw new Error('cobertura')
      return response.json()
    }).then(filas => {
      if (pedido !== coberturaPedido.current || filas == null) return
      setCobertura(comoLista<CoberturaFila>(filas).map(fila => ({
        ...fila,
        pacientes: pacientesPorPar.get(`${fila.protocolo}|${fila.visita}`)
          || pacientesPorPar.get(`${fila.protocolo}|${(fila.visita || '').replace(/^visita\s*/i, 'V')}`)
          || [],
      })))
      setCoberturaEstado('lista')
    }).catch(() => {
      if (pedido !== coberturaPedido.current) return
      // No borrar pendientes ya mostrados: fallo ≠ “sin pendientes”.
      setCoberturaEstado(actual => {
        // 'lista' si ya había filas visibles; si no, error
        return actual === 'lista' ? 'lista' : 'error'
      })
    })
  }, [view, claveCobertura, agenda.date, day, guiaRevision, syncStatus])

  useEffect(() => {
    let cancelled = false
    let retry = 0
    let enVuelo = false
    setLoading(true)
    const pull = () => {
      if (cancelled || enVuelo) return
      enVuelo = true
      fetch(`${API}/api/calendar/sync?day=${day}`, { method: 'POST' })
        .then(response => response.ok ? response.json() : Promise.reject(new Error('sync')))
        .then((data: DayAgenda) => {
          if (cancelled) return
          applyAgenda(data)
          const visitas = Array.isArray(data.visits) ? data.visits.length : 0
          // Si ya hay citas conservadas, no bloquees la UI aunque Google siga en curso.
          if (visitas > 0) setLoading(false)
          if (data.sync_status === 'en_curso') {
            retry = window.setTimeout(pull, 5000)
            return
          }
          setLoading(false)
        })
        .catch(() => { if (!cancelled) { setNotice('No se pudo sincronizar. Se conserva la agenda ya cargada.'); setLoading(false) } })
        .finally(() => { enVuelo = false })
    }
    pull()
    const timer = window.setInterval(pull, Math.max(intervalMinutes, 5) * 60 * 1000)
    return () => { cancelled = true; window.clearTimeout(retry); window.clearInterval(timer) }
  }, [day, intervalMinutes])

  useEffect(() => {
    const usuario = sessionStorage.getItem('sf-usuario') || '1'
    Promise.all([
      fetch(`${API}/api/clinical/auditoria/sesion`, { headers: { 'X-Usuario-Id': usuario } }).then(async response => response.ok ? response.json() : null),
      fetch(`${API}/api/clinical/llegadas/medicos`, { headers: { 'X-Usuario-Id': usuario } }).then(async response => response.ok ? response.json() : { medicos: [] }),
      fetch(`${API}/api/sesion`).then(async response => response.ok ? response.json() : null),
    ]).then(([fila, lista, puerta]: [{ nombre: string; vista_general: boolean; es_administrador?: boolean; roles?: string[] } | null, { medicos: string[] }, { requiere_mi_cuenta_google?: boolean; google_conectado?: boolean; nombre?: string; roles?: string[]; rol_activo?: string; es_administrador?: boolean; autenticado?: boolean } | null]) => {
      // /api/sesion trae el rol activo del login; auditoria a veces devuelve roles [] y no debe pisarlo.
      const rolesPuerta = Array.isArray(puerta?.roles) ? puerta!.roles!.filter(Boolean) : []
      const rolesFila = Array.isArray(fila?.roles) ? fila!.roles!.filter(Boolean) : []
      const rolesSesion = rolesPuerta.length ? rolesPuerta : rolesFila
      const base = (puerta?.autenticado && puerta.nombre)
        ? { nombre: puerta.nombre, vista_general: false, es_administrador: puerta.es_administrador, roles: rolesSesion }
        : (fila && typeof fila.nombre === 'string' ? { ...fila, roles: rolesSesion } : null)
      if (!base) {
        setSesion(null)
        return
      }
      // Solo en Vite DEV. En build de producción el flag localStorage no tiene efecto.
      const skipGoogle = import.meta.env.DEV === true
        && typeof localStorage !== 'undefined'
        && localStorage.getItem('studyflow-dev-skip-google') === '1'
      const requiereGoogle = Boolean(puerta?.requiere_mi_cuenta_google) && !skipGoogle
      setSesion({
        ...base,
        roles: rolesSesion,
        requiere_mi_cuenta_google: requiereGoogle,
        google_conectado: Boolean(puerta?.google_conectado),
      })
      if (requiereGoogle) setView('cuenta')
      else setView(vistaInicial(rolesSesion))
      setMedicos(lista.medicos || [])
      const general = Boolean(base.vista_general || base.es_administrador || rolesSesion.includes('administrador') || rolesSesion.includes('coordinador'))
      if (general) setMedicoElegido('')
      else if ((lista.medicos || []).includes(base.nombre)) setMedicoElegido(base.nombre)
    }).catch(() => setSesion(null))
  }, [])

  const rolesNav = sesion?.roles
  const ver = (vista: VistaApp) => {
    if (!sesion) return import.meta.env.VITE_IDENTIDAD !== 'sesion'
    return puedeVerVista(rolesNav, vista)
  }
  const masItems = (
    [
      { id: 'clinica' as const, label: 'Clínica', icon: true },
      { id: 'estadisticas' as const, label: 'Paciente 360°', icon: false },
      { id: 'auditoria' as const, label: 'Auditoría', icon: 'audit' as const },
      { id: 'ficticios' as const, label: 'Ejemplos', icon: false },
      { id: 'caratulas' as const, label: 'Carátulas', icon: false },
    ] as const
  ).filter(item => ver(item.id))
  useEffect(() => {
    if (!sesion?.roles) return
    setView(actual => {
      if (sesion.requiere_mi_cuenta_google) return 'cuenta'
      return corregirVista(sesion.roles, actual)
    })
  }, [sesion?.roles, sesion?.requiere_mi_cuenta_google])

  const jornada = agenda.date === day ? agenda.visits : []
  const visits = useMemo(() => jornada.filter(v =>
    `${v.participant_id} ${v.participant_name} ${v.protocol} ${v.physician}`.toLowerCase().includes(query.toLowerCase())
  ), [jornada, query])
  const citasVisibles = (lista: Visit[]) => medicoElegido ? lista.filter(visita => citaDelMedico(visita.physician, medicoElegido)) : lista

  function syncCalendar() {
    const fecha = day
    setSyncing(true)
    setNotice('')
    fetch(`${API}/api/calendar/sync?day=${fecha}`, { method: 'POST' })
      .then(response => response.json())
      .then((data: DayAgenda & { connected?: boolean; message?: string | null }) => {
        if (fecha !== diaRef.current) return
        applyAgenda(data)
        setRevealed(null)
        if (!data.connected && fecha === diaRef.current) setNotice(data.message || 'Google Calendar todavía no está conectado')
      })
      .catch(() => setNotice('Google Calendar todavía no está conectado'))
      .finally(() => setSyncing(false))
  }

  const citasDelDia = agenda.visits.map(visit => visit.id).join('|')
  useEffect(() => {
    if (agenda.date !== day) return
    if (syncStatus === 'en_curso' || syncStatus === 'sin_datos') return
    if (agenda.visits.length === 0) {
      if (syncStatus === 'actualizada' || syncStatus === 'conservada') {
        setGuiasDia({})
        setDiaGuia(day)
        setResumenLote({ listas: 0, retests: 0, otrasCal: 0, detalleCal: [], fuera: [] })
        setLote([])
      }
      return
    }
    const token = ++guiaToken.current
    const fecha = day
    const visitas = agenda.visits
    const coordinacion = coordination
    let cancelado = false
    fetch(`${API}/api/clinical/caratulas/asignaciones-cita?fecha=${fecha}`, { headers: { 'X-Usuario-Id': '1' } })
      .then(async response => response.ok ? response.json() : [])
      .then(raw => {
        if (cancelado || guiaToken.current !== token || diaRef.current !== fecha) return null
        const asignaciones = comoLista<{ cita_id: string; codigo: string; visita?: string }>(raw)
        setAsignacionesDia(asignaciones)
        return prepararCaratulas(visitas, coordinacion, asignaciones)
      })
      .then(preparado => {
        if (!preparado || cancelado || guiaToken.current !== token || diaRef.current !== fecha) return
        setGuiasDia(preparado.mapa)
        setDiaGuia(fecha)
        setResumenLote({ listas: preparado.hojas.length, retests: preparado.retests, otrasCal: preparado.otrasCal, detalleCal: preparado.detalleCal, fuera: preparado.fuera })
        setLote(preparado.hojas)
      })
      .catch(() => undefined)
    return () => { cancelado = true }
  }, [day, citasDelDia, agenda.date, syncStatus, lastSync, guiaRevision, coordination])

  useEffect(() => {
    if (!loteListo.current) return
    loteListo.current = false
    document.body.classList.add('print-caratula-lote')
    window.print()
    document.body.classList.remove('print-caratula-lote')
  }, [lote])

  function imprimirLote() {
    if (diaGuia !== day || !resumenLote || resumenLote.listas === 0) return
    loteListo.current = true
    setLote(actual => [...actual])
  }

  function imprimirLista() {
    setListaAbierta(true)
    window.setTimeout(() => {
      document.body.classList.add('print-jornada')
      window.print()
      document.body.classList.remove('print-jornada')
    }, 50)
  }

  function abrirLista() {
    setListaAbierta(true)
    setGuiaRevision(valor => valor + 1)
  }

  useEffect(() => {
    let activo = true
    let enVuelo = false
    let controlador: AbortController | null = null
    const leerTodo = () => {
      if (!activo || enVuelo) return
      enVuelo = true
      controlador?.abort()
      const ac = new AbortController()
      controlador = ac
      const opts = { headers: { 'X-Usuario-Id': '1' }, signal: ac.signal }
      const headers = { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' }
      const optsAuth = { headers, signal: ac.signal }
      Promise.all([
        fetch(`${API}/api/clinical/llegadas?fecha=${day}`, optsAuth).then(respuesta => respuesta.ok ? respuesta.json() : { llegadas: [] }).catch(() => ({ llegadas: [] })),
        fetch(`${API}/api/clinical/llegadas/pasos?fecha=${day}`, optsAuth).then(respuesta => respuesta.ok ? respuesta.json() : { pasos: [] }).catch(() => ({ pasos: [] })),
        fetch(`${API}/api/clinical/llegadas/horarios?fecha=${day}`, optsAuth).then(respuesta => respuesta.ok ? respuesta.json() : { horarios: [] }).catch(() => ({ horarios: [] })),
        fetch(`${API}/api/clinical/llegadas/avisos?fecha=${day}`, optsAuth).then(respuesta => respuesta.ok ? respuesta.json() : { avisos: [] }).catch(() => ({ avisos: [] })),
      ]).then(([llegadasDatos, pasosDatos, horariosDatos, avisosDatos]) => {
        if (!activo || ac.signal.aborted) return
        setLlegadas(llegadasDatos.llegadas || [])
        setPasos(pasosDatos.pasos || [])
        setHorarios(horariosDatos.horarios || [])
        setAvisosCircuito(Array.isArray(avisosDatos.avisos) ? avisosDatos.avisos : [])
      }).finally(() => {
        if (controlador === ac) enVuelo = false
      })
    }
    leerTodo()
    const reloj = window.setInterval(leerTodo, 5000)
    return () => { activo = false; window.clearInterval(reloj); controlador?.abort() }
  }, [day])

  function loadSaved() {
    setSyncing(true)
    setNotice('')
    fetch(`${API}/api/calendar/reprocess?day=${day}`, { method: 'POST' })
      .then(response => response.ok ? response.json() : Promise.reject(new Error('reprocess')))
      .then((data: DayAgenda & { message?: string | null; coordination?: CoordinationItem[] }) => {
        const visitas = normalizarVisitas(data.visits)
        setAgenda({ date: data.date, visits: visitas })
        setCoordination(Array.isArray(data.coordination) ? data.coordination : [])
        setRevealed(null)
        setSelected(visitas[0] ?? null)
        setNotice(data.message || '')
      })
      .catch(() => setNotice('No se pudo leer el archivo guardado.'))
      .finally(() => setSyncing(false))
  }

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><span className="brand-mark">〈</span><strong>CEMEDIC</strong><span>StudyFlow</span></div>
      <nav>
        {ver('agenda') && <button className={view === 'agenda' ? 'active' : ''} onClick={() => setView('agenda')}><CalendarDays size={18}/> Agenda</button>}
        {ver('recepcion') && <button className={view === 'recepcion' ? 'active' : ''} onClick={() => setView('recepcion')}>Recepción</button>}
        {ver('atencion') && <button className={view === 'atencion' ? 'active' : ''} onClick={() => setView('atencion')}>Atención médica</button>}
        {ver('laboratorio') && <button className={view === 'laboratorio' ? 'active' : ''} onClick={() => setView('laboratorio')}>Laboratorio</button>}
        {ver('coordinacion') && <button className={view === 'coordinacion' ? 'active' : ''} onClick={() => setView('coordinacion')}><Users size={18}/> Coordinación</button>}
        {ver('cuenta') && <button className={view === 'cuenta' ? 'active' : ''} onClick={() => setView('cuenta')} type="button">Mi cuenta</button>}
        {ver('usuarios') && <button className={view === 'usuarios' ? 'active' : ''} onClick={() => setView('usuarios')} type="button">Usuarios</button>}
        {masItems.length > 0 && (
          <span className="mas">
            <button className={masItems.some(item => item.id === view) ? 'active' : ''} type="button" onClick={() => setMasAbierto(abierto => !abierto)}>Más</button>
            {masAbierto && <span className="mas-menu">
              {masItems.map(item => (
                <button key={item.id} type="button" onClick={() => { setView(item.id); setMasAbierto(false) }}>
                  {item.icon === true ? <ShieldCheck size={16} /> : null}
                  {item.icon === 'audit' ? <ClipboardCheck size={16} /> : null}
                  {item.label}
                </button>
              ))}
            </span>}
          </span>
        )}
      </nav>
      <div className="user">
        <span className="avatar">{(sesion?.nombre || 'SF').slice(0, 2).toUpperCase()}</span>
        <span>{sesion?.nombre || 'StudyFlow'}<small>{import.meta.env.VITE_IDENTIDAD === 'sesion' ? 'Sesión activa' : 'Operador local'}</small></span>
        {import.meta.env.VITE_IDENTIDAD === 'sesion' && <button className="secondary" type="button" onClick={async () => { await fetch(`${API}/api/sesion`, { method: 'DELETE' }); window.location.assign('/login') }}>Salir</button>}
      </div>
    </header>

    <main className={view === 'agenda' ? 'medical-view' : 'medical-view hidden-view'}>
      <section className="page-heading">
        <div><p className="eyebrow">AGENDA MÉDICA</p><h1>{formatHeading(day)}</h1><p>La hora de Calendar se omite. Orden operativo editable.</p></div>
        <div className="heading-actions">
          <div className="date-nav">
            <button className="secondary" onClick={() => setDay(current => shiftDate(current, -1))}><ChevronLeft size={17}/> Día anterior</button>
            <button className="secondary" onClick={() => setDay(isoDate(new Date()))}>Hoy</button>
            <input type="date" value={day} onChange={event => setDay(event.target.value)} aria-label="Fecha de la agenda"/>
            <button className="secondary" onClick={() => setDay(current => shiftDate(current, 1))}>Día siguiente <ChevronRight size={17}/></button>
            <button className="secondary" type="button" onClick={() => abrirLista()}>Ver lista de trabajo del día</button>
            <button className="secondary" type="button" onClick={imprimirLote} disabled={diaGuia !== day || !resumenLote || resumenLote.listas === 0}>Imprimir todas las carátulas del día</button>
          </div>
          <button className="secondary" onClick={syncCalendar} disabled={syncing}><RefreshCw size={17}/> {syncing ? 'Sincronizando' : 'Sincronizar'}</button>
          <button className="secondary" onClick={loadSaved} disabled={syncing}>Cargar archivo guardado</button>
        </div>
      </section>
      <p className="sync-notice">Sincronización: {syncStatus}. {lastSync ? `Última: ${new Date(lastSync).toLocaleString('es-AR')}.` : 'Sin sincronización guardada.'}</p>
      {diaGuia === day && resumenLote && <p className="sync-notice">{agenda.visits.length} citas · {resumenLote.listas} carátulas listas{resumenLote.retests > 0 ? ` · ${resumenLote.retests} RETEST en circuito` : ''}{resumenLote.otrasCal > 0 ? ` · ${resumenLote.otrasCal} según Calendar` : ''} · <button type="button" className="linkish" onClick={() => setView('coordinacion')}>{resumenLote.fuera.length} pendiente{resumenLote.fuera.length === 1 ? '' : 's'}</button></p>}
      {diaGuia === day && resumenLote && resumenLote.detalleCal.length > 0 && <p className="sync-notice">{resumenLote.detalleCal.map(item => `${item.nombre} · ${item.id} · ${item.protocolo} · ${item.visita}: Calendar pide ${item.detalle}${item.tipo === 'retest' ? ' · RETEST → Laboratorio (visita no programada)' : ''}.`).join(' ')}</p>}
      {diaGuia === day && resumenLote && resumenLote.fuera.length > 0 && <p className="sync-notice">{resumenLote.fuera.map(cita => `${cita.nombre} · ${cita.id} · ${cita.protocolo} · ${cita.visita}: ${cita.motivo}.`).join(' ')}</p>}
      {notice && <p className="sync-notice">{notice}</p>}
      {syncErrors.map(error => <p key={error} className="sync-notice">{error}</p>)}

      <section className="metrics">
        <div><span className="metric-icon blue"><Users/></span><p>Visitas del día<strong>{jornada.length}</strong></p></div>
      </section>

      <section className="workspace">
        <aside className="visit-list">
          <div className="list-tools"><div className="search"><Search size={17}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Buscar participante o protocolo"/></div><button title="Filtros"><Filter size={18}/></button></div>
          <div className="list-label"><span>{visits.length} visitas</span><small>Orden: médico y protocolo · jornada vinculada en un marco</small></div>
          {!loading && agenda.date === day && day !== '2099-01-01' && jornada.length === 0 && <p className="empty">No hay visitas</p>}
          {!loading && agenda.date === day && jornada.length > 0 && visits.length === 0 && <p className="empty">Ninguna visita coincide con la búsqueda.</p>}
          {(loading || agenda.date !== day) && <p className="empty">Cargando visitas</p>}
          {(day === '2099-01-01' || !loading) && agruparEntradasAgenda(visitasDelDia(day, visits)).map(entrada => {
            if (entrada.tipo === 'jornada') {
              const { marco } = entrada
              const seleccionada = selected && marco.visitas.some(item => item.id === selected.id)
              const pendiente = idExtensionPendiente(marco.inicio)
              return <div key={marco.key} className={`visit-card jornada-marco ${seleccionada ? 'selected' : ''}`} onClick={() => setSelected(marco.cierre)}>
                <span className="visit-main">
                  <strong>{sanitizeMedicalText(marco.cierre.participant_name)}</strong>
                  <b>{marco.cierre.protocol} · Jornada vinculada</b>
                  <small>Cierre W72 · {marco.cierre.participant_id || 'ID sin informar'}</small>
                  <small>Inicio V1 de extensión · {pendiente ? 'ID pendiente' : marco.inicio.participant_id}</small>
                </span>
                <span className="visit-meta">
                  <em>{sanitizeMedicalText(marco.cierre.physician)}</em>
                  <small>{formatCivil(day)}</small>
                  {pendiente && <small className="alerta-opcional-lista">Extensión · ID pendiente</small>}
                </span>
                <ChevronRight size={18}/>
              </div>
            }
            const v = entrada.visit
            const horaRec = horaHorario(horarios, v.id, 'Llegada') || horaLlegada(llegadas, v.participant_name)
            const horaConsulta = horaConsultaInicio(pasos, horarios, v.id)
            const horaConsultaFinLista = horaConsultaFin(horarios, v.id)
            const horaEcg = horaEstado(pasos, horarios, v.id, 'ecg', 'ECG')
            const horaLab = horaEstado(pasos, horarios, v.id, 'laboratorio', 'Laboratorio')
            const horaRegreso = horaEstado(pasos, horarios, v.id, 'regreso', 'Regreso al médico')
            const horaIwrs = horaEstado(pasos, horarios, v.id, 'iwrs', 'IWRS')
            const fciVisita = ordenarProcedimientos(horarios.filter(item => item.cita_id === v.id && esCampoFci(item.procedimiento)))
            const coordLista = coordination.find(item => item.participant_id === v.participant_id && item.visit === v.visit)
            const itemsGuiaLista = itemsDeGuia(v, guiaParaVisita(v, diaGuia === day ? guiasDia : {}))
            const consentLista = fusionarConsentimientos(analizarConsentimientosGuia(itemsGuiaLista), consentimientosDesdeCalendario(v, coordLista))
            const opcionalesLista = opcionalesDesdeGuia(itemsGuiaLista)
            const avisosRepLista = avisosRepeticionCalendario(v, coordLista)
            const avisosCalCrudos = alertasUtiles(v, coordLista)
            const procsCalLista = procedimientosDesdeCalendario(v, coordLista)
            const guiaLista = guiaParaVisita(v, diaGuia === day ? guiasDia : {}, coordLista)
            const desdeEsquemas = Boolean(guiaLista && !guiaLista.motivo && guiaLista.cargado?.etiqueta !== 'calendar' && (guiaLista.procedimientos || []).length > 0)
            const vistaLista = componerVistaOperativa({
              procedimientosEsquemas: desdeEsquemas ? guiaLista?.procedimientos || [] : [],
              procedimientosCalendar: desdeEsquemas ? [] : (guiaLista?.procedimientos?.length ? guiaLista.procedimientos : procsCalLista),
              avisosCalendar: avisosCalCrudos,
              motivoEsquemas: guiaLista?.motivo || '',
            })
            const avisosCalLista = vistaLista.avisos
            const etiquetarCalLista = new Set(vistaLista.avisosEtiquetaCalendar)
            const fciPendiente = consentLista.firmar.some(item => !consentimientoFirmado(horarios, v.id, item.texto))
            const alertaOperativa = fciPendiente || avisosRepLista.length > 0 || avisosCalLista.length > 0 || consentLista.revisar.length > 0
            const excepcionCal = guiaLista?.cargado?.etiqueta === 'calendar' || vistaLista.origen === 'calendar'
            const retestItemsLista = itemsRetestCalendario(v, coordLista)
            const esRetestLista = retestItemsLista.length > 0 || (excepcionCal && visitaSinEsquemaEsperado(textoOperativoVisita(v, coordLista)))
            const identidadLista = identidadCita(v, asignacionesDia)
            const visitaLista = etiquetaVisitaIdentidad(identidadLista)
            return <div key={v.id} className={`visit-card ${selected?.id === v.id ? 'selected' : ''} ${horaRec ? 'llegado' : ''} ${horaLab ? 'lab-ok' : ''} ${horaEcg ? 'ecg-ok' : ''} ${horaIwrs ? 'iwrs-ok' : ''} ${alertaOperativa ? 'fci-alerta' : ''} ${esRetestLista ? 'retest-visita' : ''}`} onClick={() => setSelected(v)}>
            <span className="visit-main" data-medical-list={medicalListText(v)}><strong>{sanitizeMedicalText(v.participant_name)}</strong><b>{identidadLista.protocolo || v.protocol}</b><small>{v.participant_id} · {sanitizeMedicalText(visitaLista || v.operational_type || '').replace(/\s*[—-]\s*pendiente de validar/gi, '')}</small>{identidadLista.referencia ? <small className="ref-calendario-lista">Calendar · {identidadLista.referencia}</small> : null}            {esRetestLista ? <small className="alerta-opcional-lista">RETEST · Laboratorio</small> : null}</span>
            <span className="visit-meta"><em>{sanitizeMedicalText(v.physician)}</em><small>{v.operational_modality || v.modality}</small><small>{formatCivil(day)}</small>{horaRec && <small className="marca-ok">Llegó · {horaRec}</small>}{horaConsulta && <small className="marca-ok">Consulta ini · {horaConsulta}</small>}{horaConsultaFinLista && <small className="marca-ok">Consulta fin · {horaConsultaFinLista}</small>}{horaConsultaFinLista && !horaLab && <small className="marca-ok">Listo para laboratorio</small>}{esRetestLista && <small className="alerta-opcional-lista">Laboratorio · {(retestItemsLista.length ? retestItemsLista : ['RETEST']).join(', ')}</small>}{excepcionCal && !esRetestLista && <small className="alerta-opcional-lista">Según Calendar</small>}{avisosCalLista.map(aviso => <small className={etiquetarCalLista.has(aviso) ? 'alerta-fci aviso-calendar-lista' : 'alerta-fci'} key={aviso}>{etiquetarCalLista.has(aviso) ? <><span className="etiqueta-aviso-calendar">Aviso de Calendar</span> {aviso}</> : aviso}</small>)}{fciPendiente && consentLista.firmar.length === 0 && <small className="alerta-fci">Alerta FCI/CI</small>}{consentLista.firmar.map(item => {
              const pasos = etiquetasPasosConsentimiento(item.texto)
              const horas = pasos.map(paso => horaClaveConsentimiento(horarios, v.id, paso.clave).hora)
              const titulo = tituloConsentimiento(item.texto)
              if (pasos.length >= 2) {
                return <small className={horas.every(Boolean) ? 'marca-ok' : 'alerta-fci'} key={item.texto}>
                  {titulo} · inicio {horas[0] || '—'} · firma {horas[1] || '—'}
                </small>
              }
              const horaCi = horas[0] || horaConsentimiento(horarios, v.id, item.texto)
              return horaCi
                ? <small className="marca-ok" key={item.texto}>{titulo} · {horaCi}</small>
                : <small className="alerta-fci" key={item.texto}>{titulo}</small>
            })}{consentLista.revisar.map(item => <small className="alerta-fci" key={`rev-${item.texto}`}>{item.etiqueta}</small>)}{opcionalesLista.length > 0 && <small className="alerta-opcional-lista">Opcional · {opcionalesLista.length}</small>}{fciVisita.map(item => <small className="marca-ok" key={item.procedimiento}>{item.procedimiento} · {item.hora}</small>)}{horaEcg ? <small className="marca-ok">ECG · {horaEcg}</small> : procsCalLista.includes('ECG') ? <small className="alerta-fci">ECG · según Calendar</small> : null}{horaLab ? <small className="marca-ok">Lab · {horaLab}</small> : procsCalLista.includes('Laboratorio') ? <small className="alerta-fci">Lab · según Calendar</small> : null}{horaRegreso && <small className="marca-ok">Regreso · {horaRegreso}</small>}{horaIwrs && <small className="marca-ok">IWRS · {horaIwrs}</small>}</span><ChevronRight size={18}/>
          </div>
          })}
        </aside>

        <section className="detail">
          {selected && jornada.some(visita => visita.id === selected.id) ? <VisitDetail visit={selected} day={day} asignaciones={asignacionesDia} coordination={coordination} guia={guiaParaVisita(selected, diaGuia === day ? guiasDia : {}, coordination.find(item => item.participant_id === selected.participant_id && item.visit === selected.visit))} pasos={pasos} horarios={horarios} llegadas={llegadas} jornadaVisitas={hermanosJornada(jornada, selected)} guiasDia={diaGuia === day ? guiasDia : {}} onPaso={fila => setPasos(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso)), fila])} onHorario={fila => setHorarios(actual => {
            const sin = actual.filter(item => !(item.cita_id === fila.cita_id && item.procedimiento === fila.procedimiento))
            if (fila.eliminado || !fila.hora) return sin
            return [...sin, fila]
          })} /> : <div className="empty">{loading || agenda.date !== day ? 'Cargando visitas' : jornada.length === 0 ? 'No hay visitas' : 'Seleccioná una visita.'}</div>}
        </section>
      </section>
      {listaAbierta && view === 'agenda' && <section className="lista-agenda">
        <p>
          <button className="secondary" type="button" onClick={() => setListaAbierta(false)}>Volver a la agenda</button>
          <button className="secondary" type="button" onClick={imprimirLista}>Imprimir lista diaria</button>
        </p>
        <HojasLista visitas={visitasAgenda(jornada, coordination, asignacionesDia).map(visita => {
          const cruda = jornada.find(item => item.id === visita.citaId)
          const coord = cruda ? coordination.find(item => item.participant_id === cruda.participant_id && item.visit === cruda.visit) : undefined
          const guia = cruda ? guiaParaVisita(cruda, diaGuia === day ? guiasDia : {}, coord) : (diaGuia === day && visita.citaId ? guiasDia[visita.citaId] : undefined)
          return enriquecerVisitaLista(visita, cruda, guia, coord)
        })} procedimientos={procedimientosDia} fecha={formatCivil(day)} />
        <section className="lista-auditoria">
          <h2>Auditoría de la vinculación</h2>
          {visitasAgenda(jornada, coordination, asignacionesDia).map(visita => {
            const cruda = jornada.find(item => item.id === visita.citaId)
            const coord = cruda ? coordination.find(item => item.participant_id === cruda.participant_id && item.visit === cruda.visit) : undefined
            const guia = cruda ? guiaParaVisita(cruda, diaGuia === day ? guiasDia : {}, coord) : (diaGuia === day && visita.citaId ? guiasDia[visita.citaId] : undefined)
            const seccion = guia?.cargado?.seccion || guia?.motivo || guia?.auditoria || visita.auditoria || 'Sin respuesta de la guía.'
            return <p key={visita.citaId || `${visita.protocolo}|${visita.visita}`}>{visita.protocolo} · {visita.visita}: {seccion}</p>
          })}
        </section>
      </section>}
    </main>
    <section className={view === 'coordinacion' ? 'coordination' : 'coordination hidden-view'}>
      <div className="page-heading">
        <div><p className="eyebrow">COORDINACIÓN</p><h1>{formatHeading(day)}</h1><p>Pendientes del día y logística interna. La carátula médica no se imprime desde aquí.</p></div>
        <div className="heading-actions coord-heading-actions">
          <div className="date-nav">
            <button className="secondary" onClick={() => setDay(current => shiftDate(current, -1))}><ChevronLeft size={17}/> Día anterior</button>
            <button className="secondary" onClick={() => setDay(isoDate(new Date()))}>Hoy</button>
            <input type="date" value={day} onChange={event => setDay(event.target.value)} aria-label="Fecha de la agenda"/>
            <button className="secondary" onClick={() => setDay(current => shiftDate(current, 1))}>Día siguiente <ChevronRight size={17}/></button>
          </div>
          <div className="coord-uso-diario">
            <button className="primary" type="button" onClick={() => abrirLista()}>Ver lista de trabajo</button>
            <button className="secondary" type="button" onClick={imprimirLista}><Printer size={17}/> Imprimir lista diaria</button>
          </div>
        </div>
      </div>
      <p className="sc-banner">Uso interno confidencial</p>
      {listaAbierta && <section className="lista-agenda">
        <p>
          <button className="secondary" type="button" onClick={() => setListaAbierta(false)}>Volver a coordinación</button>
          <button className="secondary" type="button" onClick={imprimirLista}>Imprimir lista diaria</button>
        </p>
        <HojasLista visitas={visitasAgenda(jornada, coordination, asignacionesDia).map(visita => {
          const cruda = jornada.find(item => item.id === visita.citaId)
          const coord = cruda ? coordination.find(item => item.participant_id === cruda.participant_id && item.visit === cruda.visit) : undefined
          const guia = cruda ? guiaParaVisita(cruda, diaGuia === day ? guiasDia : {}, coord) : (diaGuia === day && visita.citaId ? guiasDia[visita.citaId] : undefined)
          return enriquecerVisitaLista(visita, cruda, guia, coord)
        })} procedimientos={procedimientosDia} fecha={formatCivil(day)} />
      </section>}
      <CoberturaDrive
        filas={cobertura}
        estado={coberturaEstado}
        onActualizar={() => setGuiaRevision(valor => valor + 1)}
        onUltimoRecurso={fila => {
          const pacientes = comoLista<CoberturaPaciente>(fila.pacientes)
          const match = jornada.find(visita => {
            if (visita.participant_id && pacientes.some(p => p.id && p.id === visita.participant_id)) return true
            const identidad = identidadCita(visita, asignacionesDia)
            const mismoProtocolo = (identidad.protocolo || visita.protocol || '').localeCompare(fila.protocolo, 'es', { sensitivity: 'base' }) === 0
            if (!mismoProtocolo) return false
            const visitaFila = (fila.visita || '').toLocaleLowerCase('es')
            const visitaCita = etiquetaVisitaIdentidad(identidad).toLocaleLowerCase('es')
            const visitaRaw = (visita.visit || '').toLocaleLowerCase('es')
            return visitaCita === visitaFila
              || visitaRaw === visitaFila
              || visitaCita.includes(visitaFila)
              || visitaFila.includes(visitaRaw)
              || (pacientes.some(p => p.nombre && sanitizeMedicalText(visita.participant_name || '').localeCompare(p.nombre, 'es', { sensitivity: 'base' }) === 0)
                && (visitaCita.includes(visitaFila.replace(/^v/, '')) || visitaFila.includes(visitaRaw.replace(/^v/, ''))))
          })
          if (match) {
            setAbrirCoordVisita(match.id)
            document.getElementById('pasos-citas-coord')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
          }
        }}
      />
      <ExcepcionesCita visitas={jornada} fecha={day} asignaciones={asignacionesDia} onCambio={() => abrirLista()} />
      <VisitasAVerificar visitas={jornada} />
      <JornadasExtension visitas={jornada} fecha={day} onCambio={() => {
        fetch(`${API}/api/agenda?day=${day}`).then(r => r.json()).then(applyAgenda).catch(() => undefined)
        setGuiaRevision(valor => valor + 1)
      }} />
      <AsignarProtocolo visitas={jornada} fecha={day} asignaciones={asignacionesDia} onCambio={filas => { setAsignacionesDia(filas); setGuiaRevision(valor => valor + 1) }} />
      <AgendarCalendar fecha={day} onCambio={() => {
        fetch(`${API}/api/agenda?day=${day}`).then(r => r.json()).then(applyAgenda).catch(() => undefined)
        setGuiaRevision(valor => valor + 1)
      }} onIrMiCuenta={() => setView('cuenta')} />
      <h2>Logística del día</h2>
      <h2 id="pasos-citas-coord">Pasos de las citas</h2>
      <PasosCoordinacion
        day={day}
        visitas={visitasDelDia(day, jornada)}
        llegadas={llegadas}
        pasos={pasos}
        horarios={horarios}
        guias={diaGuia === day ? guiasDia : {}}
        abrirVisitaId={abrirCoordVisita}
        onAbrirVisitaConsumida={() => setAbrirCoordVisita(null)}
        onAgendaCambio={(fecha) => {
          fetch(`${API}/api/agenda?day=${fecha || day}`).then(r => r.json()).then(applyAgenda).catch(() => undefined)
          if (fecha && fecha !== day) setDay(fecha)
          setGuiaRevision(valor => valor + 1)
        }}
        onPaso={fila => setPasos(actual => {
          const sin = actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso))
          if (fila.eliminado || !fila.hora) return sin
          return [...sin, fila]
        })}
        onHorario={fila => setHorarios(actual => {
          const aliases = fila.procedimiento === IWRS_HORARIO || fila.procedimiento === 'IWRS' ? [IWRS_HORARIO, 'IWRS'] : [fila.procedimiento]
          const sin = actual.filter(item => !(item.cita_id === fila.cita_id && aliases.includes(item.procedimiento)))
          if (fila.eliminado || !fila.hora) return sin
          return [...sin, { ...fila, procedimiento: fila.procedimiento === 'IWRS' ? IWRS_HORARIO : fila.procedimiento }]
        })}
      />
      {coordination.length === 0 && <p className="empty">No hay datos de logística para este día. Sincronizá la agenda para cargarlos.</p>}
      {coordination.length > 0 && <table className="sc-table"><thead><tr><th>Participante</th><th>Llegada</th><th>Estudio</th><th>Visita o actividad</th><th>Teléfono</th><th>Domicilio</th><th>REMIS</th><th>Modalidad</th><th>Médico</th><th>Logística</th><th>Contacto</th><th>Screening</th></tr></thead>
        <tbody>{coordination.map((item, index) => {
          const rowId = `${item.participant_id}-${index}`
          return <tr key={rowId}><td><strong>{item.participant_name}</strong><small>{item.participant_id}</small></td><td>{avisoLlegada(llegadas, item.participant_name) || 'Sin llegada'}</td><td>{item.protocol}</td><td>{item.visit}</td><td>{revealed === rowId ? (item.phone || 'No informado') : maskPhone(item.phone)} <button type="button" className="secondary" onClick={() => setRevealed(current => current === rowId ? null : rowId)}>{revealed === rowId ? 'Ocultar' : 'Mostrar'}</button></td><td>{item.address || 'No informado'}</td><td>{remisLabel(item.remis)}</td><td>{item.operational_modality}</td><td>{item.physician}</td><td>{item.logistics_notes || 'Sin observaciones'}</td><td>{item.contact_status}</td><td>{item.screening || '—'}</td></tr>
        })}</tbody></table>}
    </section>
    {(view === 'recepcion' || view === 'laboratorio' || view === 'atencion' || view === 'coordinacion') && (
      <PanelAvisosCircuito
        avisos={avisosCircuito.filter(aviso => {
          if (view === 'laboratorio') return aviso.destinatario === 'laboratorio' || aviso.accion === 'consulta_fin' || aviso.accion === 'llegada'
          if (view === 'atencion') return aviso.destinatario === 'medico'
          if (view === 'coordinacion') return aviso.destinatario === 'coordinacion'
          if (view === 'recepcion') return aviso.accion === 'llegada'
          return true
        })}
      />
    )}
    {view === 'recepcion' && <Recepcion day={day} visitas={visitasDelDia(day, jornada)} llegadas={llegadas} coordination={coordination} guias={diaGuia === day ? guiasDia : {}} onMarcada={fila => setLlegadas(actual => [...actual.filter(item => item.paciente !== fila.paciente), fila])} onDeshecha={paciente => setLlegadas(actual => actual.filter(item => item.paciente !== paciente))} />}
    {view === 'laboratorio' && <PasosVista titulo="LABORATORIO" paso="laboratorio" accion="Laboratorio realizado" day={day} visitas={visitasDelDia(day, jornada)} pasos={pasos} llegadas={llegadas} horarios={horarios} guias={diaGuia === day ? guiasDia : {}} coordination={coordination} onMarcado={fila => setPasos(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso)), fila])} onDesmarcado={(citaId, pasoClave, etiqueta) => { setPasos(actual => actual.filter(item => !(item.cita_id === citaId && item.paso === pasoClave))); setHorarios(actual => actual.filter(item => !(item.cita_id === citaId && (item.procedimiento === etiqueta || item.procedimiento === 'Laboratorio' || item.procedimiento === 'Laboratorio realizado')))) }} />}
    {view === 'atencion' && <AtencionMedica
      day={day}
      visitas={citasVisibles(visitasDelDia(day, jornada))}
      medicos={medicos}
      medicoElegido={medicoElegido}
      onMedico={setMedicoElegido}
      cubriendo={Boolean(medicoElegido && medicoElegido !== sesion?.nombre)}
      pasos={pasos}
      horarios={horarios}
      onPaso={fila => setPasos(actual => {
        const sin = actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso))
        if (fila.eliminado || !fila.hora) return sin
        return [...sin, fila]
      })}
      onHorario={fila => setHorarios(actual => {
        const sin = actual.filter(item => !(item.cita_id === fila.cita_id && item.procedimiento === fila.procedimiento))
        if (fila.eliminado || !fila.hora) return sin
        return [...sin, fila]
      })}
      identidadDe={visita => identidadCita(visita, asignacionesDia)}
      guiaDe={visita => guiaParaVisita(visita, diaGuia === day ? guiasDia : {}, coordination.find(item => item.participant_id === visita.participant_id && item.visit === visita.visit))}
      consentimientosDe={(visita, guia) => fusionarConsentimientos(
        analizarConsentimientosGuia(itemsDeGuia(visita, guia)),
        consentimientosDesdeCalendario(visita, coordination.find(item => item.participant_id === visita.participant_id && item.visit === visita.visit)),
      )}
      pasosConsentimiento={etiquetasPasosConsentimiento}
      etiquetaConsentimiento={texto => tituloConsentimiento(texto)}
      consentimientoFirmado={(citaId, nombre) => consentimientoFirmado(horarios, citaId, nombre)}
      horaClave={(citaId, clave) => horaClaveConsentimiento(horarios, citaId, clave).hora}
      horaLlegada={visita => horaHorario(horarios, visita.id, 'Llegada') || horaLlegada(llegadas, visita.participant_name) || horaLlegada(llegadas, sanitizeMedicalText(visita.participant_name || ''))}
      horaConsultaInicio={(citaId) => horaConsultaInicio(pasos, horarios, citaId)}
      horaConsultaFin={(citaId) => horaConsultaFin(horarios, citaId)}
      horaRegreso={(citaId) => horaEstado(pasos, horarios, citaId, 'regreso', 'Regreso al médico')}
      clavesConsulta={{ inicio: CONSULTA_INICIO, fin: CONSULTA_FIN }}
    />}
    {view === 'clinica' && <Clinica />}
    {view === 'estadisticas' && <Estadisticas />}
    {view === 'auditoria' && <AuditoriaHub tabInicial="clinica" />}
    {view === 'auditoria_clinica' && <AuditoriaHub tabInicial="clinica" />}
    {view === 'ficticios' && <RevisionFicticia />}
    {view === 'caratulas' && <Caratulas />}
    {view === 'cuenta' && <MiCuenta forzar={Boolean(sesion?.requiere_mi_cuenta_google)} />}
    {view === 'usuarios' && ver('usuarios') && <UsuariosAdmin />}
    <div className="lote-caratulas">
      {(diaGuia === day ? lote : []).map((hoja, indice) => <article className="cover-sheet draft-sheet caratula-operativa" key={`${hoja.protocolo}-${hoja.visita}-${indice}`}>
        <p className="marca-caratula"><span className="page-no">Página {indice + 1} de {lote.length}</span></p>
        <header><p>CEMEDIC · {hoja.visita}</p><EncabezadoParticipante nombre={hoja.nombre} id={hoja.id} /></header>
        <dl className="draft-id">
          <div><dt>Protocolo</dt><dd>{hoja.protocolo}</dd></div>
          <div><dt>Visita</dt><dd>{hoja.visita}</dd></div>
          <div><dt>Fecha</dt><dd>{formatCivil(day)}</dd></div>
          <div><dt>Médico</dt><dd>{hoja.medico || ' '}</dd></div>
        </dl>
        {hoja.avisos.length > 0 && <div className="avisos-calendario-visita">
          {hoja.avisos.map(aviso => {
            const etiquetar = hoja.avisosEtiquetaCalendar.includes(aviso)
            return <p className={etiquetar ? 'alerta-fci-banner aviso-calendar' : 'alerta-fci-banner'} key={aviso}>
              {etiquetar ? <span className="etiqueta-aviso-calendar">Aviso de Calendar</span> : null}
              {etiquetar ? ' ' : null}{aviso}
            </p>
          })}
        </div>}
        {hoja.origen === 'calendar' ? <p className="sync-notice">Según Calendar · sin esquema en ESQUEMAS</p> : null}
        <ol className="procedimientos">{hoja.procedimientos.map(nombre => (
          <li key={nombre} className={hoja.enfatizados.includes(nombre) ? 'proc-enfatizado' : undefined}>
            <span className="box" />{nombre}
          </li>
        ))}</ol>
        <section className="notas-operativas"><h3>Notas operativas</h3><span /><span /><span /></section>
      </article>)}
    </div>
  </div>
}

function clavePaciente(nombre: string) {
  return sanitizeMedicalText(nombre).trim().toLocaleLowerCase('es')
}

function avisoLlegada(llegadas: LlegadaDia[], nombre: string) {
  return llegadas.find(item => item.paciente === clavePaciente(nombre))?.aviso || ''
}

function horaLlegada(llegadas: LlegadaDia[], nombre: string) {
  const clave = clavePaciente(nombre)
  if (!clave) return ''
  const directa = llegadas.find(item => item.paciente === clave)
  if (directa?.hora) return directa.hora
  return llegadas.find(item => clavePaciente(item.nombre) === clave || clave.includes(item.paciente) || item.paciente.includes(clave))?.hora || ''
}

function horaPaso(pasos: PasoDia[], citaId: string, paso: string) {
  return pasos.find(item => item.cita_id === citaId && item.paso === paso)?.hora || ''
}

function horaHorario(horarios: HorarioDia[], citaId: string, procedimiento: string) {
  return horarios.find(item => item.cita_id === citaId && item.procedimiento === procedimiento)?.hora || ''
}

const IWRS_HORARIO = 'Contacto con IWRS'
const IWRS_ALIAS = [IWRS_HORARIO, 'IWRS'] as const

function filaHorarioIwrs(horarios: HorarioDia[], citaId: string) {
  for (const nombre of IWRS_ALIAS) {
    const fila = horarios.find(item => item.cita_id === citaId && item.procedimiento === nombre)
    if (fila?.hora) return fila
  }
  return undefined
}

function horaHorarioIwrs(horarios: HorarioDia[], citaId: string) {
  return filaHorarioIwrs(horarios, citaId)?.hora || ''
}

function origenHorarioIwrs(horarios: HorarioDia[], citaId: string) {
  const origen = filaHorarioIwrs(horarios, citaId)?.origen
  return origen == null || origen === '' ? null : origen
}

/** Paso IWRS pendiente pero con hora manual (o legado) conservada. */
function iwrsHoraManualPendiente(pasos: PasoDia[], horarios: HorarioDia[], citaId: string) {
  if (horaPaso(pasos, citaId, 'iwrs')) return false
  const hora = horaHorarioIwrs(horarios, citaId)
  if (!hora) return false
  const origen = origenHorarioIwrs(horarios, citaId)
  return origen !== 'paso'
}

function horaEstado(pasos: PasoDia[], horarios: HorarioDia[], citaId: string, paso: string, etiqueta: string) {
  if (paso === 'iwrs') {
    return horaHorarioIwrs(horarios, citaId) || horaPaso(pasos, citaId, 'iwrs')
  }
  const alias = paso === 'laboratorio'
    ? [etiqueta, 'Laboratorio', 'Laboratorio realizado']
    : paso === 'ecg'
      ? [etiqueta, 'ECG', 'ECG realizado']
      : [etiqueta]
  return alias.map(nombre => horaHorario(horarios, citaId, nombre)).find(Boolean) || horaPaso(pasos, citaId, paso)
}

const CONSULTA_INICIO = 'Inicio de atención médica'
const CONSULTA_FIN = 'Fin de atención médica'
const CONSULTA_INICIO_LEGACY = ['Consulta inicial · inicio', 'Consulta inicial']
const CONSULTA_FIN_LEGACY = ['Consulta inicial · fin']
const PACIENTE_AUSENTE = 'Paciente ausente'

function horaConsultaInicio(pasos: PasoDia[], horarios: HorarioDia[], citaId: string) {
  return horaHorario(horarios, citaId, CONSULTA_INICIO)
    || CONSULTA_INICIO_LEGACY.map(clave => horaHorario(horarios, citaId, clave)).find(Boolean)
    || horaPaso(pasos, citaId, 'consulta')
}

function horaConsultaFin(horarios: HorarioDia[], citaId: string) {
  return horaHorario(horarios, citaId, CONSULTA_FIN)
    || CONSULTA_FIN_LEGACY.map(clave => horaHorario(horarios, citaId, clave)).find(Boolean)
    || ''
}

function listoParaLaboratorio(horarios: HorarioDia[], citaId: string) {
  return Boolean(horaConsultaFin(horarios, citaId))
}

const CAMPOS_ESTADO_HORA = [
  { clave: 'Llegada', paso: '' },
  { clave: 'Consulta inicial', paso: 'consulta' },
  { clave: 'ECG', paso: 'ecg' },
  { clave: 'Laboratorio', paso: 'laboratorio' },
  { clave: 'Regreso al médico', paso: 'regreso' },
  { clave: 'IWRS', paso: 'iwrs' },
] as const

const CAMPOS_ANTES_FCI = ['Llegada', 'Consulta inicial'] as const
const CAMPOS_DESPUES_FCI = ['ECG', 'Laboratorio', 'Regreso al médico', 'IWRS'] as const

function nombreFci(base: 'FCI Inicio' | 'FCI Firma', indice: number) {
  return indice <= 1 ? base : `${base} ${indice}`
}

function esCampoFci(nombre: string) {
  return /^FCI (Inicio|Firma)(?:\s+\d+)?$/i.test(nombre)
}

function pesoProcedimiento(nombre: string) {
  const n = nombre.trim()
  if (/^Llegada$/i.test(n) || /^Recepción del paciente$/i.test(n)) return 10
  if (/^Inicio de atención médica$/i.test(n) || /^Consulta inicial$/i.test(n) || /^Consulta inicial · inicio$/i.test(n)) return 20
  if (/^Fin de atención médica$/i.test(n) || /^Consulta inicial · fin$/i.test(n)) return 21
  const fciInicio = n.match(/^FCI Inicio(?:\s+(\d+))?$/i) || n.match(/Inicio de consentimiento/i)
  if (fciInicio && /inicio/i.test(n)) return 30
  const fciFirma = n.match(/^FCI Firma(?:\s+(\d+))?$/i) || n.match(/Firma del consentimiento/i)
  if (fciFirma && /firma/i.test(n)) return 31
  if (/^PA y FC/i.test(n)) return 40
  if (/^ECG/i.test(n)) return 100
  if (/^Laboratorio/i.test(n)) return 110
  if (/^Regreso al médico$/i.test(n)) return 120
  if (/^IWRS$/i.test(n) || /^Contacto con IWRS$/i.test(n)) return 130
  if (/Dispensación de IP|Aplicación de IP|Medicación/i.test(n)) return 140
  return 900
}

function ordenarProcedimientos<T extends { procedimiento: string }>(items: T[]) {
  return [...items].sort((a, b) => pesoProcedimiento(a.procedimiento) - pesoProcedimiento(b.procedimiento) || a.procedimiento.localeCompare(b.procedimiento, 'es'))
}

function maxParFciEn(horarios: { cita_id: string; procedimiento: string }[], citaIds?: Set<string> | string[]) {
  const ids = citaIds ? (citaIds instanceof Set ? citaIds : new Set(citaIds)) : null
  let max = 0
  for (const item of horarios) {
    if (ids && !ids.has(item.cita_id)) continue
    const match = item.procedimiento.match(/^FCI (?:Inicio|Firma)(?:\s+(\d+))?$/i)
    if (!match) continue
    max = Math.max(max, Number(match[1] || 1))
  }
  return max
}

function etiquetasFciHasta(pares: number) {
  const out: string[] = []
  for (let n = 1; n <= Math.max(1, pares); n += 1) {
    out.push(nombreFci('FCI Inicio', n))
    out.push(nombreFci('FCI Firma', n))
  }
  return out
}

const GUIA_FICTICIA: Record<string, string[]> = {
  'f-1': ['Extracción', 'Signos vitales x3'],
  'f-2': ['Extracción', 'Signos vitales x3', 'Dispensación'],
}

function citaDelMedico(physician: string, nombre: string) {
  const buscado = nombre.trim().toLocaleLowerCase('es')
  if (!buscado) return false
  return physician.split('·').map(parte => parte.trim().toLocaleLowerCase('es')).includes(buscado)
}

function visitaFicticia(day: string, id: string, nombre: string, visita: string, medico: string, modalidad: Visit['modality'] = 'Presencial'): Visit {
  return { id, date: day, protocol: 'FICTICIO', participant_id: 'FICTICIO', participant_name: nombre, visit: visita, physician: medico, modality: modalidad, status: 'No lista para imprimir', window_status: '', calendar_source: '', procedures: [], alerts: [] }
}

function visitasDelDia(day: string, visits: Visit[]) {
  if (day !== '2099-01-01') return visits
  return [
    visitaFicticia(day, 'f-1', 'PEREZ ANA', 'V1', 'Pablo Puleio'),
    visitaFicticia(day, 'f-2', 'PEREZ ANA', 'V2', 'Pablo Puleio · Olga Páez'),
    visitaFicticia(day, 'f-3', 'GOMEZ LUIS', 'V1', '', 'Telefónica'),
    visitaFicticia(day, 'f-fci', 'PRUEBA FIRMAR FCI', 'V1', 'Pablo Puleio'),
    visitaFicticia(day, 'f-reconsent', 'PRUEBA RECONSENTIR', 'V1', 'Pablo Puleio'),
  ]
}

function Recepcion({ day, visitas, llegadas, coordination = [], guias = {}, onMarcada, onDeshecha }: { day: string; visitas: Visit[]; llegadas: LlegadaDia[]; coordination?: CoordinationItem[]; guias?: Record<string, GuiaAplicada>; onMarcada: (fila: LlegadaDia) => void; onDeshecha: (paciente: string) => void }) {
  const grupos = new Map<string, Visit[]>()
  for (const visita of visitas) {
    if (esVisitaTelefonica(visita, coordination)) continue
    const clave = clavePaciente(visita.participant_name)
    grupos.set(clave, [...(grupos.get(clave) || []), visita])
  }
  const orden = [...grupos.entries()].sort((a, b) => (a[1][0].participant_name || '').localeCompare(b[1][0].participant_name || '', 'es'))
  const llegaron = orden.filter(([clave]) => llegadas.some(item => item.paciente === clave)).length
  const pendientes = orden.length - llegaron
  async function marcar(clave: string, nombre: string, citas: Visit[]) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({
        fecha: day,
        paciente: clave,
        nombre,
        citas: citas.map(cita => ({ cita_id: cita.id, protocolo: cita.protocol, visita: cita.visit })),
      }),
    })
    if (respuesta.ok) onMarcada(await respuesta.json())
  }
  async function deshacer(clave: string, nombre: string) {
    if (!window.confirm(`¿Deshacer la llegada de ${nombre}? Se quita en todas sus citas de este día.`)) return
    const respuesta = await fetch(`${API}/api/clinical/llegadas/deshacer`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ fecha: day, paciente: clave }) })
    if (respuesta.ok) onDeshecha(clave)
  }
  return <section className="clinical puesto-vista puesto-recepcion">
    <header className="puesto-cabecera">
      <div>
        <p className="eyebrow">RECEPCIÓN</p>
        <h1>{formatHeading(day)}</h1>
        <p className="field-note">Una llegada por paciente y día. No indica que un procedimiento ya se realizó.</p>
      </div>
      {orden.length > 0 && <div className="puesto-resumen" aria-label="Resumen de recepción">
        <span className="puesto-chip pendiente"><strong>{pendientes}</strong> sin llegada</span>
        <span className="puesto-chip listo"><strong>{llegaron}</strong> llegaron</span>
      </div>}
    </header>
    {orden.length === 0 && <p className="empty">No hay pacientes para esta fecha.</p>}
    <div className="puesto-lista">{orden.map(([clave, citas]) => {
      const fila = llegadas.find(item => item.paciente === clave)
      const aviso = fila?.aviso
      const nombre = sanitizeMedicalText(citas[0].participant_name)
      const pacienteId = (citas[0].participant_id || '').trim() || 'sin ID'
      const protocolos = [...new Set(citas.map(cita => cita.protocol).filter(Boolean))]
      const etiquetas = citas.map(cita => etiquetaVisitaIdentidad(identidadCita(cita, []))).filter(Boolean)
      const retestItems = [...new Set(citas.flatMap(cita => {
        const coord = coordination.find(item => item.participant_id === cita.participant_id && item.visit === cita.visit)
        return itemsRetestCalendario(cita, coord)
      }))]
      const esRetest = retestItems.length > 0
      const citasNoV1 = citas.filter(cita => !esVisitaUno(cita.visit || ''))
      const labsNoV1 = [...new Set(citasNoV1.flatMap(cita => {
        const coord = coordination.find(item => item.participant_id === cita.participant_id && item.visit === cita.visit)
        const guia = guiaParaVisita(cita, guias, coord)
        const porEsquema = corresponde(nombresDeGuia(cita, guia), 'laboratorio')
        const porCalendario = correspondeCalendario(cita, 'laboratorio', coord)
        const porRetest = itemsRetestCalendario(cita, coord).some(item => /lab|orina|sangre|extracci/i.test(item))
        if (!(porEsquema || porCalendario || porRetest)) return []
        return [`${cita.visit || 'visita'} · Laboratorio`]
      }))]
      const mostrarLab = citasNoV1.length > 0 && labsNoV1.length > 0
      return <article className={`puesto-card ${fila ? 'hecho' : 'pendiente'}${esRetest ? ' con-retest' : ''}`} key={clave}>
        <div className="puesto-card-top">
          <div className="puesto-identidad">
            <strong>{nombre}</strong>
            <p>{pacienteId} · {protocolos.join(' · ')}</p>
            {etiquetas.length > 0 && <div className="recepcion-visitas" aria-label="Visitas del paciente">
              {etiquetas.map((etiqueta, indice) => <span className="recepcion-visita" key={`${etiqueta}|${indice}`}>{etiqueta}</span>)}
            </div>}
            {mostrarLab && <p className="recepcion-lab">Laboratorio · {labsNoV1.join(' · ')}</p>}
            {esRetest && <div className="retest-detalle">
              <p className="retest-titulo">RETEST · Laboratorio · visita no programada</p>
              <div className="retest-chips">{retestItems.map(item => <span className="retest-chip" key={item}>{item}</span>)}</div>
            </div>}
          </div>
          <div className="puesto-estado">
            {esRetest ? <span className="puesto-pill retest">Laboratorio</span> : null}
            {mostrarLab && !esRetest ? <span className="puesto-pill lab">Laboratorio</span> : null}
            {aviso
              ? <span className="puesto-pill llegada">{aviso}</span>
              : <span className="puesto-pill espera">Sin llegada</span>}
          </div>
        </div>
        <div className="puesto-card-accion">
          {aviso
            ? <div className="recepcion-hecha">
                <p className="puesto-aviso recepcion"><span className="puesto-aviso-marca" aria-hidden="true" />{aviso}</p>
                <button type="button" className="secondary recepcion-deshacer" onClick={() => void deshacer(clave, nombre)}>Deshacer recibido</button>
              </div>
            : <button type="button" className="puesto-boton recepcion azul" onClick={() => void marcar(clave, nombre, citas)}>Paciente recibido{esRetest ? ' · RETEST' : ''}</button>}
        </div>
      </article>
    })}</div>
  </section>
}

function PanelAvisosCircuito({ avisos, titulo = 'Avisos del circuito' }: { avisos: AvisoCircuitoItem[]; titulo?: string }) {
  if (!avisos.length) return null
  return <section className="panel-avisos-circuito" aria-label={titulo}>
    <h3>{titulo}</h3>
    <ul>
      {avisos.slice(0, 12).map(aviso => (
        <li key={aviso.id}>
          <strong>{aviso.texto}</strong>
          <span>{sanitizeMedicalText(aviso.nombre) || aviso.paciente}{aviso.protocolo ? ` · ${aviso.protocolo}` : ''}{aviso.visita ? ` · ${aviso.visita}` : ''}</span>
        </li>
      ))}
    </ul>
  </section>
}

function filasProcedimientosCircuito(visit: Visit, day: string, pasos: PasoDia[], horarios: HorarioDia[], llegadas: LlegadaDia[], guia?: GuiaAplicada) {
  const nombres = nombresDeGuia(visit, guia)
  const pide = (paso: string) => corresponde(nombres, paso) || correspondeCalendario(visit, paso)
  const filas: { procedimiento: string; hora: string }[] = []
  const llegada = horaHorario(horarios, visit.id, 'Recepción del paciente') || horaHorario(horarios, visit.id, 'Llegada') || horaLlegada(llegadas, visit.participant_name)
  filas.push({ procedimiento: 'Recepción del paciente', hora: llegada })
  filas.push({ procedimiento: 'Inicio de atención médica', hora: horaConsultaInicio(pasos, horarios, visit.id) })
  const consent = analizarConsentimientosGuia(itemsDeGuia(visit, guia)).firmar
  for (const item of consent) {
    const pasos = etiquetasPasosConsentimiento(item.texto)
    const titulo = tituloConsentimiento(item.texto)
    if (pasos.length >= 2) {
      filas.push({ procedimiento: `${titulo} · inicio`, hora: horaClaveConsentimiento(horarios, visit.id, pasos[0].clave).hora })
      filas.push({ procedimiento: `${titulo} · firma`, hora: horaClaveConsentimiento(horarios, visit.id, pasos[1].clave).hora })
    } else {
      const clave = pasos[0]?.clave || item.texto
      filas.push({ procedimiento: titulo, hora: horaClaveConsentimiento(horarios, visit.id, clave).hora || horaConsentimiento(horarios, visit.id, item.texto) })
    }
  }
  if (pide('ecg') || horaEstado(pasos, horarios, visit.id, 'ecg', 'ECG')) {
    // Solo fila de lectura/impresión; el registro operativo vive en Atención médica.
    filas.push({ procedimiento: 'ECG realizado', hora: horaEstado(pasos, horarios, visit.id, 'ecg', 'ECG') })
  }
  filas.push({ procedimiento: 'Fin de atención médica', hora: horaConsultaFin(horarios, visit.id) })
  if (pide('laboratorio') || horaEstado(pasos, horarios, visit.id, 'laboratorio', 'Laboratorio') || itemsRetestCalendario(visit).length) {
    filas.push({ procedimiento: 'Laboratorio realizado', hora: horaEstado(pasos, horarios, visit.id, 'laboratorio', 'Laboratorio') })
  }
  if (pide('iwrs') || horaEstado(pasos, horarios, visit.id, 'iwrs', 'IWRS')) {
    filas.push({ procedimiento: 'Contacto con IWRS', hora: horaEstado(pasos, horarios, visit.id, 'iwrs', 'IWRS') })
  }
  if (pide('dispensada') || horaPaso(pasos, visit.id, 'dispensada')) {
    filas.push({ procedimiento: 'Dispensación de IP', hora: horaPaso(pasos, visit.id, 'dispensada') })
  }
  if (pide('aplicada') || horaPaso(pasos, visit.id, 'aplicada')) {
    filas.push({ procedimiento: 'Aplicación de IP', hora: horaPaso(pasos, visit.id, 'aplicada') })
  }
  void day
  return filas
}

function ProcedimientosConHorario({ visit, day, pasos, horarios, llegadas, guia }: { visit: Visit; day: string; pasos: PasoDia[]; horarios: HorarioDia[]; llegadas: LlegadaDia[]; guia?: GuiaAplicada }) {
  const filas = filasProcedimientosCircuito(visit, day, pasos, horarios, llegadas, guia)
  const identidad = { protocolo: visit.protocol, visita: visit.visit, id: visit.participant_id }
  function imprimir() {
    document.body.classList.add('print-procedimientos-horario')
    window.print()
    document.body.classList.remove('print-procedimientos-horario')
  }
  return <section className="procedimientos-horario" aria-label="Procedimientos con horario">
    <div className="procedimientos-horario-cab">
      <h3>Procedimientos con horario</h3>
      <button type="button" className="secondary" onClick={imprimir}>Imprimir procedimientos</button>
    </div>
    <div className="procedimientos-horario-hoja">
      <header className="procedimientos-horario-meta">
        <p><strong>Fecha</strong> {formatCivil(day)}</p>
        <p><strong>Protocolo</strong> {identidad.protocolo}</p>
        <p><strong>Visita</strong> {identidad.visita}</p>
        <p><strong>ID</strong> {identidad.id || '—'}</p>
      </header>
      <table className="tabla-procedimientos-horario">
        <thead><tr><th>Procedimiento</th><th>Hora</th></tr></thead>
        <tbody>
          {filas.map(fila => (
            <tr key={fila.procedimiento}>
              <td>{fila.procedimiento}</td>
              <td>{fila.hora || ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  </section>
}

function avisoPaso(pasos: PasoDia[], citaId: string, paso: string) {
  const fila = pasos.find(item => item.cita_id === citaId && item.paso === paso)
  return fila ? `${fila.aviso} · usuario ${fila.usuario_id}` : ''
}

function PasosVista({ titulo, paso, accion, day, visitas, pasos, llegadas = [], horarios = [], guias = {}, coordination = [], onMarcado, onDesmarcado }: { titulo: string; paso: string; accion: string; day: string; visitas: Visit[]; pasos: PasoDia[]; llegadas?: LlegadaDia[]; horarios?: HorarioDia[]; guias?: Record<string, GuiaAplicada>; coordination?: CoordinationItem[]; onMarcado: (fila: PasoDia) => void; onDesmarcado: (citaId: string, paso: string, etiqueta: string) => void }) {
  const etiquetaPaso = paso === 'ecg' ? 'ECG realizado' : paso === 'laboratorio' ? 'Laboratorio realizado' : paso
  const tono = paso === 'ecg' ? 'ecg verde' : 'lab verde'
  const orden = [...visitas]
    .filter(visita => {
      const marca = pasos.find(item => item.cita_id === visita.id && item.paso === paso)
      const coord = coordination.find(item => item.participant_id === visita.participant_id && item.visit === visita.visit)
      if (marca || horaHorario(horarios, visita.id, etiquetaPaso)) return true
      if (corresponde(nombresDeGuia(visita, guiaParaVisita(visita, guias, coord)), paso)) return true
      if (correspondeCalendario(visita, paso, coord)) return true
      return paso === 'laboratorio' && itemsRetestCalendario(visita, coord).length > 0
    })
    .sort((a, b) => (a.participant_name || '').localeCompare(b.participant_name || '', 'es') || (a.visit || '').localeCompare(b.visit || '', 'es'))
  const completadas = orden.filter(visita => Boolean(horaEstado(pasos, horarios, visita.id, paso, etiquetaPaso))).length
  const pendientes = orden.length - completadas
  const conRetest = orden.filter(visita => {
    const coord = coordination.find(item => item.participant_id === visita.participant_id && item.visit === visita.visit)
    return itemsRetestCalendario(visita, coord).length > 0
  }).length
  const listosLab = paso === 'laboratorio'
    ? orden.filter(visita => listoParaLaboratorio(horarios, visita.id) && !horaEstado(pasos, horarios, visita.id, paso, etiquetaPaso)).length
    : 0
  async function marcar(visita: Visit) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({
        fecha: day,
        cita_id: visita.id,
        paso,
        nombre: sanitizeMedicalText(visita.participant_name),
        etiqueta: `${visita.protocol} · ${visita.visit}`,
        protocolo: visita.protocol,
        visita: visita.visit,
      }),
    })
    if (respuesta.ok) onMarcado(await respuesta.json())
  }
  async function desmarcar(visita: Visit) {
    if (!window.confirm(`¿Deshacer «${accion}» de ${sanitizeMedicalText(visita.participant_name)}?`)) return
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos/deshacer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visita.id, paso }),
    })
    if (respuesta.ok) {
      onDesmarcado(visita.id, paso, etiquetaPaso)
      if (paso === 'laboratorio') onDesmarcado(visita.id, paso, 'Laboratorio realizado')
      if (paso === 'ecg') onDesmarcado(visita.id, paso, 'ECG realizado')
    }
  }
  const ordenVista = paso === 'laboratorio'
    ? [...orden].sort((a, b) => {
      const aListo = listoParaLaboratorio(horarios, a.id) && !horaEstado(pasos, horarios, a.id, paso, etiquetaPaso) ? 0 : 1
      const bListo = listoParaLaboratorio(horarios, b.id) && !horaEstado(pasos, horarios, b.id, paso, etiquetaPaso) ? 0 : 1
      return aListo - bListo || (a.participant_name || '').localeCompare(b.participant_name || '', 'es')
    })
    : orden
  return <section className={`clinical puesto-vista puesto-${tono}`}>
    <header className="puesto-cabecera">
      <div>
        <p className="eyebrow">{titulo}</p>
        <h1>{formatHeading(day)}</h1>
        <p className="field-note">Se listan visitas con este procedimiento en el esquema o pedidas por Calendar. Si Calendar pide RETEST, la tarjeta aclara qué repetir.</p>
      </div>
      {orden.length > 0 && <div className="puesto-resumen" aria-label="Resumen del puesto">
        <span className="puesto-chip pendiente"><strong>{pendientes}</strong> pendientes</span>
        <span className="puesto-chip listo"><strong>{completadas}</strong> hechas</span>
        {paso === 'laboratorio' && listosLab > 0 && <span className="puesto-chip listo-lab"><strong>{listosLab}</strong> listos</span>}
        {paso === 'laboratorio' && conRetest > 0 && <span className="puesto-chip retest"><strong>{conRetest}</strong> RETEST</span>}
      </div>}
    </header>
    {paso === 'laboratorio' && listosLab > 0 && (
      <p className="aviso-listo-lab-global">LISTO PARA LABORATORIO · {listosLab} paciente{listosLab === 1 ? '' : 's'} con consulta inicial finalizada</p>
    )}
    {paso === 'laboratorio' && orden.length > 0 && conRetest === 0 && (
      <p className="sync-notice">Hoy no hay RETEST de laboratorio según Calendar. Cuando haya uno, aparece arriba del botón con lo que hay que repetir.</p>
    )}
    <div className="puesto-lista">{ordenVista.map(visita => {
      const coord = coordination.find(item => item.participant_id === visita.participant_id && item.visit === visita.visit)
      const horaDef = horaEstado(pasos, horarios, visita.id, paso, etiquetaPaso)
      const porEsquema = corresponde(nombresDeGuia(visita, guiaParaVisita(visita, guias, coord)), paso)
      const porCalendario = correspondeCalendario(visita, paso, coord)
      const accionable = porEsquema || porCalendario
      const llegada = avisoLlegada(llegadas, visita.participant_name)
      const retestItems = paso === 'laboratorio' ? itemsRetestCalendario(visita, coord) : []
      const avisosRetest = paso === 'laboratorio' ? avisosRepeticionCalendario(visita, coord) : []
      const mostrarRetest = retestItems.length > 0
      const listoLab = paso === 'laboratorio' && listoParaLaboratorio(horarios, visita.id) && !horaDef
      const horaFinConsulta = paso === 'laboratorio' ? horaConsultaFin(horarios, visita.id) : ''
      return <article className={`puesto-card ${horaDef ? 'hecho' : 'pendiente'}${mostrarRetest ? ' con-retest' : ''}${listoLab ? ' listo-lab' : ''}`} key={visita.id}>
        <div className="puesto-card-top">
          <div className="puesto-identidad">
            <strong>{sanitizeMedicalText(visita.participant_name)}</strong>
            <p>{visita.participant_id || 'sin ID'} · {visita.protocol} · {etiquetaVisitaIdentidad(identidadCita(visita, []))}</p>
            {mostrarRetest && <div className="retest-detalle">
              <p className="retest-titulo">RETEST · Laboratorio · visita no programada</p>
              <div className="retest-chips">{retestItems.map(item => <span className="retest-chip" key={item}>{item}</span>)}</div>
              {avisosRetest.map(aviso => <p className="retest-aviso" key={aviso}>{aviso}</p>)}
            </div>}
          </div>
          <div className="puesto-estado">
            {llegada ? <span className="puesto-pill llegada">{llegada}</span> : <span className="puesto-pill neutro">Sin llegada</span>}
            {listoLab ? <span className="puesto-pill listo-lab">LISTO PARA LABORATORIO</span> : null}
            {mostrarRetest ? <span className="puesto-pill retest">Laboratorio</span> : porCalendario && !porEsquema ? <span className="puesto-pill espera">Según Calendar</span> : null}
            <span className={`puesto-pill ${horaDef ? 'ok' : 'espera'}`}>{horaDef ? `Completado · ${horaDef}` : 'Pendiente'}</span>
          </div>
        </div>
        {listoLab && <p className="aviso-listo-lab">LISTO PARA LABORATORIO · consulta finalizada{horaFinConsulta ? ` · ${horaFinConsulta}` : ''}</p>}
        <div className="puesto-card-accion">
          {horaDef
            ? <div className="confirmacion-con-deshacer">
              <p className={`puesto-aviso ${tono}`}><span className="puesto-aviso-marca" aria-hidden="true" />{accion} a las {horaDef}</p>
              <button type="button" className="secondary btn-deshacer-paso" onClick={() => void desmarcar(visita)}>Deshacer</button>
            </div>
            : accionable
              ? <button type="button" className={`puesto-boton ${tono}`} onClick={() => void marcar(visita)}>{accion}{mostrarRetest ? ' · RETEST' : ''}{listoLab ? ' · listo' : ''}</button>
              : <p className="empty">Sin procedimiento en esquema</p>}
        </div>
      </article>
    })}</div>
    {orden.length === 0 && <p className="empty">No hay citas con este procedimiento para esta fecha.</p>}
  </section>
}

function HorarioDefinitivo({ items, titulo }: { items: HorarioDia[]; titulo?: string }) {
  if (!items.length) return null
  const ordenados = ordenarProcedimientos(items)
  return <section className="horario-definitivo" aria-label="Horario definitivo">
    <p className="horario-definitivo-titulo">{titulo || 'Horario definitivo'}</p>
    <ul>
      {ordenados.map(item => (
        <li key={`${item.cita_id}|${item.procedimiento}`}>
          <strong>{item.procedimiento}</strong>
          <span>{item.hora}</span>
        </li>
      ))}
    </ul>
  </section>
}

function guiaDe(visita: Visit) {
  return GUIA_FICTICIA[visita.id] || []
}

function nombresDeGuia(visita: Visit, guia?: GuiaAplicada) {
  const ficticia = guiaDe(visita)
  if (ficticia.length) return ficticia
  return Array.isArray(guia?.procedimientos) ? guia.procedimientos : []
}

function itemsDeGuia(visita: Visit, guia?: GuiaAplicada): { nombre: string; condicion: string }[] {
  const ficticia = guiaDe(visita)
  if (ficticia.length) return ficticia.map(nombre => ({ nombre, condicion: '' }))
  if (Array.isArray(guia?.items) && guia.items.length) return guia.items.map(item => ({ nombre: item.nombre || '', condicion: item.condicion || '' }))
  return (guia?.procedimientos || []).map(nombre => ({ nombre, condicion: '' }))
}

function corresponde(nombres: string[], paso: string) {
  const texto = nombres.join(' ').toLocaleLowerCase('es')
  if (paso === 'laboratorio') return /extracci|\blab\b|labo|orina/.test(texto)
  if (paso === 'ecg') return /\becg\b/.test(texto)
  if (paso === 'iwrs') return /iwrs/.test(texto)
  if (paso === 'aplicada') return /aplicaci|administraci/.test(texto)
  if (paso === 'dispensada') return /dispens/.test(texto)
  return paso === 'consulta' || paso === 'regreso'
}

function normalizarTextoGuia(texto: string) {
  return texto
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLocaleLowerCase('es')
    .replace(/[.]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function extraerCondicionTexto(nombre: string, condicion = '') {
  if (condicion.trim()) return condicion.trim()
  const match = nombre.match(/\(([^)]*(?:si corresponde|opcional|si aplica|cuando corresponda|no requiere)[^)]*)\)/i)
  return match?.[1]?.trim() || ''
}

function mencionaCiEquivalente(texto: string, normalizado: string) {
  // CI / C.I. = consentimiento informado (equivalente a FCI). Evita falsos positivos tipo "criterios".
  if (/\bci\b/.test(normalizado)) return true
  if (/c\.?\s*i\.?/i.test(texto) && (/^\s*c\.?\s*i\.?\b/i.test(texto) || /\bc\.?\s*i\.?\b/i.test(texto))) return true
  return false
}

function clasificarConsentimiento(nombre: string, condicion = ''): ConsentimientoHallazgo | null {
  const texto = nombre.trim()
  if (!texto) return null
  const cond = extraerCondicionTexto(texto, condicion)
  const n = normalizarTextoGuia(`${texto} ${cond}`)
  const mencionaReconsent = /re-?\s*consentimiento|reconsentir|nuevo consentimiento/.test(n)
  const mencionaFci = /\bfci\b|\bf c i\b/.test(n) || /f\.?\s*c\.?\s*i\.?/i.test(texto)
  const mencionaCi = mencionaCiEquivalente(texto, n)
  const mencionaConsent = /consentimiento informado|firma del consentimiento|firmar (el )?consentimiento|firmar fci|firmo fci|firmar ci|firmo ci/.test(n)
    || /^\s*consentimiento\b/.test(n)
    || /\bfci\b/.test(n)
  if (!mencionaReconsent && !mencionaFci && !mencionaCi && !mencionaConsent) return null

  const noRequiere = /no requiere|no corresponde|no aplica/.test(n)
  const opcional = /si corresponde|opcional|si aplica|cuando corresponda/.test(n)
  const soloRevisar = (/revis(ar|ion)|informar|nueva version|version nueva|consentimiento previo/.test(n) && !/firmar|obtener|fci principal|reconsentir|firmo|\bci\b|\bfci\b/.test(n))
    || (/informar/.test(n) && /version/.test(n))
  const pedirFirma = /firmar|firma del consentimiento|obtener|fci principal|firmo|reconsentir|\bci global\b|\bci opcional\b/.test(n)
    || (mencionaFci && !soloRevisar)
    || (mencionaCi && !soloRevisar)
    || (mencionaReconsent && !soloRevisar)

  let accion: ConsentimientoHallazgo['accion'] = 'revisar'
  if (noRequiere) accion = 'ninguna'
  else if (pedirFirma && !soloRevisar) accion = 'firmar'
  else accion = 'revisar'

  const tipo = mencionaReconsent ? 'reconsentimiento' : 'consentimiento'
  const etiqueta = tipo === 'reconsentimiento' ? 'Revisar reconsentimiento' : 'Revisar consentimiento'
  return { texto, condicion: cond, tipo, accion, opcional, etiqueta }
}

function analizarConsentimientosGuia(items: { nombre: string; condicion: string }[]) {
  const hallazgos = items.map(item => clasificarConsentimiento(item.nombre, item.condicion)).filter(Boolean) as ConsentimientoHallazgo[]
  const accionables = agruparConsentimientos(hallazgos.filter(item => item.accion !== 'ninguna'))
  const firmar = accionables.filter(item => item.accion === 'firmar')
  const revisar = accionables.filter(item => item.accion === 'revisar')
  return { hallazgos: accionables, firmar, revisar, requiereFirma: firmar.length > 0, requiereRevision: revisar.length > 0 || firmar.length > 0 }
}

type AvisoOpcionalEsquema = { texto: string; condicion: string; etiqueta: string }

function esLineaOpcional(nombre: string, condicion = '') {
  const n = normalizarTextoGuia(`${nombre} ${condicion}`)
  if (/no requiere|no corresponde|no aplica/.test(n)) return false
  return /^\s*opcional\b/.test(n) || /\bopcional\b/.test(n) || /si corresponde|si aplica|cuando corresponda|poner si/.test(n)
}

function opcionalesDesdeGuia(items: { nombre: string; condicion: string }[]): AvisoOpcionalEsquema[] {
  const salidas: AvisoOpcionalEsquema[] = []
  for (const item of items) {
    const nombre = item.nombre.trim()
    if (!nombre) continue
    const consent = clasificarConsentimiento(nombre, item.condicion)
    if (consent && consent.accion !== 'ninguna') continue
    if (!esLineaOpcional(nombre, item.condicion)) continue
    salidas.push({
      texto: nombre,
      condicion: extraerCondicionTexto(nombre, item.condicion) || 'opcional',
      etiqueta: 'Opcional',
    })
  }
  return salidas
}

/** Compat: agenda sigue usando esta forma resumida. */
function analizarFciGuia(nombres: string[]) {
  const items = nombres.map(nombre => ({ nombre, condicion: '' }))
  const analizado = analizarConsentimientosGuia(items)
  return {
    requierePrincipal: analizado.requiereFirma || analizado.requiereRevision,
    extras: analizado.hallazgos.filter(item => item.accion === 'firmar' && !/fci principal|^\s*consentimiento\b/i.test(item.texto)).map(item => item.texto),
    hallazgos: analizado.hallazgos,
  }
}

function mapearProcedimientoHorario(nombre: string): { key: string; label: string }[] {
  const t = nombre.toLocaleLowerCase('es')
  if (clasificarConsentimiento(nombre)) return []
  if (/\becg\b/.test(t)) return [{ key: 'ECG', label: nombre }]
  if (/\biwrs\b/.test(t)) return [{ key: 'IWRS', label: nombre }]
  if (/consulta/.test(t)) return [{ key: 'Consulta inicial', label: nombre }]
  if (/regreso/.test(t)) return [{ key: 'Regreso al médico', label: nombre }]
  if ((/extracci|\blab\b|labo|orina/.test(t)) && !/muestras?\s+pk|\bpk\b/.test(t)) return [{ key: 'Laboratorio', label: nombre }]
  return camposHora(nombre).map(campo => ({ key: campo, label: campo }))
}

function esquemaVinculado(guia?: GuiaAplicada) {
  return Boolean(guia && !guia.motivo && ((guia.procedimientos || []).length > 0 || (guia.items || []).length > 0))
}

function clavesHorarioConsentimiento(nombre: string) {
  return clavesHorarioConsentimientoBase(nombre)
}

function etiquetasPasosConsentimiento(nombre: string): { clave: string; etiqueta: string }[] {
  return etiquetasPasosConsentimientoBase(nombre)
}

function horaClaveConsentimiento(horarios: HorarioDia[], citaId: string, clave: string) {
  for (const alias of aliasClavesConsentimiento(clave)) {
    const hora = horaHorario(horarios, citaId, alias)
    if (hora) return { hora, alias, discrepancias: [] as string[] }
  }
  return { hora: '', alias: clave, discrepancias: [] as string[] }
}

function horaConsentimiento(horarios: HorarioDia[], citaId: string, nombre: string) {
  for (const clave of clavesHorarioConsentimiento(nombre)) {
    const { hora } = horaClaveConsentimiento(horarios, citaId, clave)
    if (hora) return hora
  }
  return ''
}

function discrepanciasConsentimiento(horarios: HorarioDia[], citaId: string, nombre: string) {
  const avisos: string[] = []
  for (const clave of clavesHorarioConsentimiento(nombre)) {
    const vistos = new Map<string, string>()
    for (const alias of aliasClavesConsentimiento(clave)) {
      const hora = horaHorario(horarios, citaId, alias)
      if (!hora) continue
      const previa = [...vistos.entries()].find(([, valor]) => valor !== hora)
      if (previa) avisos.push(`${clave}: ${previa[0]}=${previa[1]} vs ${alias}=${hora}`)
      vistos.set(alias, hora)
    }
  }
  return avisos
}

function consentimientoFirmado(horarios: HorarioDia[], citaId: string, nombre: string) {
  const claves = clavesHorarioConsentimiento(nombre)
  if (!claves.length) return false
  return claves.every(clave => Boolean(horaClaveConsentimiento(horarios, citaId, clave).hora))
}

function camposDesdeEsquema(visita: Visit, guia?: GuiaAplicada): { ok: boolean; motivo: string; campos: CampoEditorEsquema[]; alertas: ConsentimientoHallazgo[]; opcionales: AvisoOpcionalEsquema[]; seccion: string } {
  if (!esquemaVinculado(guia)) {
    return {
      ok: false,
      motivo: 'Falta vincular el esquema de esta visita',
      campos: [],
      alertas: [],
      opcionales: [],
      seccion: guia?.cargado?.seccion || '',
    }
  }
  const items = itemsDeGuia(visita, guia)
  const alertas = analizarConsentimientosGuia(items).hallazgos
  const opcionales = opcionalesDesdeGuia(items)
  const campos: CampoEditorEsquema[] = [{ key: 'Llegada', label: 'Llegada' , tipo: 'hora' }]
  for (const item of items) {
    const consent = clasificarConsentimiento(item.nombre, item.condicion)
    const condicion = extraerCondicionTexto(item.nombre, item.condicion)
    const opcional = esLineaOpcional(item.nombre, item.condicion) || Boolean(consent?.opcional)
    if (consent) {
      if (consent.accion === 'firmar') {
        const titulo = tituloConsentimiento(item.nombre)
        for (const clave of clavesHorarioConsentimiento(titulo)) {
          if (campos.some(campo => campo.key === clave)) continue
          const tipo = clave === 'FCI Inicio' ? 'fci-inicio' as const : clave === 'FCI Firma' ? 'fci-firma' as const : 'hora' as const
          campos.push({ key: clave, label: clave, condicion: condicion || (opcional ? 'opcional' : ''), tipo })
        }
      }
      continue
    }
    const mapeados = mapearProcedimientoHorario(item.nombre)
    if (mapeados.length) {
      for (const mapeado of mapeados) {
        if (campos.some(campo => campo.key === mapeado.key)) continue
        campos.push({ key: mapeado.key, label: mapeado.label, condicion: condicion || (opcional ? 'opcional' : ''), tipo: 'hora' })
      }
      continue
    }
    if (opcional) {
      if (campos.some(campo => campo.key === item.nombre)) continue
      campos.push({ key: item.nombre, label: item.nombre, condicion: condicion || 'opcional', tipo: 'hora' })
    }
  }
  return {
    ok: true,
    motivo: '',
    campos,
    alertas,
    opcionales,
    seccion: guia?.cargado?.seccion || guia?.auditoria || '',
  }
}

function horaAhoraLocal() {
  const ahora = new Date()
  return `${String(ahora.getHours()).padStart(2, '0')}:${String(ahora.getMinutes()).padStart(2, '0')}`
}

function fciPrincipalFirmado(horarios: HorarioDia[], citaId: string) {
  return Boolean(horaHorario(horarios, citaId, 'FCI Inicio') || horaHorario(horarios, citaId, 'FCI Firma'))
}

const GUIA_PRUEBA_FCI: GuiaAplicada = {
  motivo: '',
  procedimientos: ['Firmar FCI', 'ECG', 'LAB Y ORINA', 'IWRS'],
  items: [
    { nombre: 'Firmar FCI', condicion: '' },
    { nombre: 'ECG', condicion: '' },
    { nombre: 'LAB Y ORINA', condicion: '' },
    { nombre: 'IWRS', condicion: '' },
  ],
  auditoria: 'Prueba local Firmar FCI',
  cargado: { seccion: 'Prueba Firmar FCI', etiqueta: 'Prueba', enlace: '', version: 'local' },
}

const GUIA_PRUEBA_RECONSENT: GuiaAplicada = {
  motivo: '',
  procedimientos: ['Reconsentir si corresponde', 'CONSULTA', 'ECG'],
  items: [
    { nombre: 'Reconsentir si corresponde', condicion: 'si corresponde' },
    { nombre: 'CONSULTA', condicion: '' },
    { nombre: 'ECG', condicion: '' },
  ],
  auditoria: 'Prueba local Reconsentir',
  cargado: { seccion: 'Prueba Reconsentir', etiqueta: 'Prueba', enlace: '', version: 'local' },
}

const CLAVE_ESQUEMA_MANUAL = 'sf-esquema-manual:'

function protocoloClave(texto: string) {
  return (texto || '').replace(/\s+/g, ' ').trim().toLocaleUpperCase('es')
}

function mismoProtocoloVisitas(a: Visit, b: Visit) {
  const pa = protocoloClave(a.protocol)
  const pb = protocoloClave(b.protocol)
  if (!pa || !pb) return false
  if (pa === pb) return true
  const ra = pa.split(/\s+/)[0]
  const rb = pb.split(/\s+/)[0]
  return Boolean(ra && rb && ra === rb)
}

function guiaDesdeItemsManual(items: { nombre: string; condicion: string }[], origen = 'Último recurso (manual)'): GuiaAplicada {
  const limpios = items.map(item => ({ nombre: item.nombre.trim(), condicion: item.condicion || '' })).filter(item => item.nombre)
  return {
    motivo: '',
    procedimientos: limpios.map(item => item.nombre),
    items: limpios,
    auditoria: origen,
    cargado: { seccion: origen, etiqueta: 'manual', enlace: '', version: 'local' },
  }
}

function leerEsquemaManual(citaId: string): GuiaAplicada | undefined {
  try {
    const crudo = sessionStorage.getItem(`${CLAVE_ESQUEMA_MANUAL}${citaId}`)
    if (!crudo) return undefined
    const items = JSON.parse(crudo) as { nombre: string; condicion?: string }[]
    if (!Array.isArray(items) || items.length === 0) return undefined
    return guiaDesdeItemsManual(items.map(item => ({ nombre: item.nombre, condicion: item.condicion || '' })))
  } catch {
    return undefined
  }
}

function guardarEsquemaManual(citaId: string, items: { nombre: string; condicion: string }[]) {
  sessionStorage.setItem(`${CLAVE_ESQUEMA_MANUAL}${citaId}`, JSON.stringify(items.map(item => ({ nombre: item.nombre, condicion: item.condicion || '' }))))
}

function esGuiaManual(guia?: GuiaAplicada) {
  return Boolean(guia?.auditoria?.includes('Último recurso') || guia?.cargado?.etiqueta === 'manual')
}

/** Procedimientos vistos en otras visitas del mismo protocolo (+ base operativa). */
function catalogoUltimoRecurso(visita: Visit, visitas: Visit[], guias: Record<string, GuiaAplicada>) {
  const salida = new Map<string, { nombre: string; condicion: string; origen: string }>()
  const base = [
    { nombre: 'Consulta inicial', condicion: '', origen: 'estándar' },
    { nombre: 'Firmar FCI', condicion: '', origen: 'estándar' },
    { nombre: 'ECG', condicion: '', origen: 'estándar' },
    { nombre: 'Laboratorio', condicion: '', origen: 'estándar' },
    { nombre: 'Regreso al médico', condicion: '', origen: 'estándar' },
    { nombre: 'IWRS', condicion: '', origen: 'estándar' },
  ]
  for (const item of base) salida.set(item.nombre.toLocaleLowerCase('es'), item)
  for (const otra of visitas) {
    if (otra.id === visita.id || !mismoProtocoloVisitas(visita, otra)) continue
    const guia = guias[otra.id]
    if (!esquemaVinculado(guia)) continue
    for (const item of itemsDeGuia(otra, guia)) {
      const nombre = item.nombre.trim()
      if (!nombre) continue
      const clave = nombre.toLocaleLowerCase('es')
      if (salida.has(clave)) continue
      salida.set(clave, { nombre, condicion: item.condicion || '', origen: `${otra.protocol} · ${otra.visit}` })
    }
  }
  return [...salida.values()]
}

/** Arma una guía operativa desde Calendar cuando no hay sección ESQUEMAS (RETEST / repetición / CI). */
function resolverGuiaCalendario(visita: Visit, guia?: GuiaAplicada, coord?: CoordinationItem): GuiaAplicada {
  const base = guia || { motivo: 'Visita sin guía en Drive', procedimientos: [], items: [], auditoria: '' }
  const texto = textoOperativoVisita(visita, coord)
  const esNoProgramada = base.motivo === 'Procedimientos sin guía'
    || /visita\s+no\s+programada|\bunsch|turno\s+de\s+procedimiento/i.test(visita.visit || '')
    || /visita\s+no\s+programada/i.test(visitaVisible(visita.visit || visita.operational_type || ''))
  const sinEsperado = visitaSinEsquemaEsperado(texto) || base.motivo === 'Sin esquema esperado' || /retest/i.test(visita.visit_motivo || '')
  const procs = procedimientosDesdeCalendario(visita, coord)
  const consents = consentimientosDesdeCalendario(visita, coord)
  const avisos = avisosRepeticionCalendario(visita, coord)
  const esRetest = sinEsperado || avisos.length > 0 || itemsRetestCalendario(visita, coord).length > 0

  // RETEST = visita no programada en Agenda/Lista/Atención, y va directo a Laboratorio.
  if (esNoProgramada && esRetest) {
    const items: { nombre: string; condicion: string }[] = []
    const nombres: string[] = []
    function agregarRetest(nombre: string, condicion = 'según Calendar') {
      const limpio = nombre.trim()
      if (!limpio) return
      if (!nombres.some(item => item.toLocaleLowerCase('es') === limpio.toLocaleLowerCase('es'))) nombres.push(limpio)
      if (!items.some(item => item.nombre.toLocaleLowerCase('es') === limpio.toLocaleLowerCase('es'))) {
        items.push({ nombre: limpio, condicion })
      }
    }
    for (const proc of procs) agregarRetest(proc)
    if (!nombres.includes('Laboratorio')) agregarRetest('Laboratorio')
    return {
      motivo: '',
      procedimientos: nombres,
      items,
      auditoria: [
        'RETEST · Laboratorio · visita no programada',
        base.auditoria,
        visita.visit_motivo ? `Motivo · ${visita.visit_motivo}` : '',
        visita.calendar_reference ? `Calendar · ${visita.calendar_reference}` : '',
        ...avisos,
      ].filter(Boolean).join(' · '),
      cargado: { seccion: 'RETEST', etiqueta: 'calendar', enlace: '', version: 'local' },
    }
  }

  if (esNoProgramada) {
    return {
      motivo: 'Procedimientos sin guía',
      procedimientos: [],
      items: [],
      auditoria: [base.auditoria, visita.visit_motivo ? `Motivo · ${visita.visit_motivo}` : '', visita.calendar_reference ? `Calendar · ${visita.calendar_reference}` : ''].filter(Boolean).join(' · '),
      cargado: base.cargado,
    }
  }

  if (!sinEsperado && procs.length === 0 && consents.length === 0 && avisos.length === 0) return base

  const items: { nombre: string; condicion: string }[] = []
  const nombres: string[] = []
  function agregar(nombre: string, condicion = 'según Calendar') {
    const limpio = nombre.trim()
    if (!limpio) return
    if (!nombres.some(item => item.toLocaleLowerCase('es') === limpio.toLocaleLowerCase('es'))) nombres.push(limpio)
    if (!items.some(item => item.nombre.toLocaleLowerCase('es') === limpio.toLocaleLowerCase('es'))) {
      items.push({ nombre: limpio, condicion })
    }
  }
  for (const proc of procs) agregar(proc)
  for (const consent of consents) agregar(consent.texto, consent.condicion || 'según Calendar')
  if (sinEsperado && !nombres.includes('Laboratorio')) agregar('Laboratorio')
  if (!nombres.length && !sinEsperado) return base

  return {
    motivo: '',
    procedimientos: nombres,
    items,
    auditoria: [
      esRetest ? 'RETEST · Laboratorio · visita no programada' : 'Excepción Calendar · sin conflicto de guía',
      base.auditoria,
      ...avisos,
    ].filter(Boolean).join(' · '),
    cargado: { seccion: esRetest ? 'RETEST' : 'Según Calendar', etiqueta: 'calendar', enlace: '', version: 'local' },
  }
}

function guiaParaVisita(visita: Visit, guias: Record<string, GuiaAplicada> = {}, coord?: CoordinationItem) {
  if (visita.id === 'f-fci') return GUIA_PRUEBA_FCI
  if (visita.id === 'f-reconsent') return GUIA_PRUEBA_RECONSENT
  const real = guias[visita.id]
  if (esquemaVinculado(real) && real?.cargado?.etiqueta !== 'calendar') return real
  const manual = leerEsquemaManual(visita.id)
  if (manual) return manual
  if (esquemaVinculado(real)) return real
  return resolverGuiaCalendario(visita, real, coord)
}

function celdaMedicacion(visita: Visit, pasos: PasoDia[]) {
  const marcas = [avisoPaso(pasos, visita.id, 'aplicada'), avisoPaso(pasos, visita.id, 'dispensada')].filter(Boolean)
  if (marcas.length) return marcas.join(' · ')
  const guia = guiaDe(visita)
  if (guia.length === 0) return 'Por verificar'
  return corresponde(guia, 'aplicada') || corresponde(guia, 'dispensada') ? 'Pendiente' : '—'
}

function celdaPaso(visita: Visit, paso: string, pasos: PasoDia[]) {
  const marca = avisoPaso(pasos, visita.id, paso)
  if (marca) return marca
  if (paso === 'atencion') return ''
  const guia = guiaDe(visita)
  if (guia.length === 0) return 'Por verificar'
  return corresponde(guia, paso) ? 'Pendiente' : '—'
}

function textoEstadoPaso(pasos: PasoDia[], citaId: string, paso: string, pendiente = 'Pendiente') {
  return horaPaso(pasos, citaId, paso) || pendiente
}

function PasosCoordinacion({ day, visitas, llegadas, pasos, horarios, guias = {}, onPaso, onHorario, onAgendaCambio, abrirVisitaId = null, onAbrirVisitaConsumida }: {
  day: string
  visitas: Visit[]
  llegadas: LlegadaDia[]
  pasos: PasoDia[]
  horarios: HorarioDia[]
  guias?: Record<string, GuiaAplicada>
  onPaso: (fila: PasoDia) => void
  onHorario: (fila: HorarioDia) => void
  onAgendaCambio?: (fecha?: string) => void
  abrirVisitaId?: string | null
  onAbrirVisitaConsumida?: () => void
}) {
  const [abierta, setAbierta] = useState<string | null>(null)
  const [menuAcciones, setMenuAcciones] = useState<string | null>(null)
  const [manualTick, setManualTick] = useState(0)
  const [notasAtencion, setNotasAtencion] = useState<{ cita_id: string; texto: string; eventos_adversos?: string; med_concomitante?: string; detalle?: string }[]>([])
  const editorRef = useRef<HTMLTableRowElement | null>(null)
  useEffect(() => {
    if (!abrirVisitaId) return
    setAbierta(abrirVisitaId)
    onAbrirVisitaConsumida?.()
  }, [abrirVisitaId, onAbrirVisitaConsumida])
  useEffect(() => {
    if (!abierta || !editorRef.current) return
    editorRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [abierta])
  useEffect(() => {
    if (!menuAcciones) return
    function cerrar(evento: MouseEvent) {
      const nodo = evento.target as Element | null
      if (nodo?.closest?.(`[data-mas-acciones="${menuAcciones}"]`)) return
      setMenuAcciones(null)
    }
    document.addEventListener('mousedown', cerrar)
    return () => document.removeEventListener('mousedown', cerrar)
  }, [menuAcciones])
  useEffect(() => {
    let activo = true
    fetch(`${API}/api/clinical/atencion/notas?fecha=${day}`, { headers: { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' } })
      .then(respuesta => (respuesta.ok ? respuesta.json() : { notas: [] }))
      .then(datos => {
        if (!activo) return
        setNotasAtencion(Array.isArray(datos.notas) ? datos.notas : [])
      })
      .catch(() => { if (activo) setNotasAtencion([]) })
    const reloj = window.setInterval(() => {
      fetch(`${API}/api/clinical/atencion/notas?fecha=${day}`, { headers: { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' } })
        .then(respuesta => (respuesta.ok ? respuesta.json() : { notas: [] }))
        .then(datos => { if (activo) setNotasAtencion(Array.isArray(datos.notas) ? datos.notas : []) })
        .catch(() => undefined)
    }, 8000)
    return () => { activo = false; window.clearInterval(reloj) }
  }, [day])
  if (visitas.length === 0) return <p className="empty">No hay citas para mostrar los pasos.</p>
  async function marcar(visita: Visit, paso: string, hora?: string) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({
        fecha: day,
        cita_id: visita.id,
        paso,
        hora,
        nombre: sanitizeMedicalText(visita.participant_name),
        etiqueta: `${visita.protocol} · ${visita.visit}`,
        protocolo: visita.protocol,
        visita: visita.visit,
      }),
    })
    if (!respuesta.ok) return
    const cuerpo = await respuesta.json()
    onPaso(cuerpo)
    if (paso === 'iwrs' && !cuerpo.horario_preservado) {
      onHorario({
        cita_id: visita.id,
        procedimiento: IWRS_HORARIO,
        hora: cuerpo.hora,
        usuario_id: cuerpo.usuario_id,
        origen: 'paso',
        paso_cita_id: cuerpo.id ?? null,
      })
    }
  }
  async function deshacerIwrs(visita: Visit) {
    if (!window.confirm(`¿Deshacer el contacto con IWRS de ${sanitizeMedicalText(visita.participant_name)}?`)) return
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos/deshacer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visita.id, paso: 'iwrs' }),
    })
    if (!respuesta.ok) return
    const cuerpo = await respuesta.json()
    onPaso({ cita_id: visita.id, paso: 'iwrs', nombre: '', etiqueta: '', hora: '', usuario_id: 0, aviso: '', eliminado: true })
    if (cuerpo.horario_limpiado) {
      onHorario({ cita_id: visita.id, procedimiento: IWRS_HORARIO, hora: '', usuario_id: 0, eliminado: true })
    } else if (cuerpo.horario_conservado && cuerpo.horario) {
      onHorario({
        cita_id: visita.id,
        procedimiento: IWRS_HORARIO,
        hora: cuerpo.horario,
        usuario_id: 0,
        origen: cuerpo.horario_origen === 'desconocido' ? null : (cuerpo.horario_origen || 'manual'),
      })
    }
  }
  async function marcarAusente(visita: Visit) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({
        fecha: day,
        cita_id: visita.id,
        procedimiento: PACIENTE_AUSENTE,
        hora: horaAhoraLocal(),
        nombre: sanitizeMedicalText(visita.participant_name),
        protocolo: visita.protocol,
        visita: visita.visit,
      }),
    })
    if (respuesta.ok) onHorario(await respuesta.json())
  }
  async function deshacerAusente(visita: Visit) {
    if (!window.confirm(`¿Quitar «Paciente ausente» de ${sanitizeMedicalText(visita.participant_name)}?`)) return
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios/deshacer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visita.id, procedimiento: PACIENTE_AUSENTE }),
    })
    if (respuesta.ok) onHorario(await respuesta.json())
  }
  const ordenadas = [...visitas].sort((a, b) => (a.participant_name || '').localeCompare(b.participant_name || '', 'es') || (a.id || '').localeCompare(b.id || ''))
  const columnasPaso = [
    { clave: 'consulta', etiqueta: 'Consulta inicial', clase: 'consulta', vacio: 'Pendiente' },
    { clave: '', etiqueta: 'FCI / Opcionales', clase: 'fci', vacio: 'No requerido', consentimiento: true as const },
    { clave: 'ecg', etiqueta: 'ECG', clase: 'ecg', vacio: 'Sin marca' },
    { clave: 'laboratorio', etiqueta: 'Laboratorio', clase: 'lab', vacio: 'Sin marca' },
    { clave: 'regreso', etiqueta: 'Regreso al médico', clase: 'regreso', vacio: 'Pendiente' },
    { clave: 'iwrs', etiqueta: 'IWRS', clase: 'iwrs', vacio: 'Sin marca' },
  ]
  const colSpanEditor = 3 + columnasPaso.length + 3
  void manualTick
  return <table className="sc-table"><thead><tr><th>Paciente</th><th>Cita</th><th>Llegada</th>{columnasPaso.map(col => <th key={col.etiqueta}>{col.etiqueta}</th>)}<th>Medicación</th><th>Nota atención</th><th></th></tr></thead>
    <tbody>{ordenadas.map(visita => {
      const editando = abierta === visita.id
      const guia = guiaParaVisita(visita, guias)
      const esquema = camposDesdeEsquema(visita, guia)
      const retestItems = itemsRetestCalendario(visita)
      const esRetest = retestItems.length > 0 || (guia?.cargado?.etiqueta === 'calendar' && visitaSinEsquemaEsperado(textoOperativoVisita(visita)))
      const sinEsquemaDrive = !esquemaVinculado(guias[visita.id]) && !esquema.ok && !esRetest
      const keysEsquema = new Set(esquema.campos.map(campo => campo.key))
      const keysCalendario = new Set(procedimientosDesdeCalendario(visita))
      const keysActivos = new Set([...keysEsquema, ...keysCalendario])
      const notaFila = notasAtencion.find(item => item.cita_id === visita.id)
      const notaMedica = notaFila?.texto || ''
      const eaMarca = notaFila?.eventos_adversos || ''
      const medMarca = notaFila?.med_concomitante || ''
      const detalleClinico = (notaFila?.detalle || '').trim()
      const pasoIwrs = Boolean(horaPaso(pasos, visita.id, 'iwrs'))
      const horaIwrsManualPendiente = iwrsHoraManualPendiente(pasos, horarios, visita.id)
      const listoIwrs = listoParaLaboratorio(horarios, visita.id) && !pasoIwrs
      const horaAusente = horaHorario(horarios, visita.id, PACIENTE_AUSENTE)
      return <Fragment key={visita.id}>
        <tr className={[esRetest ? 'fila-retest' : '', horaAusente ? 'fila-ausente' : '', menuAcciones === visita.id ? 'fila-menu-abierto' : ''].filter(Boolean).join(' ') || undefined}>
          <td>{sanitizeMedicalText(visita.participant_name)}{esRetest ? <small className="alerta-opcional-lista">RETEST{retestItems.length ? `: ${retestItems.join(', ')}` : ''}</small> : null}{listoIwrs && !horaIwrsManualPendiente ? <small className="alerta-listo-iwrs">LISTO PARA IWRS</small> : null}{horaIwrsManualPendiente ? <small className="alerta-listo-iwrs">Paso pendiente · hora manual registrada</small> : null}{horaAusente ? <small className="alerta-ausente">Ausente · reprogramar · {horaAusente}</small> : null}{eaMarca ? <small className={eaMarca === 'si' ? 'alerta-fci' : 'marca-ok'}>EA · {eaMarca === 'si' ? 'Sí' : 'No'}</small> : null}{medMarca ? <small className={medMarca === 'si' ? 'alerta-fci' : 'marca-ok'}>Med concomitante · {medMarca === 'si' ? 'Sí' : 'No'}</small> : null}{notaMedica ? <small className="nota-atencion-lista">{notaMedica}</small> : null}{alertasUtiles(visita).map(aviso => <small className="alerta-fci" key={aviso}>{aviso}</small>)}</td>
          <td>{visita.protocol} · {etiquetaVisitaIdentidad(identidadCita(visita, []))}</td>
          <td className={(horaHorario(horarios, visita.id, 'Llegada') || horaLlegada(llegadas, visita.participant_name)) ? 'estado-marcado' : ''}>{horaHorario(horarios, visita.id, 'Llegada') || avisoLlegada(llegadas, visita.participant_name) || 'Sin llegada'}</td>
          {columnasPaso.map(col => {
            if ('consentimiento' in col && col.consentimiento) {
              if (!esquema.ok) {
                const sinEsperado = visitaSinEsquemaEsperado(visita.visit || '') || guia?.motivo === 'Sin esquema esperado'
                const consentCal = consentimientosDesdeCalendario(visita)
                const avisosRep = avisosRepeticionCalendario(visita)
                if (sinEsperado && !consentCal.length && !avisosRep.length) {
                  return <td key={col.etiqueta}>
                    <span className="estado-etiqueta pendiente">Sin esquema esperado</span>
                    <small>RETEST / lab repetido · rescate en Cobertura</small>
                  </td>
                }
                if (sinEsperado || consentCal.length || avisosRep.length) {
                  const hayFirmaPendiente = consentCal.some(item => item.accion === 'firmar' && !consentimientoFirmado(horarios, visita.id, item.texto))
                  return <td key={col.etiqueta} className={hayFirmaPendiente || avisosRep.length ? 'fci-sin-firma' : ''}>
                    {sinEsperado && <span className="estado-etiqueta pendiente">Sin esquema esperado · Calendar</span>}
                    {avisosRep.map(aviso => <p className="alerta-consentimiento" key={aviso}><strong>{aviso}</strong><small>Según Calendar</small></p>)}
                    {consentCal.map(alerta => {
                      if (alerta.accion === 'firmar') {
                        const firmado = consentimientoFirmado(horarios, visita.id, alerta.texto)
                        const hora = horaConsentimiento(horarios, visita.id, alerta.texto)
                        return <div className="bloque-consentimiento" key={`${alerta.etiqueta}|${alerta.texto}`}>
                          <p className="alerta-consentimiento">
                            <strong>{alerta.texto}{alerta.opcional ? ' · opcional' : ''}</strong>
                            <small className={firmado ? 'estado-etiqueta hecho' : 'estado-etiqueta pendiente'}>{firmado ? `Registrado · ${hora}` : 'CI pendiente'} · Calendar</small>
                          </p>
                        </div>
                      }
                      return <p className="alerta-consentimiento" key={`${alerta.etiqueta}|${alerta.texto}`}>
                        <strong>{alerta.etiqueta}</strong>
                        <small>{alerta.texto} · según Calendar</small>
                      </p>
                    })}
                    {!consentCal.some(item => item.accion === 'firmar') && (
                      <button type="button" className="coord-btn secundario" onClick={() => setAbierta(visita.id)}>Agregar CI</button>
                    )}
                  </td>
                }
                return <td key={col.etiqueta}>
                  <span className="estado-etiqueta pendiente">Sin esquema</span>
                  <small>Rescate en Cobertura de Drive</small>
                  <button type="button" className="coord-btn secundario" onClick={() => setAbierta(visita.id)}>Agregar CI</button>
                </td>
              }
              if (!esquema.alertas.length && !esquema.opcionales.length) {
                const horaInicio = horaHorario(horarios, visita.id, 'FCI Inicio')
                const horaFirma = horaHorario(horarios, visita.id, 'FCI Firma')
                if (horaInicio || horaFirma) {
                  return <td key={col.etiqueta} className="estado-marcado">
                    <small className={horaInicio ? 'estado-etiqueta hecho' : 'estado-etiqueta pendiente'}>FCI Inicio: {horaInicio || '—'}</small>
                    <small className={horaFirma ? 'estado-etiqueta hecho' : 'estado-etiqueta pendiente'}>FCI Firma: {horaFirma || '—'}</small>
                  </td>
                }
                return <td key={col.etiqueta}>
                  <button type="button" className="coord-btn secundario" onClick={() => setAbierta(visita.id)}>Agregar CI</button>
                </td>
              }
              const alertasCi = agruparConsentimientos(esquema.alertas)
              const hayFirmaPendiente = alertasCi.some(item => item.accion === 'firmar' && !consentimientoFirmado(horarios, visita.id, item.texto))
              return <td key={col.etiqueta} className={hayFirmaPendiente ? 'fci-sin-firma' : ''}>
                {alertasCi.map(alerta => {
                  if (alerta.accion === 'firmar') {
                    const firmado = consentimientoFirmado(horarios, visita.id, alerta.texto)
                    const pasos = etiquetasPasosConsentimiento(alerta.texto)
                    const titulo = tituloConsentimiento(alerta.texto)
                    return <div className="bloque-consentimiento" key={`${alerta.etiqueta}|${alerta.texto}`}>
                      <p className="alerta-consentimiento">
                        <strong>{titulo}{alerta.opcional ? ' · opcional' : ''}</strong>
                        <small>{firmado ? 'Completo' : 'Pendiente'}{alerta.condicion ? ` · ${alerta.condicion}` : ''}</small>
                      </p>
                      {pasos.map(paso => {
                        const horaPasoCi = horaClaveConsentimiento(horarios, visita.id, paso.clave).hora
                        return <small className={horaPasoCi ? 'marca-ok' : 'fci-pendiente'} key={paso.clave}>{paso.etiqueta}: {horaPasoCi || '—'}</small>
                      })}
                    </div>
                  }
                  return <p className="alerta-consentimiento" key={`${alerta.etiqueta}|${alerta.texto}`}>
                    <strong>{alerta.etiqueta}</strong>
                    <small>{tituloConsentimiento(alerta.texto)}{alerta.condicion ? ` · ${alerta.condicion}` : ''}{alerta.opcional ? ' · opcional' : ''}</small>
                  </p>
                })}
                {esquema.opcionales.map(item => (
                  <p className="alerta-opcional" key={`opt-${item.texto}`}>
                    <strong>{item.etiqueta}</strong>
                    <small>{item.texto}{item.condicion ? ` · ${item.condicion}` : ''}</small>
                  </p>
                ))}
              </td>
            }
            const mapeoKey = col.etiqueta
            if ((esquema.ok || keysCalendario.size > 0) && ['ECG', 'Laboratorio', 'IWRS', 'Consulta inicial'].includes(mapeoKey) && !keysActivos.has(mapeoKey) && col.clave !== 'regreso' && !(col.clave === 'iwrs' && listoIwrs)) {
              return <td key={col.etiqueta}>—</td>
            }
            const hora = col.clave === 'consulta'
              ? horaConsultaInicio(pasos, horarios, visita.id)
              : horaEstado(pasos, horarios, visita.id, col.clave, col.etiqueta)
            const horaFin = col.clave === 'consulta' ? horaConsultaFin(horarios, visita.id) : ''
            const porCalendario = keysCalendario.has(mapeoKey)
            if (col.clave === 'iwrs') {
              const horaIwrs = horaHorarioIwrs(horarios, visita.id) || (pasoIwrs ? horaPaso(pasos, visita.id, 'iwrs') : '')
              return <td key={col.etiqueta} className={pasoIwrs || horaIwrsManualPendiente || listoIwrs ? 'estado-marcado' : ''}>
                {pasoIwrs ? (
                  <>
                    <span className="estado-etiqueta hecho">Contacto IWRS · {horaIwrs}</span>
                    <button type="button" className="secondary btn-deshacer-paso" onClick={() => void deshacerIwrs(visita)}>Deshacer</button>
                  </>
                ) : horaIwrsManualPendiente ? (
                  <>
                    <span className="estado-etiqueta pendiente">Paso pendiente · hora manual registrada</span>
                    <small className="marca-ok">{horaIwrs}</small>
                    {(keysActivos.has('IWRS') || listoIwrs) && <button type="button" className="coord-btn proximo" onClick={() => void marcar(visita, 'iwrs')}>Contacto IWRS</button>}
                  </>
                ) : (
                  <>
                    {listoIwrs ? <span className="estado-etiqueta pendiente">IWRS pendiente</span> : porCalendario ? 'Pendiente · Calendar' : col.vacio}
                    {(keysActivos.has('IWRS') || listoIwrs) && <button type="button" className="coord-btn proximo" onClick={() => void marcar(visita, 'iwrs')}>Contacto IWRS</button>}
                  </>
                )}
              </td>
            }
            return <td key={col.etiqueta} className={hora || horaFin || (col.clave === 'iwrs' && listoIwrs) ? 'estado-marcado' : ''}>
              {col.clave === 'consulta' ? (
                <>
                  <small className={hora ? 'marca-ok' : 'fci-pendiente'}>Ini: {hora || '—'}</small>
                  <small className={horaFin ? 'marca-ok' : 'fci-pendiente'}>Fin: {horaFin || '—'}</small>
                  {horaFin && !horaEstado(pasos, horarios, visita.id, 'laboratorio', 'Laboratorio') && <small className="marca-ok">Listo para laboratorio</small>}
                  {horaFin && listoIwrs && !horaIwrsManualPendiente && <small className="marca-ok">Listo para IWRS</small>}
                </>
              ) : hora ? <span className={`aviso-operativo inline ${col.clase}`}>{hora}</span> : porCalendario && !hora ? 'Pendiente · Calendar' : col.vacio}
            </td>
          })}
          <td>{celdaMedicacion(visita, pasos)}</td>
          <td className={notaMedica || detalleClinico || eaMarca || medMarca ? 'estado-marcado' : ''}>
            {(eaMarca || medMarca || detalleClinico || notaMedica)
              ? <div className="nota-atencion-celda">
                {eaMarca ? <small>EA · {eaMarca === 'si' ? 'Sí' : 'No'}</small> : null}
                {medMarca ? <small>Med concomitante · {medMarca === 'si' ? 'Sí' : 'No'}</small> : null}
                {detalleClinico ? <span>{detalleClinico}</span> : null}
                {notaMedica ? <span>{notaMedica}</span> : null}
              </div>
              : '—'}
          </td>
          <td className="coord-acciones">
            {horaAusente && <span className="estado-etiqueta pendiente">Ausente · reprogramar</span>}
            {listoIwrs && !horaIwrsManualPendiente && !horaAusente && (
              <span className="estado-etiqueta pendiente">Próximo · IWRS</span>
            )}
            {horaIwrsManualPendiente && !horaAusente && (
              <span className="estado-etiqueta pendiente">Paso pendiente · hora manual registrada</span>
            )}
            <div className={`mas-acciones-coord${menuAcciones === visita.id ? ' abierto' : ''}`} data-mas-acciones={visita.id}>
              <button
                type="button"
                className={`coord-btn secundario ${menuAcciones === visita.id ? 'abierto' : ''}`}
                aria-expanded={menuAcciones === visita.id}
                aria-haspopup="menu"
                onClick={() => setMenuAcciones(actual => actual === visita.id ? null : visita.id)}
              >
                Más acciones
              </button>
              {menuAcciones === visita.id && <div className="mas-acciones-menu" role="menu">
                <ReprogramarCalendar visita={visita} fechaActual={day} variante="menu" onCambio={fecha => { setMenuAcciones(null); onAgendaCambio?.(fecha) }} />
                <button
                  type="button"
                  className="mas-acciones-item"
                  role="menuitem"
                  onClick={() => {
                    setAbierta(actual => actual === visita.id ? null : visita.id)
                    setMenuAcciones(null)
                  }}
                >
                  {editando ? 'Cerrar edición' : sinEsquemaDrive && !esquema.ok ? 'Editar visita · último recurso' : 'Editar visita'}
                </button>
                {horaAusente ? (
                  <>
                    <span className="mas-acciones-estado" role="menuitem">Paciente ausente · {horaAusente}</span>
                    <button type="button" className="mas-acciones-item" role="menuitem" onClick={() => { void deshacerAusente(visita); setMenuAcciones(null) }}>Deshacer ausencia</button>
                  </>
                ) : (
                  <button type="button" className="mas-acciones-item ausente" role="menuitem" onClick={() => { void marcarAusente(visita); setMenuAcciones(null) }}>Marcar paciente ausente</button>
                )}
              </div>}
            </div>
          </td>
        </tr>
        {editando && <tr className="editar-visita-fila" ref={editorRef}>
          <td colSpan={colSpanEditor}>
            <EditarVisita
              day={day}
              visita={visita}
              visitas={visitas}
              guia={guia}
              guiaDrive={guias[visita.id]}
              guias={guias}
              llegadas={llegadas}
              pasos={pasos}
              horarios={horarios}
              onHorario={onHorario}
              onEsquemaManual={() => setManualTick(valor => valor + 1)}
            />
          </td>
        </tr>}
      </Fragment>
    })}</tbody></table>
}

function EditarVisita({ day, visita, visitas = [], guia, guiaDrive, guias = {}, llegadas, pasos, horarios, onHorario, onEsquemaManual }: {
  day: string
  visita: Visit
  visitas?: Visit[]
  guia?: GuiaAplicada
  guiaDrive?: GuiaAplicada
  guias?: Record<string, GuiaAplicada>
  llegadas: LlegadaDia[]
  pasos: PasoDia[]
  horarios: HorarioDia[]
  onHorario: (fila: HorarioDia) => void
  onEsquemaManual?: () => void
}) {
  const propios = horarios.filter(item => item.cita_id === visita.id)
  const [guiaLocal, setGuiaLocal] = useState<GuiaAplicada | undefined>()
  const guiaActiva = guiaLocal || guia
  const esquema = camposDesdeEsquema(visita, guiaActiva)
  const driveOk = esquemaVinculado(guiaDrive)
  const catalogo = catalogoUltimoRecurso(visita, visitas, guias)
  const excepcionCalendario = camposDesdeExcepcionCalendario(visita)
  const consentCalendario = consentimientosDesdeCalendario(visita)
  const avisosRepCalendario = avisosRepeticionCalendario(visita)
  const [valores, setValores] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState('')
  const [cambiosHorario, setCambiosHorario] = useState<{ procedimiento: string; hora: string; usuario_id: number; cambiado_en: string }[]>([])
  const [ultimoRecursoAbierto, setUltimoRecursoAbierto] = useState(true)
  const [seleccion, setSeleccion] = useState<Record<string, boolean>>(() => {
    const inicial: Record<string, boolean> = {}
    for (const item of catalogo) {
      const clave = item.nombre.toLocaleLowerCase('es')
      inicial[clave] = /consulta|fci|ecg|laboratorio|regreso|iwrs/i.test(item.nombre)
    }
    for (const campo of excepcionCalendario) inicial[campo.label.toLocaleLowerCase('es')] = true
    return inicial
  })
  const ciEnEsquema = esquema.campos.some(campo => esCampoFci(campo.key)) || esquema.alertas.some(item => item.accion === 'firmar') || consentCalendario.some(item => item.accion === 'firmar')
  const ciYaGuardado = propios.some(item => esCampoFci(item.procedimiento))
  const [ciManual, setCiManual] = useState(ciYaGuardado && !ciEnEsquema)
  useEffect(() => {
    let activo = true
    fetch(`${API}/api/clinical/llegadas/horarios/cambios?fecha=${day}&cita_id=${encodeURIComponent(visita.id)}`, {
      headers: { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
    })
      .then(respuesta => (respuesta.ok ? respuesta.json() : { cambios: [] }))
      .then(datos => { if (activo) setCambiosHorario(Array.isArray(datos.cambios) ? datos.cambios : []) })
      .catch(() => { if (activo) setCambiosHorario([]) })
    return () => { activo = false }
  }, [day, visita.id, propios.length])
  const camposEditor: CampoEditorEsquema[] = esquema.ok
    ? [...esquema.campos]
    : [{ key: 'Llegada', label: 'Llegada', tipo: 'hora' }, ...excepcionCalendario]
  for (const campo of excepcionCalendario) {
    if (!camposEditor.some(item => item.key === campo.key)) camposEditor.push(campo)
  }
  if (ciManual && !ciEnEsquema) {
    if (!camposEditor.some(campo => campo.key === 'FCI Inicio')) camposEditor.push({ key: 'FCI Inicio', label: 'FCI Inicio', tipo: 'fci-inicio' })
    if (!camposEditor.some(campo => campo.key === 'FCI Firma')) camposEditor.push({ key: 'FCI Firma', label: 'FCI Firma', tipo: 'fci-firma' })
  }
  const keysActuales = new Set(camposEditor.map(campo => campo.key))
  const historialFuera = propios.filter(item => {
    if (keysActuales.has(item.procedimiento)) return false
    if ((item.procedimiento === IWRS_HORARIO || item.procedimiento === 'IWRS') && keysActuales.has('IWRS')) return false
    return true
  })
  const hayExcepcionCalendario = excepcionCalendario.length > 0 || consentCalendario.length > 0 || avisosRepCalendario.length > 0

  function procedimientoHorario(etiqueta: string) {
    return etiqueta === 'IWRS' ? IWRS_HORARIO : etiqueta
  }

  function valorCampo(etiqueta: string) {
    if (valores[etiqueta] !== undefined) return valores[etiqueta]
    const clave = procedimientoHorario(etiqueta)
    const guardado = horaHorario(horarios, visita.id, clave) || (clave === IWRS_HORARIO ? horaHorario(horarios, visita.id, 'IWRS') : '')
    if (guardado) return guardado
    const estado = CAMPOS_ESTADO_HORA.find(item => item.clave === etiqueta)
    if (!estado) return ''
    if (estado.clave === 'Llegada') return horaLlegada(llegadas, visita.participant_name)
    return estado.paso ? horaPaso(pasos, visita.id, estado.paso) : ''
  }

  async function guardar(procedimiento: string) {
    setAviso('')
    const hora = valorCampo(procedimiento).trim()
    if (!/^\d{2}:\d{2}$/.test(hora)) {
      setAviso(`Indicá una hora válida HH:mm para ${procedimiento}`)
      return
    }
    const clave = procedimientoHorario(procedimiento)
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visita.id, procedimiento: clave, hora }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo guardar ${procedimiento}`)
      return
    }
    onHorario(cuerpo)
    setValores(actual => ({ ...actual, [procedimiento]: hora }))
  }

  async function borrar(procedimiento: string) {
    if (!window.confirm(`¿Borrar la hora de ${procedimiento}?`)) return
    setValores(actual => ({ ...actual, [procedimiento]: '' }))
    setAviso('')
    const clave = procedimientoHorario(procedimiento)
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios/deshacer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visita.id, procedimiento: clave }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo borrar ${procedimiento}`)
      return
    }
    onHorario(cuerpo)
  }

  function aplicarUltimoRecurso() {
    const elegidos = catalogo.filter(item => seleccion[item.nombre.toLocaleLowerCase('es')])
    if (!elegidos.length) {
      setAviso('Elegí al menos un procedimiento')
      return
    }
    const creada = guiaDesdeItemsManual(elegidos.map(item => ({ nombre: item.nombre, condicion: item.condicion })))
    guardarEsquemaManual(visita.id, creada.items || [])
    setGuiaLocal(creada)
    setAviso('')
    onEsquemaManual?.()
  }

  function campoHora(campo: CampoEditorEsquema) {
    const clave = procedimientoHorario(campo.key)
    const guardado = Boolean(horaHorario(horarios, visita.id, clave) || (clave === IWRS_HORARIO && horaHorario(horarios, visita.id, 'IWRS')))
    return <div key={campo.key} className="campo-horario">
      <span>
        {campo.label}
        {campo.condicion ? <em> · {campo.condicion}</em> : null}
      </span>
      <input
        aria-label={campo.label}
        type="time"
        value={valorCampo(campo.key)}
        onChange={evento => setValores(actual => ({ ...actual, [campo.key]: evento.target.value }))}
      />
      <button type="button" className="secondary" onClick={() => void guardar(campo.key)}>Guardar</button>
      {guardado ? <button type="button" className="secondary btn-deshacer-paso" onClick={() => void borrar(campo.key)}>Deshacer</button> : null}
    </div>
  }

  return <section className="editar-visita">
    <h3>Editar visita · {sanitizeMedicalText(visita.participant_name)} · {visita.protocol} · {visita.visit}</h3>
    <HorarioDefinitivo items={propios} titulo="Línea de tiempo · horarios registrados" />
    {cambiosHorario.length > 0 && <section className="auditoria-horarios" aria-label="Auditoría de correcciones">
      <h4>Auditoría de correcciones</h4>
      <ul>
        {cambiosHorario.slice(0, 20).map((cambio, indice) => (
          <li key={`${cambio.procedimiento}|${cambio.cambiado_en}|${indice}`}>
            {cambio.procedimiento}: {cambio.hora || '—'} · usuario {cambio.usuario_id} · {cambio.cambiado_en.replace('T', ' ').slice(0, 19)}
          </li>
        ))}
      </ul>
    </section>}
    {aviso && <p className="auth-aviso">{aviso}</p>}
    <h4>Horarios de la cita</h4>
    {!esquema.ok ? (
      <>
        <p className="auth-aviso">
          {visitaSinEsquemaEsperado(visita.visit || '') || guiaDrive?.motivo === 'Sin esquema esperado' || guia?.motivo === 'Sin esquema esperado'
            ? 'Sin esquema esperado · RETEST o repetición de laboratorio'
            : `Falta vincular el esquema de esta visita${guiaDrive?.motivo ? ` · ${guiaDrive.motivo}` : guia?.motivo ? ` · ${guia.motivo}` : ''}`}
        </p>
        {hayExcepcionCalendario ? (
          <div className="agregar-ci-fallback">
            <p className="field-note">Excepción según Calendar: horarios editables sin sección de ESQUEMAS.</p>
            {avisosRepCalendario.map(aviso => <p className="alerta-fci-banner" key={aviso}>{aviso}</p>)}
            {consentCalendario.map(alerta => (
              <p className={`alerta-fci-banner ${alerta.accion === 'firmar' ? '' : 'revision'}`} key={`${alerta.etiqueta}|${alerta.texto}`}>
                <strong>{alerta.etiqueta}</strong> · {alerta.texto} · según Calendar
              </p>
            ))}
            {camposEditor.map(campo => campoHora(campo))}
          </div>
        ) : null}
        <div className="ultimo-recurso-panel">
          <div className="ultimo-recurso-cabecera">
            <p className="field-note">Último recurso: elegí más procedimientos de otras visitas del mismo protocolo.</p>
            <button type="button" className="secondary" onClick={() => setUltimoRecursoAbierto(abierto => !abierto)}>
              {ultimoRecursoAbierto ? 'Plegar' : 'Desplegar'}
            </button>
          </div>
          {ultimoRecursoAbierto ? (
            <>
              <div className="catalogo-ultimo-recurso">
                {catalogo.map(item => {
                  const clave = item.nombre.toLocaleLowerCase('es')
                  return <label key={clave} className="opcion-ultimo-recurso">
                    <input
                      type="checkbox"
                      checked={Boolean(seleccion[clave])}
                      onChange={evento => setSeleccion(actual => ({ ...actual, [clave]: evento.target.checked }))}
                    />
                    <span>
                      <strong>{item.nombre}</strong>
                      <small>{item.origen === 'estándar' ? 'Procedimiento estándar' : `Visto en ${item.origen}`}{item.condicion ? ` · ${item.condicion}` : ''}</small>
                    </span>
                  </label>
                })}
              </div>
              <div className="ultimo-recurso-acciones">
                <button type="button" className="primary" onClick={aplicarUltimoRecurso}>Aplicar selección</button>
                <button type="button" className="secondary" onClick={() => setUltimoRecursoAbierto(false)}>Plegar</button>
              </div>
            </>
          ) : (
            <p className="field-note">Catálogo plegado · {catalogo.filter(item => seleccion[item.nombre.toLocaleLowerCase('es')]).length} seleccionados.</p>
          )}
        </div>
      </>
    ) : (
      <>
        {esquema.seccion && <p className="field-note">Sección vinculada: {esquema.seccion}</p>}
        {esGuiaManual(guiaActiva) && !driveOk ? (
          <div className="agregar-ci-fallback">
            <p className="field-note">Esquema manual de último recurso. No reemplaza la vinculación en Drive.</p>
            <button type="button" className="secondary" onClick={() => {
              sessionStorage.removeItem(`${CLAVE_ESQUEMA_MANUAL}${visita.id}`)
              setGuiaLocal({ motivo: guiaDrive?.motivo || 'Falta vincular el esquema de esta visita', procedimientos: [], items: [], auditoria: '' })
              onEsquemaManual?.()
            }}>Cambiar selección</button>
          </div>
        ) : null}
        <p className="field-note">Campos según el esquema de la visita, en ese orden. Al guardar quedan como horario definitivo.</p>
        {esquema.alertas.map(alerta => (
          <p className={`alerta-fci-banner ${alerta.accion === 'firmar' ? '' : 'revision'}`} key={`${alerta.etiqueta}|${alerta.texto}`}>
            <strong>{alerta.etiqueta}</strong>
            {' · '}
            {alerta.texto}
            {alerta.condicion ? ` · ${alerta.condicion}` : ''}
            {alerta.opcional ? ' · opcional' : ''}
            {alerta.accion === 'revisar' ? ' · solo revisión (sin firma nueva)' : ''}
          </p>
        ))}
        {esquema.opcionales.map(item => (
          <p className="alerta-fci-banner revision" key={`edit-opt-${item.texto}`}>
            <strong>Opcional</strong> · {item.texto}{item.condicion ? ` · ${item.condicion}` : ''}
          </p>
        ))}
        {camposEditor.map(campo => campoHora(campo))}
        {!ciEnEsquema && !ciManual ? (
          <div className="agregar-ci-fallback">
            <p className="field-note">Último recurso si el documento ESQUEMAS no activó el CI.</p>
            <button type="button" className="secondary" onClick={() => setCiManual(true)}>Agregar CI</button>
          </div>
        ) : null}
        {historialFuera.length > 0 && <>
          <h4>Horas guardadas fuera del esquema actual</h4>
          <p className="field-note">Se conservan al resincronizar. Podés editarlas acá.</p>
          {historialFuera.map(item => campoHora({ key: item.procedimiento, label: item.procedimiento, tipo: 'hora' }))}
        </>}
      </>
    )}
  </section>
}

function ordenVisita(visita: string) {
  if (/\bcierre\b/i.test(visita)) return -2
  if (/\bextensi/i.test(visita) && /\binicio\b/i.test(visita)) return -1
  const explicita = visita.match(/\bV(\d+)\b/i)
  return explicita ? Number(explicita[1]) : 1e9
}

function prepararCaratulas(visits: Visit[], coordination: CoordinationItem[], asignaciones: { cita_id: string; codigo: string; visita?: string }[]) {
  const pares = visits.map(visit => {
    const identidad = identidadCita(visit, asignaciones)
    const medico = medicoLista(sanitizeMedicalText(visit.physician))
    return { visit, protocolo: identidad.protocolo, visita: identidad.visita, medico }
  }).sort((a, b) => Number(!a.medico) - Number(!b.medico) || a.medico.localeCompare(b.medico, 'es') || a.protocolo.localeCompare(b.protocolo, 'es') || (a.visit.jornada_id || '').localeCompare(b.visit.jornada_id || '', 'es') || (a.visit.jornada_orden || 0) - (b.visit.jornada_orden || 0) || ordenVisita(a.visita) - ordenVisita(b.visita) || (a.visit.participant_id || '').localeCompare(b.visit.participant_id || '', 'es'))
  return fetch(`${API}/api/clinical/caratulas/guias-jornada`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ visitas: pares.map(par => ({ protocolo: par.protocolo, visita: par.visita })) }) })
    .then(response => {
      if (!response.ok) throw new Error('guia')
      return response.json()
    })
    .then((filas: GuiaAplicada[]) => {
      if (!Array.isArray(filas) || filas.length !== pares.length) throw new Error('guia')
      const mapa: Record<string, GuiaAplicada> = {}
      const hojas: { nombre: string; id: string; protocolo: string; visita: string; medico: string; procedimientos: string[]; avisos: string[]; avisosEtiquetaCalendar: string[]; enfatizados: string[]; origen: 'esquemas' | 'calendar' | 'vacio' }[] = []
      const fuera: { nombre: string; id: string; protocolo: string; visita: string; motivo: string }[] = []
      const detalleCal: { nombre: string; id: string; protocolo: string; visita: string; detalle: string; tipo: 'retest' | 'calendar' }[] = []
      let retests = 0
      let otrasCal = 0
      function datosPaciente(par: typeof pares[number]) {
        return {
          nombre: sanitizeMedicalText(par.visit.participant_name || '').trim() || nombreLista(par.visit, coordination) || 'Sin nombre',
          id: (par.visit.participant_id || '').trim() || 'sin ID',
        }
      }
      function hojaOperativa(par: typeof pares[number], resuelta: GuiaAplicada, coord?: CoordinationItem) {
        const desdeEsquemas = Boolean(!resuelta.motivo && resuelta.cargado?.etiqueta !== 'calendar' && (resuelta.procedimientos || []).length > 0)
        const vista = componerVistaOperativa({
          procedimientosEsquemas: desdeEsquemas ? resuelta.procedimientos || [] : [],
          procedimientosCalendar: desdeEsquemas ? [] : (resuelta.procedimientos?.length ? resuelta.procedimientos : procedimientosDesdeCalendario(par.visit, coord)),
          avisosCalendar: alertasUtiles(par.visit, coord),
          motivoEsquemas: resuelta.motivo || '',
        })
        const identidadPar = identidadCita(par.visit, asignaciones)
        return {
          nombre: nombreLista(par.visit, coordination),
          id: par.visit.participant_id || 'ID sin informar',
          protocolo: par.protocolo,
          visita: etiquetaVisitaIdentidad(identidadPar),
          medico: par.medico,
          procedimientos: vista.procedimientos,
          avisos: vista.avisos,
          avisosEtiquetaCalendar: vista.avisosEtiquetaCalendar,
          enfatizados: vista.enfatizados,
          origen: vista.origen,
        }
      }
      pares.forEach((par, indice) => {
        const guia = filas[indice]
        const coord = coordination.find(item => item.participant_id === par.visit.participant_id && item.visit === par.visit.visit)
        const motivoCrudo = guia.motivo || ((guia.procedimientos || []).length === 0 ? 'Visita sin guía en Drive' : '')
        const cruda = { ...guia, motivo: motivoCrudo, procedimientos: guia.procedimientos || [] }
        const resuelta = resolverGuiaCalendario(par.visit, cruda, coord)
        mapa[par.visit.id] = resuelta
        const paciente = datosPaciente(par)
        if (resuelta.motivo) {
          const identidadPar = identidadCita(par.visit, asignaciones)
          fuera.push({ ...paciente, protocolo: par.protocolo, visita: etiquetaVisitaIdentidad(identidadPar), motivo: resuelta.motivo })
          const hoja = hojaOperativa(par, resuelta, coord)
          if (hoja.procedimientos.length || hoja.avisos.length) hojas.push(hoja)
        }
        else if (resuelta.cargado?.etiqueta === 'calendar') {
          const detalle = detalleCalendarioVisita(par.visit, coord) || (resuelta.procedimientos || []).join(' · ') || 'indicación operativa'
          const esRetest = itemsRetestCalendario(par.visit, coord).length > 0 || visitaSinEsquemaEsperado(textoOperativoVisita(par.visit, coord))
          const hoja = hojaOperativa(par, resuelta, coord)
          const visitaEtiqueta = hoja.visita
          if (esRetest) {
            retests += 1
            detalleCal.push({ ...paciente, protocolo: par.protocolo, visita: visitaEtiqueta, detalle, tipo: 'retest' })
            if (hoja.procedimientos.length || hoja.avisos.length) hojas.push(hoja)
          } else if (hoja.procedimientos.length || hoja.avisos.length) {
            otrasCal += 1
            detalleCal.push({ ...paciente, protocolo: par.protocolo, visita: visitaEtiqueta, detalle, tipo: 'calendar' })
            hojas.push(hoja)
          } else {
            otrasCal += 1
            detalleCal.push({ ...paciente, protocolo: par.protocolo, visita: visitaEtiqueta, detalle, tipo: 'calendar' })
          }
        } else {
          hojas.push(hojaOperativa(par, resuelta, coord))
        }
      })
      return { hojas, fuera, retests, otrasCal, detalleCal, mapa }
    })
}

function nombreLista(visit: Visit, coordination: CoordinationItem[]) {
  const coord = coordination.find(item => item.participant_id === visit.participant_id && item.visit === visit.visit)
  return nombreVisible(visit, coordination)
}

function EncabezadoParticipante({ nombre, id }: { nombre: string; id: string }) {
  return <>
    <h2 className="nombre-participante">{nombre || id}</h2>
    {nombre ? <p className="id-bajo">{id}</p> : null}
  </>
}

function VisitDetail({ visit, day, asignaciones, coordination, guia, pasos, horarios, llegadas, onPaso, onHorario, jornadaVisitas = [], guiasDia = {} }: { visit: Visit; day: string; asignaciones: { cita_id: string; codigo: string; visita?: string }[]; coordination: CoordinationItem[]; guia?: GuiaAplicada; pasos: PasoDia[]; horarios: HorarioDia[]; llegadas: LlegadaDia[]; onPaso: (fila: PasoDia) => void; onHorario: (fila: HorarioDia) => void; jornadaVisitas?: Visit[]; guiasDia?: Record<string, GuiaAplicada> }) {
  const [hojaAbierta, setHojaAbierta] = useState(false)
  const [avisoMedico, setAvisoMedico] = useState('')
  const bloques = jornadaVisitas.length > 1 ? jornadaVisitas : []
  if (bloques.length > 1) {
    const nombreMarco = sanitizeMedicalText(bloques[0].participant_name)
    return <div className="jornada-marco-detalle">
      <header className="jornada-marco-cabecera">
        <p className="eyebrow">JORNADA VINCULADA</p>
        <h2>{nombreMarco || 'Participante'}</h2>
        <p>Cierre W72 e Inicio V1 de extensión · cada bloque conserva su guía y sus registros</p>
      </header>
      {bloques.map(bloque => {
        const coord = coordination.find(item => item.participant_id === bloque.participant_id && item.visit === bloque.visit)
        return <section key={bloque.id} className="jornada-bloque">
          <h3>{etiquetaBloqueJornada(bloque)}{idExtensionPendiente(bloque) ? ' · ID pendiente' : ''}</h3>
          <p className="jornada-bloque-id">ID · {bloque.participant_id || 'pendiente de confirmación'}</p>
          <VisitDetail
            visit={bloque}
            day={day}
            asignaciones={asignaciones}
            coordination={coordination}
            guia={guiaParaVisita(bloque, guiasDia, coord)}
            pasos={pasos}
            horarios={horarios}
            llegadas={llegadas}
            onPaso={onPaso}
            onHorario={onHorario}
            jornadaVisitas={[bloque]}
            guiasDia={guiasDia}
          />
        </section>
      })}
    </div>
  }
  const physician = sanitizeMedicalText(visit.physician)
  const identidad = identidadCita(visit, asignaciones)
  const protocolo = identidad.protocolo
  const visita = identidad.visita
  const visitaEtiqueta = etiquetaVisitaIdentidad(identidad)
  const nombre = nombreLista(visit, coordination)
  const identificador = visit.participant_id || (idExtensionPendiente(visit) ? 'ID de extensión pendiente' : 'ID sin informar')
  const llegadaMarcada = horaHorario(horarios, visit.id, 'Llegada') || horaLlegada(llegadas, visit.participant_name) || horaLlegada(llegadas, nombre)
  const consultaMarcada = horaConsultaInicio(pasos, horarios, visit.id)
  const consultaFinMarcada = horaConsultaFin(horarios, visit.id)
  const ecgMarcado = horaEstado(pasos, horarios, visit.id, 'ecg', 'ECG')
  const labMarcado = horaEstado(pasos, horarios, visit.id, 'laboratorio', 'Laboratorio')
  const regresoMarcado = horaEstado(pasos, horarios, visit.id, 'regreso', 'Regreso al médico')
  const iwrsMarcado = horaEstado(pasos, horarios, visit.id, 'iwrs', 'IWRS')
  const iwrsPaso = Boolean(horaPaso(pasos, visit.id, 'iwrs'))
  const iwrsManualPendiente = iwrsHoraManualPendiente(pasos, horarios, visit.id)
  const definitivos = ordenarProcedimientos(horarios.filter(item => item.cita_id === visit.id))
  const coordDetalle = coordination.find(item => item.participant_id === visit.participant_id && item.visit === visit.visit)
  const guiaEfectiva = guiaParaVisita(visit, guia ? { [visit.id]: guia } : {}, coordDetalle)
  const guiaAplicable = Boolean(guiaEfectiva && !guiaEfectiva.motivo && (guiaEfectiva.procedimientos || []).length > 0)
  const caratulaImprimible = guiaAplicable || guiaEfectiva?.motivo === 'Procedimientos sin guía' || Boolean(guiaEfectiva?.cargado?.etiqueta === 'calendar' && (guiaEfectiva.procedimientos || []).length > 0)
  const screening = visit.screening_estado === 'vinculada'
    ? visit.screening_detalle
    : visit.screening_estado === 'ambigua'
      ? visit.screening_detalle
      : ''
  const plantilla = plantillaHoja(protocolo, visita)
  const nombresGuia = nombresDeGuia(visit, guiaEfectiva)
  const itemsGuiaDetalle = itemsDeGuia(visit, guiaEfectiva)
  const consentimientos = fusionarConsentimientos(analizarConsentimientosGuia(itemsGuiaDetalle), consentimientosDesdeCalendario(visit, coordDetalle))
  const avisosRepeticion = avisosRepeticionCalendario(visit, coordDetalle)
  const avisosCalendarCrudos = alertasUtiles(visit, coordDetalle)
  const desdeEsquemas = Boolean(guiaEfectiva && !guiaEfectiva.motivo && guiaEfectiva.cargado?.etiqueta !== 'calendar' && (guiaEfectiva.procedimientos || []).length > 0)
  const vistaOperativa = componerVistaOperativa({
    procedimientosEsquemas: desdeEsquemas ? guiaEfectiva?.procedimientos || [] : [],
    procedimientosCalendar: desdeEsquemas ? [] : (guiaEfectiva?.procedimientos?.length ? guiaEfectiva.procedimientos : procedimientosDesdeCalendario(visit, coordDetalle)),
    avisosCalendar: avisosCalendarCrudos,
    motivoEsquemas: guiaEfectiva?.motivo || guia?.motivo || '',
  })
  const procedimientosCaratula = vistaOperativa.procedimientos
  const avisosCalendar = vistaOperativa.avisos
  const etiquetarAvisosCalendar = new Set(vistaOperativa.avisosEtiquetaCalendar)
  const procsEnfatizados = vistaOperativa.enfatizados
  const caratulaConContenido = procedimientosCaratula.length > 0 || avisosCalendar.length > 0
  const retestItems = itemsRetestCalendario(visit, coordDetalle)
  const esRetest = retestItems.length > 0 || (guiaEfectiva?.cargado?.etiqueta === 'calendar' && visitaSinEsquemaEsperado(textoOperativoVisita(visit, coordDetalle)))
  const pideLabRetest = esRetest || corresponde(nombresGuia, 'laboratorio') || correspondeCalendario(visit, 'laboratorio', coordDetalle)
  const pideEcgRetest = corresponde(nombresGuia, 'ecg') || correspondeCalendario(visit, 'ecg', coordDetalle)
  const opcionalesGuia = opcionalesDesdeGuia(itemsGuiaDetalle)
  async function marcarMedico(paso: string) {
    setAvisoMedico('')
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' }, body: JSON.stringify({ fecha: day, cita_id: visit.id, paso, nombre: nombre || sanitizeMedicalText(visit.participant_name), etiqueta: `${protocolo} · ${visita}` }) })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAvisoMedico(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo registrar el paso')
      return
    }
    onPaso(cuerpo)
  }
  async function guardarHorario(procedimiento: string, hora = horaAhoraLocal()) {
    setAvisoMedico('')
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visit.id, procedimiento, hora }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAvisoMedico(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo guardar ${procedimiento}`)
      return false
    }
    onHorario(cuerpo)
    return true
  }
  async function firmarConsentimiento(alerta: ConsentimientoHallazgo) {
    const hora = horaAhoraLocal()
    const claves = clavesHorarioConsentimiento(alerta.texto)
    for (const clave of claves) {
      const ok = await guardarHorario(clave, hora)
      if (!ok) return
    }
  }
  async function deshacerHorario(procedimiento: string) {
    setAvisoMedico('')
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios/deshacer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
      body: JSON.stringify({ fecha: day, cita_id: visit.id, procedimiento }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAvisoMedico(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo deshacer ${procedimiento}`)
      return false
    }
    onHorario(cuerpo)
    return true
  }
  async function deshacerConsentimiento(alerta: ConsentimientoHallazgo) {
    if (!window.confirm(`¿Deshacer la firma de ${limpiarEtiquetaConsentimiento(alerta.texto)}?`)) return
    const claves = clavesHorarioConsentimiento(alerta.texto)
    for (const clave of claves) {
      const ok = await deshacerHorario(clave)
      if (!ok) return
    }
  }
  async function deshacerOpcional(texto: string) {
    if (!window.confirm(`¿Deshacer el registro de ${texto}?`)) return
    await deshacerHorario(texto)
  }
  function imprimirCaratula() {
    document.body.classList.add('print-caratula')
    window.print()
    document.body.classList.remove('print-caratula')
  }
  return <article className={`cover-sheet draft-sheet caratula-operativa${esRetest ? ' caratula-retest' : ''}`}>
    <p className="marca-caratula"><span className="page-no">Página 1 de 1</span></p>
    <header><p>CEMEDIC · {visitaEtiqueta}{esRetest ? ' · RETEST' : ''}</p><EncabezadoParticipante nombre={nombre} id={identificador} /></header>
    <dl className="draft-id">
      <div><dt>Protocolo</dt><dd>{protocolo}</dd></div>
      <div><dt>Visita</dt><dd>{visita}{esRetest ? ' · RETEST' : ''}</dd></div>
      {identidad.motivo ? <div><dt>Motivo</dt><dd>{identidad.motivo}</dd></div> : null}
      {identidad.referencia ? <div><dt>Calendar</dt><dd>{identidad.referencia}</dd></div> : null}
      <div><dt>Fecha</dt><dd>{formatCivil(day)}</dd></div>
      <div><dt>Médico</dt><dd>{physician || ' '}</dd></div>
    </dl>
    {avisosCalendar.length > 0 && <div className="avisos-calendario-visita">
      {avisosCalendar.map(aviso => {
        const etiquetar = etiquetarAvisosCalendar.has(aviso)
        return <p className={etiquetar ? 'alerta-fci-banner aviso-calendar' : 'alerta-fci-banner'} key={aviso}>
          {etiquetar ? <span className="etiqueta-aviso-calendar">Aviso de Calendar</span> : null}
          {etiquetar ? ' ' : null}{aviso}
        </p>
      })}
    </div>}
    {esRetest && <div className="retest-detalle agenda-retest">
      <p className="retest-titulo">RETEST · Laboratorio · visita no programada</p>
      <div className="retest-chips">{(retestItems.length ? retestItems : ['Laboratorio']).map(item => <span className="retest-chip" key={item}>{item}</span>)}</div>
      {avisosRepeticion.map(aviso => <p className="retest-aviso" key={aviso}>{aviso}</p>)}
    </div>}
    {procedimientosCaratula.length > 0 ? <ol className="procedimientos">{procedimientosCaratula.map(nombreProc => {
      const esFci = esNombreConsentimiento(nombreProc)
      const pasosFci = esFci ? etiquetasPasosConsentimiento(nombreProc) : []
      const detalleFci = pasosFci.length >= 2
        ? ` · Inicio ${horaClaveConsentimiento(horarios, visit.id, pasosFci[0].clave).hora || '—'} · Firma ${horaClaveConsentimiento(horarios, visit.id, pasosFci[1].clave).hora || '—'}`
        : ''
      return <li key={nombreProc} className={!esFci && procsEnfatizados.includes(nombreProc) ? 'proc-enfatizado' : undefined}>
        <span className="box" />{esFci ? tituloConsentimiento(nombreProc) : nombreProc}{detalleFci}
      </li>
    })}</ol> : <p className="sync-notice">{vistaOperativa.motivo || guiaEfectiva?.motivo || guia?.motivo || 'Consultando la guía de Drive.'}</p>}
    {vistaOperativa.origen === 'calendar' ? <p className="sync-notice">Según Calendar · sin esquema en ESQUEMAS</p> : null}
    {guiaAplicable && guiaEfectiva?.cargado?.seccion ? <p className="sync-notice">{guiaEfectiva.cargado.seccion}{guiaEfectiva.cargado.etiqueta === 'calendar' ? (esRetest ? ' · circuito completo · sin conflicto de guía' : ' · sin conflicto de guía') : ''}</p> : null}
    {screening && <p className="sync-notice">Screening y FCI: {screening}</p>}
    <section className="notas-operativas"><h3>Notas operativas</h3><span /><span /><span /></section>
    <div className="agenda-acciones-barra">
      <button className="primary cover-action" type="button" disabled={!caratulaImprimible && !caratulaConContenido} onClick={imprimirCaratula}>Imprimir carátula{esRetest ? ' · RETEST' : ''}</button>
    </div>
    <ProcedimientosConHorario visit={visit} day={day} pasos={pasos} horarios={horarios} llegadas={llegadas} guia={guiaEfectiva || guia} />
    {avisoPaso(pasos, visit.id, 'atencion') && <p className="sync-notice">{avisoPaso(pasos, visit.id, 'atencion')}</p>}
    <section className="acciones-medico solo-lectura">
      {consultaMarcada && <p className="confirmacion-paso">Inicio de atención médica · {consultaMarcada}</p>}
      {consultaFinMarcada && <p className="confirmacion-paso">Fin de atención médica · {consultaFinMarcada}</p>}
      {consultaFinMarcada && !labMarcado && <p className="confirmacion-paso">Listo para laboratorio</p>}
      {consultaFinMarcada && !iwrsPaso && !iwrsManualPendiente && <p className="confirmacion-paso">Listo para IWRS</p>}
      {iwrsManualPendiente && <p className="confirmacion-paso">Paso pendiente · hora manual registrada · {horaHorarioIwrs(horarios, visit.id)}</p>}
      {!esRetest && avisosRepeticion.map(aviso => <p className="alerta-fci-banner" key={aviso}>{aviso} · según Calendar</p>)}
      {consentimientos.hallazgos.map(alerta => {
        if (alerta.accion === 'revisar') {
          return <p className="alerta-fci-banner revision" key={`${alerta.etiqueta}|${alerta.texto}`}>
            {alerta.etiqueta} · {tituloConsentimiento(alerta.texto)}{alerta.condicion ? ` · ${alerta.condicion}` : ''}{alerta.opcional ? ' · opcional' : ''}
          </p>
        }
        if (alerta.accion !== 'firmar') return null
        const pasos = etiquetasPasosConsentimiento(alerta.texto)
        const titulo = tituloConsentimiento(alerta.texto)
        const firmado = consentimientoFirmado(horarios, visit.id, alerta.texto)
        const disc = discrepanciasConsentimiento(horarios, visit.id, alerta.texto)
        return <div key={`${alerta.texto}|bloque`}>
          <p className={firmado ? 'confirmacion-paso fci' : 'confirmacion-paso'}>
            {titulo}{alerta.opcional ? ' · opcional' : ''}{firmado ? ' · completo' : ': pendiente'}
          </p>
          {pasos.map(paso => {
            const hora = horaClaveConsentimiento(horarios, visit.id, paso.clave).hora
            return <p className={hora ? 'confirmacion-paso fci' : 'confirmacion-paso'} key={`${alerta.texto}|${paso.clave}`}>
              {paso.etiqueta}: {hora || 'Pendiente'}
            </p>
          })}
          {disc.map(aviso => <p className="alerta-fci-banner revision" key={`${alerta.texto}|disc|${aviso}`}>Revisar horarios · {aviso}</p>)}
        </div>
      })}
      {opcionalesGuia.map(item => {
        const hora = horaHorario(horarios, visit.id, item.texto)
        return <p className={hora ? 'confirmacion-paso' : ''} key={`agenda-opt-${item.texto}`}>Opcional · {item.texto}{hora ? ` · ${hora}` : ' · pendiente'}</p>
      })}
      {regresoMarcado && <p className="confirmacion-paso">Regreso al médico registrado · {regresoMarcado}</p>}
      {avisoPaso(pasos, visit.id, 'aplicada') && <p className="confirmacion-paso">{avisoPaso(pasos, visit.id, 'aplicada')}</p>}
      {avisoPaso(pasos, visit.id, 'dispensada') && <p className="confirmacion-paso">{avisoPaso(pasos, visit.id, 'dispensada')}</p>}
    </section>
    {(llegadaMarcada || ecgMarcado || labMarcado || iwrsPaso || iwrsManualPendiente) && <section className="avisos-operativos">
      {llegadaMarcada && <p className="aviso-operativo llegada">Paciente recibido · {llegadaMarcada}</p>}
      {ecgMarcado && <p className="aviso-operativo ecg">ECG realizado · {ecgMarcado}</p>}
      {labMarcado && <p className="aviso-operativo lab">Laboratorio realizado · {labMarcado}</p>}
      {iwrsPaso && <p className="aviso-operativo iwrs">Contacto con IWRS · {iwrsMarcado}</p>}
      {iwrsManualPendiente && <p className="aviso-operativo iwrs">Paso pendiente · hora manual registrada · {horaHorarioIwrs(horarios, visit.id)}</p>}
    </section>}
    <section className="horarios-lectura">
      <h3>Estado de la cita{esRetest ? ' · RETEST' : ''}</h3>
      <p className={llegadaMarcada ? 'estado-marcado' : ''}>Recepción del paciente: {llegadaMarcada || 'Sin llegada'}</p>
      <p className={consultaMarcada ? 'estado-marcado' : ''}>Inicio de atención médica: {consultaMarcada || 'Pendiente'}</p>
      <p className={consultaFinMarcada ? 'estado-marcado' : ''}>Fin de atención médica: {consultaFinMarcada || 'Pendiente'}</p>
      {pideLabRetest && <p className={labMarcado ? 'estado-marcado' : ''}>Laboratorio{esRetest ? ' · RETEST' : ''}{consultaFinMarcada && !labMarcado ? ' · listo para laboratorio' : ''}: {labMarcado || (consultaFinMarcada ? 'Listo para laboratorio' : 'Pendiente')}</p>}
      <p className={iwrsPaso || iwrsManualPendiente ? 'estado-marcado' : ''}>IWRS{iwrsManualPendiente ? ' · paso pendiente · hora manual registrada' : consultaFinMarcada && !iwrsPaso ? ' · listo para IWRS' : ''}: {iwrsMarcado || (consultaFinMarcada ? 'Listo para IWRS' : 'Sin marca')}</p>
      {pideEcgRetest && <p className={ecgMarcado ? 'estado-marcado' : ''}>ECG: {ecgMarcado || 'Pendiente'}</p>}
      {consentimientos.firmar.map(alerta => {
        const pasos = etiquetasPasosConsentimiento(alerta.texto)
        const titulo = tituloConsentimiento(alerta.texto)
        const firmado = consentimientoFirmado(horarios, visit.id, alerta.texto)
        return <p className={firmado ? 'estado-marcado' : ''} key={`estado-${alerta.texto}`}>
          {titulo}{alerta.opcional ? ' · opcional' : ''}: {pasos.map(paso => `${paso.etiqueta.split('·')[0].trim()} ${horaClaveConsentimiento(horarios, visit.id, paso.clave).hora || '—'}`).join(' · ')}
        </p>
      })}
      {consentimientos.revisar.map(alerta => (
        <p key={`estado-rev-${alerta.texto}`}>{alerta.etiqueta}: {tituloConsentimiento(alerta.texto)}{alerta.condicion ? ` · ${alerta.condicion}` : ''}</p>
      ))}
      {opcionalesGuia.map(item => {
        const hora = horaHorario(horarios, visit.id, item.texto)
        return <p className={hora ? 'estado-marcado' : ''} key={`estado-opt-${item.texto}`}>Opcional: {item.texto}{hora ? ` · ${hora}` : ' · pendiente'}</p>
      })}
      {maxParFciEn(definitivos) > 0 && etiquetasFciHasta(maxParFciEn(definitivos)).map(etiqueta => {
        const hora = horaHorario(horarios, visit.id, etiqueta)
        return hora ? <p className="estado-marcado" key={etiqueta}>{etiqueta}: {hora}</p> : null
      })}
      <p className={ecgMarcado ? 'estado-marcado' : ''}>ECG: {ecgMarcado || 'Sin marca'}</p>
      <p className={labMarcado ? 'estado-marcado' : ''}>Laboratorio: {labMarcado || 'Sin marca'}</p>
      <p className={regresoMarcado ? 'estado-marcado' : ''}>Regreso al médico: {regresoMarcado || 'Pendiente'}</p>
      <p className={iwrsPaso || iwrsManualPendiente ? 'estado-marcado' : ''}>IWRS{iwrsManualPendiente ? ' · paso pendiente · hora manual registrada' : ''}: {iwrsMarcado || 'Sin marca'}</p>
      <HorarioDefinitivo items={definitivos} />
    </section>
    <button className="secondary cover-action" type="button" onClick={() => setHojaAbierta(true)}>Ver hoja de trabajo</button>
    {hojaAbierta && <section className="hoja-agenda">
      {plantilla ? <HojaTrabajo procedimientos={[]} comparar={false} cita={{ participante: nombre ? `${nombre} · ${identificador}` : identificador, protocolo, visita, fecha: formatCivil(day), medico: physician || ' ' }} pie={pieHoja(plantilla)} /> : <p className="sync-notice">Hoja de trabajo pendiente</p>}
      {plantilla && <button className="secondary cover-action" type="button" onClick={() => { document.body.classList.add('print-hoja-cita'); window.print(); document.body.classList.remove('print-hoja-cita') }}>Imprimir hoja de trabajo</button>}
    </section>}
  </article>
}

export default App

