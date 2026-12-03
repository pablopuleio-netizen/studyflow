import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, ClipboardCheck, Filter, Printer, RefreshCw, Search, ShieldCheck, Users } from 'lucide-react'
import type { CoordinationItem, DayAgenda, Visit } from './types'
import { Auditoria } from './Auditoria'
import { RevisionFicticia } from './RevisionFicticia'
import { Clinica } from './Clinica'
import { UsuariosAdmin } from './UsuariosAdmin'
import { Caratulas, HojaTrabajo, HojasLista, camposHora, pieHoja, plantillaHoja, type VisitaDia } from './Caratulas'
import { medicalListText, sanitizeMedicalText } from './medicalView.js'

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

function modalidadVisible(valor: string) {
  if (/telef/i.test(valor || '')) return 'Telefónica'
  if (/presencial/i.test(valor || '')) return 'Presencial'
  return 'Sin definir'
}

function nombreVisible(visit: Visit, coordination: CoordinationItem[]) {
  const coord = coordination.find(item => item.participant_id === visit.participant_id && item.visit === visit.visit)
  const crudo = visit.participant_name || coord?.participant_name || ''
  const limpio = crudo.replace(/(?:\+?\d[\d\s().-]{6,}\d)/g, ' ').replace(/\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b/g, ' ').replace(/\s+/g, ' ').trim()
  return limpio || 'No informado'
}

function visitaVisible(texto: string) {
  if (/\blaboratorio\b/i.test(texto) && !/\bV\d+\b/i.test(texto)) return 'Laboratorio'
  return texto
}

function medicoLista(value: string) {
  const texto = value.trim()
  if (/^(no definido|sin m[eé]dico|sin asignar)$/i.test(texto)) return ''
  return texto
}

function alertasUtiles(visit: Visit, coord?: CoordinationItem) {
  const texto = [visit.visit, visit.window_status, visit.operational_type, ...(visit.calendar_indications || []), ...(visit.alerts || []).map(alerta => alerta.message), coord?.logistics_notes || ''].join(' \n ')
  const salida: string[] = []
  if (/fuera de ventana/i.test(texto)) salida.push('Fuera de ventana')
  if (/reconsent/i.test(texto)) salida.push('Revisar reconsentimiento')
  if (/\bdiscontinuar\b/i.test(texto)) salida.push('Revisar indicación de discontinuación')
  return salida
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
  return { protocolo, visita: visitaVisible(cruda.trim()) }
}

function visitasAgenda(visits: Visit[], coordination: CoordinationItem[], asignaciones: { cita_id: string; codigo: string; visita?: string }[] = []): VisitaDia[] {
  return visits.map(visit => {
    const coord = coordination.find(item => item.participant_id === visit.participant_id && item.visit === visit.visit)
    const identidad = identidadCita(visit, asignaciones)
    const id = (visit.participant_id || '').trim()
    const revisar = Boolean(id) && visit.identifier_status !== 'confirmado' && visit.identifier_status !== 'alfanumerico'
    return {
      citaId: visit.id,
      medico: medicoLista(visit.physician || ''),
      protocolo: identidad.protocolo,
      visita: identidad.visita,
      participante: id || 'ID sin informar',
      nombre: nombreVisible(visit, coordination),
      modalidad: modalidadVisible(visit.operational_modality || visit.modality || ''),
      discontinuado: /\bdiscontinuad[oa]\b/i.test([visit.visit, visit.operational_type, ...(visit.calendar_indications || [])].join(' ')),
      indicaciones: visit.calendar_indications || [],
      alertas: alertasUtiles(visit, coord),
      telefono: telefonoLista(visit, coordination),
      remis: remisLista(visit, coordination),
      nacimiento: nacimientoLista(visit),
      horarioCalendario: '',
      aviso: revisar ? 'ID en revisión' : '',
      auditoria: revisar ? `Identificador: ${visit.identifier_status || 'sin estado'}.` : '',
    }
  })
}

type GuiaCandidata = { config_id: string; documento: string; version: string; seccion: string; estado_guia: string; modificado?: string; resumen?: string[] }
type CoberturaFila = { protocolo: string; visita: string; cantidad: number; estado: string; candidatos: GuiaCandidata[]; seleccion: { config_id: string } | null }

function accionCobertura(estado: string) {
  if (estado === 'Protocolo sin vincular') return 'Buscar protocolo y guía'
  if (estado === 'Visita sin guía' || estado === 'Visita sin guía en Drive') return 'Buscar sección de la visita'
  if (estado === 'Guía pendiente de validación' || estado === 'Varios documentos posibles') return 'Revisar guía'
  return ''
}

function ordenPendiente(estado: string) {
  if (estado === 'Guía pendiente de validación') return 0
  if (estado === 'Visita sin guía') return 1
  if (estado === 'Protocolo sin vincular') return 2
  return 3
}

function formatCivil(iso: string) {
  const [year, month, day] = iso.slice(0, 10).split('-')
  return `${day}/${month}/${year}`
}

function CoberturaDrive({ filas }: { filas: CoberturaFila[] }) {
  const [abierta, setAbierta] = useState<string | null>(null)
  const [detalle, setDetalle] = useState<Record<string, { motivo: string; encontrados: GuiaCandidata[] }>>({})
  const ordenadas = [...comoLista<CoberturaFila>(filas)].filter(fila => fila.estado !== 'vinculada').sort((a, b) => ordenPendiente(a.estado) - ordenPendiente(b.estado) || a.protocolo.localeCompare(b.protocolo))
  function actuar(fila: CoberturaFila) {
    const clave = `${fila.protocolo}|${fila.visita}`
    setAbierta(clave)
    if (fila.estado === 'Guía pendiente de validación') {
      setDetalle(actual => ({ ...actual, [clave]: { motivo: '', encontrados: fila.candidatos } }))
      return
    }
    fetch(`${API}/api/clinical/caratulas/cobertura/buscar`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ protocolo: fila.protocolo, visita: fila.visita }),
    }).then(response => response.json()).then(resultado => setDetalle(actual => ({ ...actual, [clave]: resultado }))).catch(() => setDetalle(actual => ({ ...actual, [clave]: { motivo: 'No se pudo consultar los archivos de procedimientos.', encontrados: [] } })))
  }
  return <section className="audit-sheet">
    <h2>Cobertura de Drive</h2>
    <p>Primero los pendientes con una acción. Sin identificadores de participantes. La vigencia la confirma la SC.</p>
    {ordenadas.length === 0 && <p>No hay pendientes de vinculación para esta fecha. La coincidencia única de la carpeta operativa ya está en la lista diaria.</p>}
    {ordenadas.length > 0 && <table className="sc-table"><thead><tr><th>Protocolo</th><th>Visita</th><th>Visitas</th><th>Estado</th><th>Acción</th></tr></thead>
      <tbody>{ordenadas.map(fila => {
        const clave = `${fila.protocolo}|${fila.visita}`
        const accion = accionCobertura(fila.estado)
        const panel = abierta === clave ? detalle[clave] : null
        const guia = panel?.encontrados[0]
        return <tr key={clave}>
          <td>{fila.protocolo}</td>
          <td>{fila.visita}</td>
          <td>{fila.cantidad}</td>
          <td>{fila.estado}{fila.seleccion && <p>Alias confirmado</p>}</td>
          <td>
            {accion && <button type="button" onClick={() => actuar(fila)}>{accion}</button>}
            {panel && <div>
              {panel.motivo && <p>{panel.motivo}</p>}
              {guia && <div>
                <p>{guia.documento}</p>
                <p>Sección {guia.seccion}</p>
                <p>{guia.version}{guia.modificado ? ` · modificado ${guia.modificado}` : ''}</p>
                {guia.resumen && guia.resumen.length > 0 && <ol>{guia.resumen.map(item => <li key={item}>{item}</li>)}</ol>}
              </div>}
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
  const filas = visitas.flatMap(visita => (visita.alerts || []).filter(alerta => /verificar en coordinación/i.test(alerta.message)).map(alerta => ({ id: visita.id, texto: `${visita.protocol} · ${visita.visit}: ${alerta.message}` })))
  if (filas.length === 0) return null
  return <section className="audit-sheet">
    <h2>Visitas a verificar</h2>
    <p>El mismo evento menciona otra visita. No se cargó una segunda sección hasta confirmarlo.</p>
    {filas.map(fila => <p key={fila.id}>{fila.texto}</p>)}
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
    const sinVisita = !/\bV\d+\b/i.test(visita.visit || '')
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
    const visitaAsignada = alias && alias !== visita.visit ? alias : (/\bV\d+\b/i.test(visita.visit) ? visita.visit : alias)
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
      const sinVisita = !/\bV\d+\b/i.test(visita.visit || '')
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
    {pendientes.map(visita => <article key={visita.id}>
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
  const [view, setView] = useState<'agenda' | 'coordinacion' | 'recepcion' | 'laboratorio' | 'ecg' | 'clinica' | 'auditoria' | 'ficticios' | 'caratulas' | 'usuarios'>('agenda')
  const [masAbierto, setMasAbierto] = useState(false)
  const [llegadas, setLlegadas] = useState<LlegadaDia[]>([])
  const [pasos, setPasos] = useState<PasoDia[]>([])
  const [horarios, setHorarios] = useState<HorarioDia[]>([])
  const [sesion, setSesion] = useState<{ nombre: string; vista_general: boolean; es_administrador?: boolean; roles?: string[] } | null>(null)
  const [medicos, setMedicos] = useState<string[]>([])
  const [medicoElegido, setMedicoElegido] = useState('')
  const [listaAbierta, setListaAbierta] = useState(false)
  const [procedimientosDia, setProcedimientosDia] = useState<string[]>([])
  const [guiasDia, setGuiasDia] = useState<Record<string, GuiaAplicada>>({})
  const [diaGuia, setDiaGuia] = useState('')
  const [guiaRevision, setGuiaRevision] = useState(0)
  const diaRef = useRef(day)
  const guiaToken = useRef(0)
  diaRef.current = day
  const [cobertura, setCobertura] = useState<CoberturaFila[]>([])
  const [asignacionesDia, setAsignacionesDia] = useState<{ cita_id: string; codigo: string }[]>([])
  const [coordination, setCoordination] = useState<CoordinationItem[]>([])
  const [lote, setLote] = useState<{ nombre: string; id: string; protocolo: string; visita: string; medico: string; procedimientos: string[] }[]>([])
  const [resumenLote, setResumenLote] = useState<{ listas: number; fuera: { protocolo: string; visita: string; motivo: string }[] } | null>(null)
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
    if (view !== 'coordinacion' && !listaAbierta) return
    fetch(`${API}/api/clinical/caratulas/asignaciones-cita?fecha=${day}`, { headers: { 'X-Usuario-Id': '1' } })
      .then(async response => response.ok ? response.json() : [])
      .then(filas => setAsignacionesDia(comoLista<{ cita_id: string; codigo: string }>(filas)))
      .catch(() => setAsignacionesDia([]))
  }, [view, day, listaAbierta])

  useEffect(() => {
    if (view !== 'coordinacion' || agenda.date !== day) return
    const pares = [...agenda.visits.reduce((mapa, visita) => {
      const numero = ((visita.visit || '').match(/\bV\d+\b/i) || [visita.visit || 'V?'])[0].toUpperCase()
      const clave = `${visita.protocol}|${numero}`
      const actual = mapa.get(clave) || { protocolo: visita.protocol, visita: numero, cantidad: 0 }
      actual.cantidad += 1
      mapa.set(clave, actual)
      return mapa
    }, new Map<string, { protocolo: string; visita: string; cantidad: number }>()).values()]
    fetch(`${API}/api/clinical/caratulas/cobertura`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ pares }),
    }).then(async response => response.ok ? response.json() : [])
      .then(filas => setCobertura(comoLista<CoberturaFila>(filas)))
      .catch(() => setCobertura([]))
  }, [view, agenda.visits, agenda.date, day])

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
    ]).then(([fila, lista]: [{ nombre: string; vista_general: boolean; es_administrador?: boolean; roles?: string[] } | null, { medicos: string[] }]) => {
      if (!fila || typeof fila.nombre !== 'string') {
        setSesion(null)
        return
      }
      setSesion(fila)
      setMedicos(lista.medicos || [])
      const general = Boolean(fila.vista_general || fila.es_administrador || fila.roles?.includes('administrador') || fila.roles?.includes('coordinador'))
      if (general) setMedicoElegido('')
      else if ((lista.medicos || []).includes(fila.nombre)) setMedicoElegido(fila.nombre)
    }).catch(() => setSesion(null))
  }, [])

  const esAdministrador = Boolean(sesion?.es_administrador || sesion?.roles?.includes('administrador'))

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
        setResumenLote({ listas: 0, fuera: [] })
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
        setResumenLote({ listas: preparado.hojas.length, fuera: preparado.fuera })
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
      Promise.all([
        fetch(`${API}/api/clinical/llegadas?fecha=${day}`, opts).then(respuesta => respuesta.ok ? respuesta.json() : { llegadas: [] }).catch(() => ({ llegadas: [] })),
        fetch(`${API}/api/clinical/llegadas/pasos?fecha=${day}`, opts).then(respuesta => respuesta.ok ? respuesta.json() : { pasos: [] }).catch(() => ({ pasos: [] })),
        fetch(`${API}/api/clinical/llegadas/horarios?fecha=${day}`, opts).then(respuesta => respuesta.ok ? respuesta.json() : { horarios: [] }).catch(() => ({ horarios: [] })),
      ]).then(([llegadasDatos, pasosDatos, horariosDatos]) => {
        if (!activo || ac.signal.aborted) return
        setLlegadas(llegadasDatos.llegadas || [])
        setPasos(pasosDatos.pasos || [])
        setHorarios(horariosDatos.horarios || [])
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
        <button className={view === 'agenda' ? 'active' : ''} onClick={() => setView('agenda')}><CalendarDays size={18}/> Agenda</button>
        <button className={view === 'recepcion' ? 'active' : ''} onClick={() => setView('recepcion')}>Recepción</button>
        <button className={view === 'laboratorio' ? 'active' : ''} onClick={() => setView('laboratorio')}>Laboratorio</button>
        <button className={view === 'ecg' ? 'active' : ''} onClick={() => setView('ecg')}>ECG</button>
        <button className={view === 'coordinacion' ? 'active' : ''} onClick={() => setView('coordinacion')}><Users size={18}/> Coordinación</button>
        {esAdministrador && <button className={view === 'usuarios' ? 'active' : ''} onClick={() => setView('usuarios')} type="button">Usuarios</button>}
        <span className="mas">
          <button className={['clinica', 'auditoria', 'ficticios', 'caratulas'].includes(view) ? 'active' : ''} type="button" onClick={() => setMasAbierto(abierto => !abierto)}>Más</button>
          {masAbierto && <span className="mas-menu">
            <button type="button" onClick={() => { setView('clinica'); setMasAbierto(false) }}><ShieldCheck size={16}/> Clínica</button>
            <button type="button" onClick={() => { setView('auditoria'); setMasAbierto(false) }}><ClipboardCheck size={16}/> Auditoría</button>
            <button type="button" onClick={() => { setView('ficticios'); setMasAbierto(false) }}>Ejemplos</button>
            <button type="button" onClick={() => { setView('caratulas'); setMasAbierto(false) }}>Carátulas</button>
          </span>}
        </span>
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
            <label className="medico-selector">Médico
              <select aria-label="Médico" value={medicoElegido} onChange={evento => setMedicoElegido(evento.target.value)}>
                <option value="">Todos</option>
                {medicos.map(nombre => <option key={nombre} value={nombre}>{nombre}</option>)}
              </select>
            </label>
            <button className="secondary" type="button" onClick={imprimirLote} disabled={diaGuia !== day || !resumenLote || resumenLote.listas === 0}>Imprimir todas las carátulas del día</button>
          </div>
          <button className="secondary" onClick={syncCalendar} disabled={syncing}><RefreshCw size={17}/> {syncing ? 'Sincronizando' : 'Sincronizar'}</button>
          <button className="secondary" onClick={loadSaved} disabled={syncing}>Cargar archivo guardado</button>
        </div>
      </section>
      <p className="sync-notice">Sincronización: {syncStatus}. {lastSync ? `Última: ${new Date(lastSync).toLocaleString('es-AR')}.` : 'Sin sincronización guardada.'}</p>
      {diaGuia === day && resumenLote && <p className="sync-notice">{agenda.visits.length} citas · {resumenLote.listas} carátulas listas · <button type="button" className="linkish" onClick={() => setView('coordinacion')}>{resumenLote.fuera.length} pendiente{resumenLote.fuera.length === 1 ? '' : 's'}</button></p>}
      {diaGuia === day && resumenLote && resumenLote.fuera.length > 0 && <p className="sync-notice">{resumenLote.fuera.map(cita => `${cita.protocolo} · ${cita.visita}: ${cita.motivo}.`).join(' ')}</p>}
      {medicoElegido && medicoElegido !== sesion?.nombre && <p className="sync-notice">Cubriendo a {medicoElegido}</p>}
      {notice && <p className="sync-notice">{notice}</p>}
      {syncErrors.map(error => <p key={error} className="sync-notice">{error}</p>)}

      <section className="metrics">
        <div><span className="metric-icon blue"><Users/></span><p>Visitas del día<strong>{jornada.length}</strong></p></div>
      </section>

      <section className="workspace">
        <aside className="visit-list">
          <div className="list-tools"><div className="search"><Search size={17}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Buscar participante o protocolo"/></div><button title="Filtros"><Filter size={18}/></button></div>
          <div className="list-label"><span>{visits.length} visitas</span><small>Orden: médico y protocolo</small></div>
          {!loading && agenda.date === day && day !== '2099-01-01' && jornada.length === 0 && <p className="empty">No hay visitas</p>}
          {!loading && agenda.date === day && jornada.length > 0 && visits.length === 0 && <p className="empty">Ninguna visita coincide con la búsqueda.</p>}
          {(loading || agenda.date !== day) && <p className="empty">Cargando visitas</p>}
          {(day === '2099-01-01' || !loading) && citasVisibles(visitasDelDia(day, visits)).map(v => {
            const horaRec = horaHorario(horarios, v.id, 'Llegada') || horaLlegada(llegadas, v.participant_name)
            const horaConsulta = horaEstado(pasos, horarios, v.id, 'consulta', 'Consulta inicial')
            const horaEcg = horaEstado(pasos, horarios, v.id, 'ecg', 'ECG')
            const horaLab = horaEstado(pasos, horarios, v.id, 'laboratorio', 'Laboratorio')
            const horaRegreso = horaEstado(pasos, horarios, v.id, 'regreso', 'Regreso al médico')
            const horaIwrs = horaEstado(pasos, horarios, v.id, 'iwrs', 'IWRS')
            const fciVisita = ordenarProcedimientos(horarios.filter(item => item.cita_id === v.id && esCampoFci(item.procedimiento)))
            return <div key={v.id} className={`visit-card ${selected?.id === v.id ? 'selected' : ''} ${horaRec ? 'llegado' : ''} ${horaLab ? 'lab-ok' : ''} ${horaEcg ? 'ecg-ok' : ''} ${horaIwrs ? 'iwrs-ok' : ''}`} onClick={() => setSelected(v)}>
            <span className="visit-main" data-medical-list={medicalListText(v)}><strong>{sanitizeMedicalText(v.participant_name)}</strong><b>{v.protocol}</b><small>{v.participant_id} · {sanitizeMedicalText(v.visit || v.operational_type || '').replace(/\s*[—-]\s*pendiente de validar/gi, '')}</small></span>
            <span className="visit-meta"><em>{sanitizeMedicalText(v.physician)}</em><small>{v.operational_modality || v.modality}</small><small>{formatCivil(day)}</small>{horaRec && <small className="marca-ok">Llegó · {horaRec}</small>}{horaConsulta && <small className="marca-ok">Consulta · {horaConsulta}</small>}{fciVisita.map(item => <small className="marca-ok" key={item.procedimiento}>{item.procedimiento} · {item.hora}</small>)}{horaEcg && <small className="marca-ok">ECG · {horaEcg}</small>}{horaLab && <small className="marca-ok">Lab · {horaLab}</small>}{horaRegreso && <small className="marca-ok">Regreso · {horaRegreso}</small>}{horaIwrs && <small className="marca-ok">IWRS · {horaIwrs}</small>}{(v.alerts || []).length > 0 && <small>{(v.alerts || []).length} alerta{(v.alerts || []).length === 1 ? '' : 's'}</small>}</span><ChevronRight size={18}/>
          </div>
          })}
        </aside>

        <section className="detail">
          {selected && jornada.some(visita => visita.id === selected.id) ? <VisitDetail visit={selected} day={day} asignaciones={asignacionesDia} coordination={coordination} guia={diaGuia === day ? guiasDia[selected.id] : undefined} pasos={pasos} horarios={horarios} llegadas={llegadas} cubreA={medicoElegido} onPaso={fila => setPasos(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso)), fila])} /> : <div className="empty">{loading || agenda.date !== day ? 'Cargando visitas' : jornada.length === 0 ? 'No hay visitas' : 'Seleccioná una visita.'}</div>}
        </section>
      </section>
      {listaAbierta && view === 'agenda' && <section className="lista-agenda">
        <p>
          <button className="secondary" type="button" onClick={() => setListaAbierta(false)}>Volver a la agenda</button>
          <button className="secondary" type="button" onClick={imprimirLista}>Imprimir lista diaria</button>
        </p>
        <HojasLista visitas={visitasAgenda(jornada, coordination, asignacionesDia).map(visita => {
          const guia = diaGuia === day && visita.citaId ? guiasDia[visita.citaId] : undefined
          if (!guia) return visita
          return { ...visita, motivo: guia.motivo, procedimientos: guia.procedimientos, items: guia.items, cargado: guia.cargado, auditoria: [visita.auditoria, guia.auditoria].filter(Boolean).join(' ') }
        })} procedimientos={procedimientosDia} fecha={formatCivil(day)} />
        <section className="lista-auditoria">
          <h2>Auditoría de la vinculación</h2>
          {visitasAgenda(jornada, coordination, asignacionesDia).map(visita => {
            const guia = diaGuia === day && visita.citaId ? guiasDia[visita.citaId] : undefined
            const seccion = guia?.cargado?.seccion || guia?.motivo || guia?.auditoria || visita.auditoria || 'Sin respuesta de la guía.'
            return <p key={visita.citaId || `${visita.protocolo}|${visita.visita}`}>{visita.protocolo} · {visita.visita}: {seccion}</p>
          })}
        </section>
      </section>}
    </main>
    <section className={view === 'coordinacion' ? 'coordination' : 'coordination hidden-view'}>
      <div className="page-heading">
        <div><p className="eyebrow">COORDINACIÓN</p><h1>{formatHeading(day)}</h1><p>Pendientes del día y logística interna. La carátula médica no se imprime desde aquí.</p></div>
        <div className="heading-actions">
          <div className="date-nav">
            <button className="secondary" onClick={() => setDay(current => shiftDate(current, -1))}><ChevronLeft size={17}/> Día anterior</button>
            <button className="secondary" onClick={() => setDay(isoDate(new Date()))}>Hoy</button>
            <input type="date" value={day} onChange={event => setDay(event.target.value)} aria-label="Fecha de la agenda"/>
            <button className="secondary" onClick={() => setDay(current => shiftDate(current, 1))}>Día siguiente <ChevronRight size={17}/></button>
            <button className="secondary" type="button" onClick={() => abrirLista()}>Ver lista de trabajo del día</button>
          </div>
          <button className="secondary" type="button" onClick={imprimirLista}><Printer size={17}/> Imprimir lista diaria</button>
        </div>
      </div>
      <p className="sc-banner">Uso interno confidencial</p>
      {listaAbierta && <section className="lista-agenda">
        <p>
          <button className="secondary" type="button" onClick={() => setListaAbierta(false)}>Volver a coordinación</button>
          <button className="secondary" type="button" onClick={imprimirLista}>Imprimir lista diaria</button>
        </p>
        <HojasLista visitas={visitasAgenda(jornada, coordination, asignacionesDia).map(visita => {
          const guia = diaGuia === day && visita.citaId ? guiasDia[visita.citaId] : undefined
          if (!guia) return visita
          return { ...visita, motivo: guia.motivo, procedimientos: guia.procedimientos, items: guia.items, cargado: guia.cargado, auditoria: [visita.auditoria, guia.auditoria].filter(Boolean).join(' ') }
        })} procedimientos={procedimientosDia} fecha={formatCivil(day)} />
      </section>}
      <CoberturaDrive filas={cobertura} />
      <ExcepcionesCita visitas={jornada} fecha={day} asignaciones={asignacionesDia} onCambio={() => abrirLista()} />
      <VisitasAVerificar visitas={jornada} />
      <AsignarProtocolo visitas={jornada} fecha={day} asignaciones={asignacionesDia} onCambio={filas => { setAsignacionesDia(filas); setGuiaRevision(valor => valor + 1) }} />
      <h2>Logística del día</h2>
      <h2>Pasos de las citas</h2>
      <PasosCoordinacion day={day} visitas={visitasDelDia(day, jornada)} llegadas={llegadas} pasos={pasos} horarios={horarios} onPaso={fila => setPasos(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso)), fila])} onHorario={fila => setHorarios(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.procedimiento === fila.procedimiento)), fila])} />
      {coordination.length === 0 && <p className="empty">No hay datos de logística para este día. Sincronizá la agenda para cargarlos.</p>}
      {coordination.length > 0 && <table className="sc-table"><thead><tr><th>Participante</th><th>Llegada</th><th>Estudio</th><th>Visita o actividad</th><th>Teléfono</th><th>Domicilio</th><th>REMIS</th><th>Modalidad</th><th>Médico</th><th>Logística</th><th>Contacto</th><th>Screening</th></tr></thead>
        <tbody>{coordination.map((item, index) => {
          const rowId = `${item.participant_id}-${index}`
          return <tr key={rowId}><td><strong>{item.participant_name}</strong><small>{item.participant_id}</small></td><td>{avisoLlegada(llegadas, item.participant_name) || 'Sin llegada'}</td><td>{item.protocol}</td><td>{item.visit}</td><td>{revealed === rowId ? (item.phone || 'No informado') : maskPhone(item.phone)} <button type="button" className="secondary" onClick={() => setRevealed(current => current === rowId ? null : rowId)}>{revealed === rowId ? 'Ocultar' : 'Mostrar'}</button></td><td>{item.address || 'No informado'}</td><td>{remisLabel(item.remis)}</td><td>{item.operational_modality}</td><td>{item.physician}</td><td>{item.logistics_notes || 'Sin observaciones'}</td><td>{item.contact_status}</td><td>{item.screening || '—'}</td></tr>
        })}</tbody></table>}
    </section>
    {view === 'recepcion' && <Recepcion day={day} visitas={visitasDelDia(day, jornada)} llegadas={llegadas} onMarcada={fila => setLlegadas(actual => [...actual.filter(item => item.paciente !== fila.paciente), fila])} onDeshecha={paciente => setLlegadas(actual => actual.filter(item => item.paciente !== paciente))} />}
    {view === 'laboratorio' && <PasosVista titulo="LABORATORIO" paso="laboratorio" accion="Pasó por Laboratorio" day={day} visitas={visitasDelDia(day, jornada)} pasos={pasos} llegadas={llegadas} horarios={horarios} onMarcado={fila => setPasos(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso)), fila])} />}
    {view === 'ecg' && <PasosVista titulo="ECG" paso="ecg" accion="Pasó por ECG" day={day} visitas={visitasDelDia(day, jornada)} pasos={pasos} horarios={horarios} onMarcado={fila => setPasos(actual => [...actual.filter(item => !(item.cita_id === fila.cita_id && item.paso === fila.paso)), fila])} />}
    {view === 'clinica' && <Clinica />}
    {view === 'auditoria' && <Auditoria />}
    {view === 'ficticios' && <RevisionFicticia />}
    {view === 'caratulas' && <Caratulas />}
    {view === 'usuarios' && esAdministrador && <UsuariosAdmin />}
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
        <ol className="procedimientos">{hoja.procedimientos.map(nombre => <li key={nombre}><span className="box" />{nombre}</li>)}</ol>
        <section className="notas-operativas"><h3>Notas operativas</h3><span /><span /><span /></section>
      </article>)}
    </div>
  </div>
}

type LlegadaDia = { paciente: string; nombre: string; fecha: string; hora: string; aviso: string }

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

function horaEstado(pasos: PasoDia[], horarios: HorarioDia[], citaId: string, paso: string, etiqueta: string) {
  return horaHorario(horarios, citaId, etiqueta) || horaPaso(pasos, citaId, paso)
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
  if (/^Llegada$/i.test(n)) return 10
  if (/^Consulta inicial$/i.test(n)) return 20
  const fciInicio = n.match(/^FCI Inicio(?:\s+(\d+))?$/i)
  if (fciInicio) return 30 + (Number(fciInicio[1] || 1) - 1) * 2
  const fciFirma = n.match(/^FCI Firma(?:\s+(\d+))?$/i)
  if (fciFirma) return 31 + (Number(fciFirma[1] || 1) - 1) * 2
  if (/^ECG$/i.test(n)) return 100
  if (/^Laboratorio$/i.test(n)) return 110
  if (/^Regreso al médico$/i.test(n)) return 120
  if (/^IWRS$/i.test(n)) return 130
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
  ]
}

function Recepcion({ day, visitas, llegadas, onMarcada, onDeshecha }: { day: string; visitas: Visit[]; llegadas: LlegadaDia[]; onMarcada: (fila: LlegadaDia) => void; onDeshecha: (paciente: string) => void }) {
  const grupos = new Map<string, Visit[]>()
  for (const visita of visitas) {
    const clave = clavePaciente(visita.participant_name)
    grupos.set(clave, [...(grupos.get(clave) || []), visita])
  }
  const orden = [...grupos.entries()].sort((a, b) => (a[1][0].participant_name || '').localeCompare(b[1][0].participant_name || '', 'es'))
  async function marcar(clave: string, nombre: string) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ fecha: day, paciente: clave, nombre }) })
    if (respuesta.ok) onMarcada(await respuesta.json())
  }
  async function deshacer(clave: string, nombre: string) {
    if (!window.confirm(`¿Deshacer la llegada de ${nombre}? Se quita en todas sus citas de este día.`)) return
    const respuesta = await fetch(`${API}/api/clinical/llegadas/deshacer`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ fecha: day, paciente: clave }) })
    if (respuesta.ok) onDeshecha(clave)
  }
  return <section className="clinical">
    <p className="eyebrow">RECEPCIÓN</p>
    <h1>{formatHeading(day)}</h1>
    <p>Una llegada por paciente y día. No indica que un procedimiento ya se realizó.</p>
    {orden.length === 0 && <p className="empty">No hay pacientes para esta fecha.</p>}
    <div className="filas-operativas">{orden.map(([clave, citas]) => {
      const fila = llegadas.find(item => item.paciente === clave)
      const aviso = fila?.aviso
      return <div className={`visit-card fila-operativa ${fila ? 'llegado' : ''}`} key={clave}>
        <span className="visit-main"><strong>{sanitizeMedicalText(citas[0].participant_name)}</strong><b>{citas[0].protocol}</b><small>{citas.map(cita => cita.visit).join(' · ')}</small></span>
        <span className="visit-meta"><small className={fila ? 'marca-ok' : ''}>{aviso || 'Sin llegada'}</small></span>
        {aviso ? <button type="button" className="secondary" onClick={() => deshacer(clave, sanitizeMedicalText(citas[0].participant_name))}>Deshacer llegada</button> : <button type="button" className="secondary" onClick={() => marcar(clave, sanitizeMedicalText(citas[0].participant_name))}>Marcar llegada</button>}
      </div>
    })}</div>
  </section>
}

type PasoDia = { cita_id: string; paso: string; nombre: string; etiqueta: string; hora: string; usuario_id: number; aviso: string }

function avisoPaso(pasos: PasoDia[], citaId: string, paso: string) {
  const fila = pasos.find(item => item.cita_id === citaId && item.paso === paso)
  return fila ? `${fila.aviso} · usuario ${fila.usuario_id}` : ''
}

function PasosVista({ titulo, paso, accion, day, visitas, pasos, llegadas = [], horarios = [], onMarcado }: { titulo: string; paso: string; accion: string; day: string; visitas: Visit[]; pasos: PasoDia[]; llegadas?: LlegadaDia[]; horarios?: HorarioDia[]; onMarcado: (fila: PasoDia) => void }) {
  const orden = [...visitas].sort((a, b) => (a.participant_name || '').localeCompare(b.participant_name || '', 'es') || (a.visit || '').localeCompare(b.visit || '', 'es'))
  async function marcar(visita: Visit) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ fecha: day, cita_id: visita.id, paso, nombre: sanitizeMedicalText(visita.participant_name), etiqueta: `${visita.protocol} · ${visita.visit}` }) })
    if (respuesta.ok) onMarcado(await respuesta.json())
  }
  return <section className="clinical">
    <p className="eyebrow">{titulo}</p>
    <h1>{formatHeading(day)}</h1>
    <div className="filas-operativas">{orden.map(visita => {
      const marca = pasos.find(item => item.cita_id === visita.id && item.paso === paso)
      const definitivos = horarios.filter(item => item.cita_id === visita.id)
      return <div className={`visit-card fila-operativa ${marca ? (paso === 'ecg' ? 'ecg-ok' : 'lab-ok') : ''}`} key={visita.id}>
        <span className="visit-main"><strong>{sanitizeMedicalText(visita.participant_name)}</strong><b>{visita.protocol}</b><small>{visita.visit}</small><HorarioDefinitivo items={definitivos} /></span>
        <span className="visit-meta"><small>{avisoLlegada(llegadas, visita.participant_name)}</small><small className={marca ? 'marca-ok' : ''}>{marca ? `Completado · ${marca.hora}` : 'Pendiente'}</small></span>
        {marca ? <p className={`aviso-operativo ${paso === 'ecg' ? 'ecg' : 'lab'}`}>{accion} a las {marca.hora}</p> : <button type="button" className="secondary" onClick={() => marcar(visita)}>Marcar paso</button>}
      </div>
    })}</div>
    {orden.length === 0 && <p className="empty">No hay citas para esta fecha.</p>}
  </section>
}

type HorarioDia = { cita_id: string; procedimiento: string; hora: string; usuario_id: number }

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

function corresponde(nombres: string[], paso: string) {
  const texto = nombres.join(' ').toLocaleLowerCase('es')
  if (paso === 'laboratorio') return /extracci|labo/.test(texto)
  if (paso === 'ecg') return /\becg\b/.test(texto)
  if (paso === 'iwrs') return /iwrs/.test(texto)
  if (paso === 'aplicada') return /aplicaci|administraci/.test(texto)
  if (paso === 'dispensada') return /dispens/.test(texto)
  return paso === 'consulta' || paso === 'regreso'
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

function PasosCoordinacion({ day, visitas, llegadas, pasos, horarios, onPaso, onHorario }: { day: string; visitas: Visit[]; llegadas: LlegadaDia[]; pasos: PasoDia[]; horarios: HorarioDia[]; onPaso: (fila: PasoDia) => void; onHorario: (fila: HorarioDia) => void }) {
  const [abierta, setAbierta] = useState<string | null>(null)
  const editorRef = useRef<HTMLTableRowElement | null>(null)
  useEffect(() => {
    if (!abierta || !editorRef.current) return
    editorRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [abierta])
  if (visitas.length === 0) return <p className="empty">No hay citas para mostrar los pasos.</p>
  async function marcar(visita: Visit, paso: string, hora?: string) {
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ fecha: day, cita_id: visita.id, paso, hora, nombre: sanitizeMedicalText(visita.participant_name), etiqueta: `${visita.protocol} · ${visita.visit}` }) })
    if (respuesta.ok) onPaso(await respuesta.json())
  }
  const ordenadas = [...visitas].sort((a, b) => (a.participant_name || '').localeCompare(b.participant_name || '', 'es') || (a.id || '').localeCompare(b.id || ''))
  const columnasFci = etiquetasFciHasta(Math.max(1, maxParFciEn(horarios, ordenadas.map(v => v.id))))
  const columnasPaso = [
    { clave: 'consulta', etiqueta: 'Consulta inicial', clase: 'consulta', vacio: 'Pendiente' },
    ...columnasFci.map(etiqueta => ({ clave: '', etiqueta, clase: 'consulta', vacio: 'Sin marca', soloHorario: true as const })),
    { clave: 'ecg', etiqueta: 'ECG', clase: 'ecg', vacio: 'Sin marca' },
    { clave: 'laboratorio', etiqueta: 'Laboratorio', clase: 'lab', vacio: 'Sin marca' },
    { clave: 'regreso', etiqueta: 'Regreso al médico', clase: 'regreso', vacio: 'Pendiente' },
    { clave: 'iwrs', etiqueta: 'IWRS', clase: 'iwrs', vacio: 'Sin marca' },
  ]
  const colSpanEditor = 3 + columnasPaso.length + 2
  return <table className="sc-table"><thead><tr><th>Paciente</th><th>Cita</th><th>Llegada</th>{columnasPaso.map(col => <th key={col.etiqueta}>{col.etiqueta}</th>)}<th>Medicación</th><th></th></tr></thead>
    <tbody>{ordenadas.map(visita => {
      const editando = abierta === visita.id
      return <Fragment key={visita.id}>
        <tr>
          <td>{sanitizeMedicalText(visita.participant_name)}</td>
          <td>{visita.protocol} · {visita.visit}</td>
          <td className={(horaHorario(horarios, visita.id, 'Llegada') || horaLlegada(llegadas, visita.participant_name)) ? 'estado-marcado' : ''}>{horaHorario(horarios, visita.id, 'Llegada') || avisoLlegada(llegadas, visita.participant_name) || 'Sin llegada'}</td>
          {columnasPaso.map(col => {
            const hora = 'soloHorario' in col && col.soloHorario
              ? horaHorario(horarios, visita.id, col.etiqueta)
              : horaEstado(pasos, horarios, visita.id, col.clave, col.etiqueta)
            return <td key={col.etiqueta} className={hora ? 'estado-marcado' : ''}>
              {hora ? <span className={`aviso-operativo inline ${col.clase}`}>{hora}</span> : col.vacio}
              {col.clave === 'iwrs' && !hora && <button type="button" className="secondary" onClick={() => marcar(visita, 'iwrs')}>IWRS completado</button>}
              {col.clave === 'iwrs' && hora && <p className="aviso-operativo iwrs">IWRS completado a las {hora}</p>}
            </td>
          })}
          <td>{celdaMedicacion(visita, pasos)}</td>
          <td><button type="button" className="secondary" onClick={() => setAbierta(actual => actual === visita.id ? null : visita.id)}>{editando ? 'Cerrar edición' : 'Editar visita'}</button></td>
        </tr>
        {editando && <tr className="editar-visita-fila" ref={editorRef}>
          <td colSpan={colSpanEditor}>
            <EditarVisita day={day} visita={visita} llegadas={llegadas} pasos={pasos} horarios={horarios} onHorario={onHorario} />
          </td>
        </tr>}
      </Fragment>
    })}</tbody></table>
}

function EditarVisita({ day, visita, llegadas, pasos, horarios, onHorario }: { day: string; visita: Visit; llegadas: LlegadaDia[]; pasos: PasoDia[]; horarios: HorarioDia[]; onHorario: (fila: HorarioDia) => void }) {
  const guiaCampos = guiaDe(visita).flatMap(camposHora)
  const propios = horarios.filter(item => item.cita_id === visita.id)
  const maxParFci = maxParFciEn(propios)
  const [valores, setValores] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState('')
  const [fciInicioOn, setFciInicioOn] = useState(true)
  const [fciFirmaOn, setFciFirmaOn] = useState(true)
  const [paresFci, setParesFci] = useState(Math.max(1, maxParFci || 1))

  const camposFijos = CAMPOS_ESTADO_HORA.map(item => item.clave)
  const fijos = new Set<string>(camposFijos)
  const extrasGuia = [...new Set([
    ...guiaCampos,
    ...propios.map(item => item.procedimiento).filter(nombre => !esCampoFci(nombre) && !fijos.has(nombre)),
  ])]

  const fciCampos: string[] = []
  if (fciInicioOn || fciFirmaOn) {
    for (let n = 1; n <= paresFci; n += 1) {
      if (fciInicioOn) fciCampos.push(nombreFci('FCI Inicio', n))
      if (fciFirmaOn) fciCampos.push(nombreFci('FCI Firma', n))
    }
  }

  function valorCampo(etiqueta: string) {
    if (valores[etiqueta] !== undefined) return valores[etiqueta]
    const guardado = horaHorario(horarios, visita.id, etiqueta)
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
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' },
      body: JSON.stringify({ fecha: day, cita_id: visita.id, procedimiento, hora }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo guardar ${procedimiento}`)
      return
    }
    onHorario(cuerpo)
    setValores(actual => ({ ...actual, [procedimiento]: hora }))
  }

  function campoHora(etiqueta: string, habilitado = true) {
    return <label key={etiqueta} className={`campo-horario ${habilitado ? '' : 'deshabilitado'}`}>{etiqueta}
      <input
        aria-label={etiqueta}
        type="time"
        disabled={!habilitado}
        value={valorCampo(etiqueta)}
        onChange={evento => setValores(actual => ({ ...actual, [etiqueta]: evento.target.value }))}
      />
      <button type="button" className="secondary" disabled={!habilitado} onClick={() => void guardar(etiqueta)}>Guardar</button>
    </label>
  }

  return <section className="editar-visita">
    <h3>Editar visita · {sanitizeMedicalText(visita.participant_name)} · {visita.protocol} · {visita.visit}</h3>
    <HorarioDefinitivo items={propios} titulo="Horario definitivo" />
    {aviso && <p className="auth-aviso">{aviso}</p>}
    <h4>Horarios de la cita</h4>
    <p className="field-note">Todos los campos son editables. Al guardar quedan como horario definitivo.</p>
    {CAMPOS_ANTES_FCI.map(etiqueta => campoHora(etiqueta))}
    <h4>FCI</h4>
    <p className="field-note">Tocá FCI Inicio o FCI Firma para habilitar el input. Con el botón de abajo podés sumar otro par opcional.</p>
    <div className="fci-toggles">
      <button type="button" className={fciInicioOn ? 'primary' : 'secondary'} onClick={() => setFciInicioOn(actual => !actual)}>FCI Inicio</button>
      <button type="button" className={fciFirmaOn ? 'primary' : 'secondary'} onClick={() => setFciFirmaOn(actual => !actual)}>FCI Firma</button>
      <button
        type="button"
        className="secondary"
        onClick={() => {
          if (!fciInicioOn && !fciFirmaOn) {
            setFciInicioOn(true)
            setFciFirmaOn(true)
            setParesFci(1)
            return
          }
          setFciInicioOn(true)
          setFciFirmaOn(true)
          setParesFci(n => n + 1)
        }}
      >
        Agregar FCI Inicio y FCI Firma
      </button>
    </div>
    {!fciInicioOn && !fciFirmaOn && <p className="empty">Activá FCI Inicio y/o FCI Firma para cargar horario.</p>}
    {fciCampos.map(etiqueta => campoHora(etiqueta, true))}
    {CAMPOS_DESPUES_FCI.map(etiqueta => campoHora(etiqueta))}
    {extrasGuia.length > 0 && <>
      <h4>Otros procedimientos</h4>
      {extrasGuia.map(etiqueta => campoHora(etiqueta))}
    </>}
  </section>
}

function ordenVisita(visita: string) {
  const explicita = visita.match(/\bV(\d+)\b/i)
  return explicita ? Number(explicita[1]) : 1e9
}

function prepararCaratulas(visits: Visit[], coordination: CoordinationItem[], asignaciones: { cita_id: string; codigo: string; visita?: string }[]) {
  const pares = visits.map(visit => {
    const identidad = identidadCita(visit, asignaciones)
    const medico = medicoLista(sanitizeMedicalText(visit.physician))
    return { visit, protocolo: identidad.protocolo, visita: identidad.visita, medico }
  }).sort((a, b) => Number(!a.medico) - Number(!b.medico) || a.medico.localeCompare(b.medico, 'es') || a.protocolo.localeCompare(b.protocolo, 'es') || ordenVisita(a.visita) - ordenVisita(b.visita) || (a.visit.participant_id || '').localeCompare(b.visit.participant_id || '', 'es'))
  return fetch(`${API}/api/clinical/caratulas/guias-jornada`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }, body: JSON.stringify({ visitas: pares.map(par => ({ protocolo: par.protocolo, visita: par.visita })) }) })
    .then(response => {
      if (!response.ok) throw new Error('guia')
      return response.json()
    })
    .then((filas: GuiaAplicada[]) => {
      if (!Array.isArray(filas) || filas.length !== pares.length) throw new Error('guia')
      const mapa: Record<string, GuiaAplicada> = {}
      const hojas: { nombre: string; id: string; protocolo: string; visita: string; medico: string; procedimientos: string[] }[] = []
      const fuera: { protocolo: string; visita: string; motivo: string }[] = []
      pares.forEach((par, indice) => {
        const guia = filas[indice]
        const motivo = guia.motivo || ((guia.procedimientos || []).length === 0 ? 'Visita sin guía en Drive' : '')
        mapa[par.visit.id] = { ...guia, motivo, procedimientos: guia.procedimientos || [] }
        if (motivo) fuera.push({ protocolo: par.protocolo, visita: par.visita, motivo })
        else hojas.push({ nombre: nombreLista(par.visit, coordination), id: par.visit.participant_id || 'ID sin informar', protocolo: par.protocolo, visita: par.visita, medico: par.medico, procedimientos: guia.procedimientos })
      })
      return { hojas, fuera, mapa }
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

function VisitDetail({ visit, day, asignaciones, coordination, guia, pasos, horarios, llegadas, cubreA, onPaso }: { visit: Visit; day: string; asignaciones: { cita_id: string; codigo: string; visita?: string }[]; coordination: CoordinationItem[]; guia?: GuiaAplicada; pasos: PasoDia[]; horarios: HorarioDia[]; llegadas: LlegadaDia[]; cubreA: string; onPaso: (fila: PasoDia) => void }) {
  const [hojaAbierta, setHojaAbierta] = useState(false)
  const [avisoMedico, setAvisoMedico] = useState('')
  const physician = sanitizeMedicalText(visit.physician)
  const identidad = identidadCita(visit, asignaciones)
  const protocolo = identidad.protocolo
  const visita = identidad.visita
  const nombre = nombreLista(visit, coordination)
  const identificador = visit.participant_id || 'ID sin informar'
  const llegadaMarcada = horaHorario(horarios, visit.id, 'Llegada') || horaLlegada(llegadas, visit.participant_name) || horaLlegada(llegadas, nombre)
  const consultaMarcada = horaEstado(pasos, horarios, visit.id, 'consulta', 'Consulta inicial')
  const ecgMarcado = horaEstado(pasos, horarios, visit.id, 'ecg', 'ECG')
  const labMarcado = horaEstado(pasos, horarios, visit.id, 'laboratorio', 'Laboratorio')
  const regresoMarcado = horaEstado(pasos, horarios, visit.id, 'regreso', 'Regreso al médico')
  const iwrsMarcado = horaEstado(pasos, horarios, visit.id, 'iwrs', 'IWRS')
  const definitivos = ordenarProcedimientos(horarios.filter(item => item.cita_id === visit.id))
  const fciDefinitivos = definitivos.filter(item => esCampoFci(item.procedimiento))
  const guiaAplicable = Boolean(guia && !guia.motivo && guia.procedimientos.length > 0)
  const screening = visit.screening_estado === 'vinculada'
    ? visit.screening_detalle
    : visit.screening_estado === 'ambigua'
      ? visit.screening_detalle
      : ''
  const plantilla = plantillaHoja(protocolo, visita)
  const nombresGuia = guiaDe(visit).length ? guiaDe(visit) : (guia?.procedimientos || [])
  async function marcarMedico(paso: string) {
    setAvisoMedico('')
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' }, body: JSON.stringify({ fecha: day, cita_id: visit.id, paso, cubre_a: cubreA, nombre: nombre || sanitizeMedicalText(visit.participant_name), etiqueta: `${protocolo} · ${visita}` }) })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAvisoMedico(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo registrar el paso')
      return
    }
    onPaso(cuerpo)
  }
  function imprimirCaratula() {
    document.body.classList.add('print-caratula')
    window.print()
    document.body.classList.remove('print-caratula')
  }
  return <article className="cover-sheet draft-sheet caratula-operativa">
    <p className="marca-caratula"><span className="page-no">Página 1 de 1</span></p>
    <header><p>CEMEDIC · {visita}</p><EncabezadoParticipante nombre={nombre} id={identificador} /></header>
    <dl className="draft-id">
      <div><dt>Protocolo</dt><dd>{protocolo}</dd></div>
      <div><dt>Visita</dt><dd>{visita}</dd></div>
      <div><dt>Fecha</dt><dd>{formatCivil(day)}</dd></div>
      <div><dt>Médico</dt><dd>{physician || ' '}</dd></div>
    </dl>
    {guiaAplicable ? <ol className="procedimientos">{guia?.procedimientos.map(nombre => <li key={nombre}><span className="box" />{nombre}</li>)}</ol> : <p className="sync-notice">{guia?.motivo || 'Consultando la guía de Drive.'}</p>}
    {guiaAplicable && guia?.cargado?.seccion ? <p className="sync-notice">{guia.cargado.seccion}</p> : null}
    {screening && <p className="sync-notice">Screening y FCI: {screening}</p>}
    <section className="notas-operativas"><h3>Notas operativas</h3><span /><span /><span /></section>
    <button className="primary cover-action" type="button" disabled={!guiaAplicable} onClick={imprimirCaratula}>Imprimir carátula</button>
    {avisoPaso(pasos, visit.id, 'atencion') && <p className="sync-notice">{avisoPaso(pasos, visit.id, 'atencion')}</p>}
    {consultaMarcada ? <p className="aviso-operativo consulta">Consulta inicial a las {consultaMarcada}</p> : <button className="secondary cover-action" type="button" onClick={() => void marcarMedico('consulta')}>Consulta inicial realizada</button>}
    {regresoMarcado ? <p className="aviso-operativo regreso">Regreso al médico a las {regresoMarcado}</p> : <button className="secondary cover-action" type="button" onClick={() => void marcarMedico('regreso')}>Regresó al médico</button>}
    {avisoMedico && <p className="auth-aviso">{avisoMedico}</p>}
    {corresponde(nombresGuia, 'aplicada') && (avisoPaso(pasos, visit.id, 'aplicada') ? <p className="sync-notice">{avisoPaso(pasos, visit.id, 'aplicada')}</p> : <button className="secondary cover-action" type="button" onClick={() => void marcarMedico('aplicada')}>Medicación aplicada</button>)}
    {corresponde(nombresGuia, 'dispensada') && (avisoPaso(pasos, visit.id, 'dispensada') ? <p className="sync-notice">{avisoPaso(pasos, visit.id, 'dispensada')}</p> : <button className="secondary cover-action" type="button" onClick={() => void marcarMedico('dispensada')}>Medicación dispensada</button>)}
    {(llegadaMarcada || consultaMarcada || fciDefinitivos.length > 0 || ecgMarcado || labMarcado || regresoMarcado || iwrsMarcado) && <section className="avisos-operativos">
      {llegadaMarcada && <p className="aviso-operativo llegada">Llegada marcada a las {llegadaMarcada}</p>}
      {consultaMarcada && <p className="aviso-operativo consulta">Consulta inicial a las {consultaMarcada}</p>}
      {fciDefinitivos.map(item => <p className="aviso-operativo consulta" key={`${item.cita_id}|${item.procedimiento}`}>{item.procedimiento} a las {item.hora}</p>)}
      {ecgMarcado && <p className="aviso-operativo ecg">Pasó por ECG a las {ecgMarcado}</p>}
      {labMarcado && <p className="aviso-operativo lab">Pasó por Laboratorio a las {labMarcado}</p>}
      {regresoMarcado && <p className="aviso-operativo regreso">Regreso al médico a las {regresoMarcado}</p>}
      {iwrsMarcado && <p className="aviso-operativo iwrs">IWRS completado a las {iwrsMarcado}</p>}
    </section>}
    <section className="horarios-lectura">
      <h3>Estado de la cita</h3>
      <p className={llegadaMarcada ? 'estado-marcado' : ''}>Llegada: {llegadaMarcada || 'Sin llegada'}</p>
      <p className={consultaMarcada ? 'estado-marcado' : ''}>Consulta inicial: {consultaMarcada || 'Pendiente'}</p>
      {etiquetasFciHasta(Math.max(1, maxParFciEn(definitivos))).map(etiqueta => {
        const hora = horaHorario(horarios, visit.id, etiqueta)
        return <p className={hora ? 'estado-marcado' : ''} key={etiqueta}>{etiqueta}: {hora || 'Sin marca'}</p>
      })}
      <p className={ecgMarcado ? 'estado-marcado' : ''}>ECG: {ecgMarcado || 'Sin marca'}</p>
      <p className={labMarcado ? 'estado-marcado' : ''}>Laboratorio: {labMarcado || 'Sin marca'}</p>
      <p className={regresoMarcado ? 'estado-marcado' : ''}>Regreso al médico: {regresoMarcado || 'Pendiente'}</p>
      <p className={iwrsMarcado ? 'estado-marcado' : ''}>IWRS: {iwrsMarcado || 'Sin marca'}</p>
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

