import { useEffect, useMemo, useRef, useState } from 'react'
import type { Visit } from './types'
import { sanitizeMedicalText } from './medicalView.js'
import { agruparEntradasAgenda, etiquetaBloqueJornada, idExtensionPendiente } from './jornadaVisitas'
import { aliasClavesConsentimiento, avisoRepiteConsentimiento } from './consentimientos'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export type MedicionAtencion = {
  id?: number
  cita_id: string
  participante?: string
  protocolo?: string
  visita?: string
  variable: string
  toma: number
  valor: string
  unidad?: string
  hora?: string
  eliminado?: boolean
}

export type NotaAtencion = {
  cita_id: string
  participante?: string
  protocolo?: string
  visita?: string
  texto: string
  eventos_adversos?: string
  med_concomitante?: string
  detalle?: string
  eliminado?: boolean
}

export type HorarioAtencion = {
  cita_id: string
  procedimiento: string
  hora: string
  usuario_id?: number
  eliminado?: boolean
}

export type GuiaAtencion = {
  motivo: string
  procedimientos: string[]
  items?: { nombre: string; condicion: string }[]
  auditoria: string
  cargado?: { seccion?: string; etiqueta?: string }
}

export type NotaProtocolo = {
  id: number
  archivo_id?: string
  codigo_protocolo?: string
  seccion?: string
  alcance: string
  lineas: string[]
  modificado?: string
  enlace?: string
}

type ConsentimientoHallazgo = {
  texto: string
  condicion: string
  tipo: 'consentimiento' | 'reconsentimiento'
  accion: 'firmar' | 'revisar' | 'ninguna'
  opcional: boolean
  etiqueta: string
}

export type PasoAtencion = {
  cita_id: string
  paso: string
  nombre: string
  etiqueta: string
  hora: string
  usuario_id: number
  aviso: string
  eliminado?: boolean
}

type Props = {
  day: string
  visitas: Visit[]
  medicos: string[]
  medicoElegido: string
  onMedico: (nombre: string) => void
  cubriendo?: boolean
  pasos: PasoAtencion[]
  horarios: HorarioAtencion[]
  onPaso: (fila: PasoAtencion) => void
  onHorario: (fila: HorarioAtencion) => void
  identidadDe: (visita: Visit) => { protocolo: string; visita: string; motivo?: string; referencia?: string }
  guiaDe: (visita: Visit) => GuiaAtencion | undefined
  consentimientosDe: (visita: Visit, guia?: GuiaAtencion) => {
    hallazgos: ConsentimientoHallazgo[]
    firmar: ConsentimientoHallazgo[]
    revisar: ConsentimientoHallazgo[]
  }
  pasosConsentimiento: (nombre: string) => { clave: string; etiqueta: string }[]
  etiquetaConsentimiento: (nombre: string) => string
  consentimientoFirmado: (citaId: string, nombre: string) => boolean
  horaClave: (citaId: string, clave: string) => string
  horaLlegada: (visita: Visit) => string
  horaConsultaInicio: (citaId: string) => string
  horaConsultaFin: (citaId: string) => string
  horaRegreso: (citaId: string) => string
  clavesConsulta: { inicio: string; fin: string }
}

function headersJson() {
  return { 'Content-Type': 'application/json', 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' }
}

function horaAhoraLocal() {
  const ahora = new Date()
  return `${String(ahora.getHours()).padStart(2, '0')}:${String(ahora.getMinutes()).padStart(2, '0')}`
}

function numeroOVacio(texto: string) {
  const limpio = texto.replace(',', '.').trim()
  if (!limpio) return ''
  const n = Number(limpio)
  return Number.isFinite(n) ? String(n) : ''
}

function valorDe(mediciones: MedicionAtencion[], citaId: string, variable: string, toma = 0) {
  return mediciones.find(item => item.cita_id === citaId && item.variable === variable && item.toma === toma && !item.eliminado)?.valor || ''
}

function horaMedicion(mediciones: MedicionAtencion[], citaId: string, variable: string, toma = 0) {
  return mediciones.find(item => item.cita_id === citaId && item.variable === variable && item.toma === toma && !item.eliminado)?.hora || ''
}

function etiquetaSiNo(valor?: string) {
  if (valor === 'si') return 'Sí'
  if (valor === 'no') return 'No'
  return 'Pendiente'
}

function tomasDe(mediciones: MedicionAtencion[], citaId: string, variable: string) {
  const tomas = mediciones
    .filter(item => item.cita_id === citaId && item.variable === variable && !item.eliminado)
    .map(item => item.toma)
    .filter(toma => toma >= 1)
  return [...new Set(tomas)].sort((a, b) => a - b)
}

function maxTomaDe(mediciones: MedicionAtencion[], citaId: string, variable: string) {
  const tomas = tomasDe(mediciones, citaId, variable)
  return tomas.length ? Math.max(...tomas) : 0
}

function imcDe(peso: string, tallaCm: string) {
  const p = Number(peso.replace(',', '.'))
  const t = Number(tallaCm.replace(',', '.'))
  if (!Number.isFinite(p) || !Number.isFinite(t) || p <= 0 || t <= 0) return ''
  const metros = t / 100
  return (p / (metros * metros)).toFixed(1)
}

function ratioCinturaAltura(tallaCm: string, cinturaCm: string) {
  const t = Number(tallaCm.replace(',', '.'))
  const c = Number(cinturaCm.replace(',', '.'))
  if (!Number.isFinite(t) || !Number.isFinite(c) || t <= 0 || c <= 0) return ''
  return (c / t).toFixed(2)
}

function minutosDeReloj(hora: string) {
  const match = /^(\d{1,2}):(\d{2})$/.exec((hora || '').trim())
  if (!match) return null
  return Number(match[1]) * 60 + Number(match[2])
}

function minutosDesdeHora(hora: string, hasta = new Date()) {
  const match = /^(\d{1,2}):(\d{2})$/.exec((hora || '').trim())
  if (!match) return null
  const inicio = new Date(hasta)
  inicio.setHours(Number(match[1]), Number(match[2]), 0, 0)
  const diff = Math.floor((hasta.getTime() - inicio.getTime()) / 60000)
  if (!Number.isFinite(diff) || diff < 0) return 0
  return diff
}

function nombresDeGuiaLocal(visita: Visit, guia?: GuiaAtencion) {
  const deItems = Array.isArray(guia?.items) && guia.items.length
    ? guia.items.map(item => item.nombre || '').filter(Boolean)
    : []
  const deProcs = Array.isArray(guia?.procedimientos) ? guia.procedimientos.filter(Boolean) : []
  const deVisita = (visita.procedures || []).map(item => item.name || '').filter(Boolean)
  const deCal = Array.isArray(visita.calendar_indications) ? visita.calendar_indications.filter(Boolean) : []
  return [...deItems, ...deProcs, ...deVisita, ...deCal]
}

function esEasi0020(protocolo: string) {
  const texto = (protocolo || '').toLocaleLowerCase('es')
  return texto.includes('easi') && texto.includes('0020')
}

function notaCortisolDe(notas: NotaProtocolo[] | undefined) {
  if (!Array.isArray(notas) || !notas.length) return null
  const cortisol = notas.find(item => /cortisol/i.test(`${item.seccion || ''} ${item.alcance || ''} ${(item.lineas || []).join(' ')}`))
  return cortisol || notas[0]
}

function correspondeProcedimiento(nombres: string[], paso: string) {
  const texto = nombres.join(' ').toLocaleLowerCase('es')
  if (paso === 'ecg') return /\becg\b|electrocard/.test(texto)
  if (paso === 'dispensada') return /dispens/.test(texto)
  if (paso === 'aplicada') return /aplicaci|administraci/.test(texto)
  return false
}

function horaPasoLocal(pasos: PasoAtencion[], citaId: string, paso: string) {
  return pasos.find(item => item.cita_id === citaId && item.paso === paso)?.hora || ''
}

function textoEspera(minutos: number | null) {
  if (minutos === null) return ''
  if (minutos < 60) return `${minutos} min`
  const horas = Math.floor(minutos / 60)
  const resto = minutos % 60
  return resto ? `${horas} h ${resto} min` : `${horas} h`
}

export function AtencionMedica({
  day,
  visitas,
  medicos,
  medicoElegido,
  onMedico,
  cubriendo = false,
  pasos = [],
  onPaso,
  onHorario,
  identidadDe,
  guiaDe,
  consentimientosDe,
  pasosConsentimiento,
  etiquetaConsentimiento,
  consentimientoFirmado,
  horaClave,
  horaLlegada,
  horaConsultaInicio,
  horaConsultaFin,
  horaRegreso,
  clavesConsulta,
}: Props) {
  const [mediciones, setMediciones] = useState<MedicionAtencion[]>([])
  const [notas, setNotas] = useState<NotaAtencion[]>([])
  const [notasProtocoloPorCodigo, setNotasProtocoloPorCodigo] = useState<Record<string, NotaProtocolo[]>>({})
  const [aviso, setAviso] = useState('')
  const [vistaTablet, setVistaTablet] = useState(false)
  const [indiceTablet, setIndiceTablet] = useState(0)
  const [ahora, setAhora] = useState(() => new Date())
  const carruselRef = useRef<HTMLDivElement>(null)
  const llegadasClave = visitas.map(visita => `${visita.id}:${horaLlegada(visita)}`).join('|')
  const orden = useMemo(() => {
    const lista = [...visitas]
    const porNombre = (a: Visit, b: Visit) =>
      (a.participant_name || '').localeCompare(b.participant_name || '', 'es')
      || (a.visit || '').localeCompare(b.visit || '', 'es')
    if (!vistaTablet) return lista.sort(porNombre)
    return lista.sort((a, b) => {
      const la = minutosDeReloj(horaLlegada(a))
      const lb = minutosDeReloj(horaLlegada(b))
      if (la == null && lb == null) return porNombre(a, b)
      if (la == null) return 1
      if (lb == null) return -1
      if (la !== lb) return la - lb
      return porNombre(a, b)
    })
  }, [visitas, vistaTablet, llegadasClave])

  const claveProtocolosNota = orden
    .map(visita => (identidadDe(visita).protocolo || '').trim())
    .filter(esEasi0020)
    .sort()
    .join('|')
  const protocolosConNota = useMemo(
    () => (claveProtocolosNota ? [...new Set(claveProtocolosNota.split('|'))] : []),
    [claveProtocolosNota],
  )

  useEffect(() => {
    setIndiceTablet(0)
    carruselRef.current?.scrollTo({ left: 0 })
  }, [vistaTablet, day, medicoElegido])

  useEffect(() => {
    if (indiceTablet > Math.max(0, orden.length - 1)) setIndiceTablet(Math.max(0, orden.length - 1))
  }, [orden.length, indiceTablet])

  useEffect(() => {
    const reloj = window.setInterval(() => setAhora(new Date()), 30000)
    return () => window.clearInterval(reloj)
  }, [])

  useEffect(() => {
    const ancla = window.location.hash.replace(/^#/, '')
    if (!ancla.startsWith('atencion-ecg-')) return
    const nodo = document.getElementById(ancla)
    if (nodo) nodo.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [orden.length, mediciones.length])

  useEffect(() => {
    if (!protocolosConNota.length) {
      setNotasProtocoloPorCodigo({})
      return
    }
    let activo = true
    const ac = new AbortController()
    Promise.all(protocolosConNota.map(codigo =>
      fetch(`${API}/api/clinical/atencion/notas-protocolo?protocolo=${encodeURIComponent(codigo)}`, {
        headers: { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
        signal: ac.signal,
      })
        .then(respuesta => (respuesta.ok ? respuesta.json() : { notas: [] }))
        .then(datos => [codigo, Array.isArray(datos.notas) ? datos.notas as NotaProtocolo[] : []] as const)
        .catch(() => [codigo, [] as NotaProtocolo[]] as const),
    )).then(pares => {
      if (!activo || ac.signal.aborted) return
      const mapa: Record<string, NotaProtocolo[]> = {}
      for (const [codigo, filas] of pares) mapa[codigo] = filas
      setNotasProtocoloPorCodigo(mapa)
    })
    return () => {
      activo = false
      ac.abort()
    }
  }, [protocolosConNota])

  useEffect(() => {
    let activo = true
    let controlador: AbortController | null = null
    let enVuelo = false
    const leer = () => {
      if (enVuelo) return
      enVuelo = true
      controlador?.abort()
      const ac = new AbortController()
      controlador = ac
      fetch(`${API}/api/clinical/atencion?fecha=${day}`, { headers: { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' }, signal: ac.signal })
        .then(respuesta => (respuesta.ok ? respuesta.json() : { mediciones: [], notas: [] }))
        .then(datos => {
          if (!activo || ac.signal.aborted) return
          setMediciones(Array.isArray(datos.mediciones) ? datos.mediciones : [])
          setNotas(Array.isArray(datos.notas) ? datos.notas : [])
        })
        .catch(() => {
          if (activo && !ac.signal.aborted) {
            setMediciones([])
            setNotas([])
          }
        })
        .finally(() => {
          if (controlador === ac) enVuelo = false
        })
    }
    leer()
    const reloj = window.setInterval(leer, 8000)
    return () => {
      activo = false
      window.clearInterval(reloj)
      controlador?.abort()
    }
  }, [day])

  function aplicarMedicion(fila: MedicionAtencion) {
    setMediciones(actual => {
      const sin = actual.filter(item => !(item.cita_id === fila.cita_id && item.variable === fila.variable && item.toma === fila.toma))
      if (fila.eliminado) return sin
      return [...sin, fila]
    })
  }

  async function guardarMedicion(payload: Record<string, unknown>) {
    setAviso('')
    const respuesta = await fetch(`${API}/api/clinical/atencion`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({ fecha: day, ...payload }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo guardar la medición')
      return null
    }
    aplicarMedicion(cuerpo)
    return cuerpo as MedicionAtencion
  }

  async function borrarMedicion(citaId: string, variable: string, toma: number) {
    setAviso('')
    const respuesta = await fetch(`${API}/api/clinical/atencion/borrar`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({ fecha: day, cita_id: citaId, variable, toma }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo borrar la medición')
      return
    }
    aplicarMedicion({ cita_id: citaId, variable, toma, valor: '', eliminado: true })
  }

  async function guardarNota(visita: Visit, campos: Partial<NotaAtencion>) {
    setAviso('')
    const identidad = identidadDe(visita)
    const actual = notas.find(item => item.cita_id === visita.id)
    const respuesta = await fetch(`${API}/api/clinical/atencion/notas`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({
        fecha: day,
        cita_id: visita.id,
        texto: campos.texto ?? actual?.texto ?? '',
        eventos_adversos: campos.eventos_adversos ?? actual?.eventos_adversos ?? '',
        med_concomitante: campos.med_concomitante ?? actual?.med_concomitante ?? '',
        detalle: campos.detalle ?? actual?.detalle ?? '',
        participante: visita.participant_id || '',
        protocolo: identidad.protocolo,
        visita: identidad.visita,
      }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo guardar la nota')
      return
    }
    setNotas(prev => {
      const sin = prev.filter(item => item.cita_id !== visita.id)
      if (cuerpo?.eliminado) return sin
      const tiene = Boolean(
        (cuerpo?.texto || '').trim()
        || (cuerpo?.detalle || '').trim()
        || (cuerpo?.eventos_adversos || '').trim()
        || (cuerpo?.med_concomitante || '').trim()
      )
      if (!tiene) return sin
      return [...sin, cuerpo]
    })
  }

  async function guardarHorario(visita: Visit, procedimiento: string, hora = horaAhoraLocal()) {
    setAviso('')
    const identidad = identidadDe(visita)
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({
        fecha: day,
        cita_id: visita.id,
        procedimiento,
        hora,
        nombre: sanitizeMedicalText(visita.participant_name || ''),
        protocolo: identidad.protocolo,
        visita: identidad.visita,
      }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo guardar ${procedimiento}`)
      return false
    }
    onHorario(cuerpo)
    return true
  }

  async function deshacerHorario(citaId: string, procedimiento: string) {
    setAviso('')
    const respuesta = await fetch(`${API}/api/clinical/llegadas/horarios/deshacer`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({ fecha: day, cita_id: citaId, procedimiento }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo deshacer ${procedimiento}`)
      return false
    }
    onHorario(cuerpo)
    return true
  }

  async function marcarPaso(visita: Visit, paso: 'consulta' | 'regreso' | 'ecg' | 'aplicada' | 'dispensada') {
    setAviso('')
    const identidad = identidadDe(visita)
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({
        fecha: day,
        cita_id: visita.id,
        paso,
        cubre_a: medicoElegido,
        nombre: sanitizeMedicalText(visita.participant_name || ''),
        etiqueta: `${identidad.protocolo} · ${identidad.visita}`,
        protocolo: identidad.protocolo,
        visita: identidad.visita,
      }),
    })
    const cuerpo = await respuesta.json().catch(() => null)
    if (!respuesta.ok) {
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo registrar el paso')
      return
    }
    onPaso(cuerpo)
  }

  async function iniciarConsulta(visita: Visit) {
    const ok = await guardarHorario(visita, clavesConsulta.inicio, horaAhoraLocal())
    if (!ok) return
    await marcarPaso(visita, 'consulta')
  }

  async function finalizarConsulta(visita: Visit) {
    await guardarHorario(visita, clavesConsulta.fin, horaAhoraLocal())
  }

  async function deshacerPaso(visita: Visit, paso: 'consulta' | 'regreso' | 'ecg' | 'aplicada' | 'dispensada') {
    const respuesta = await fetch(`${API}/api/clinical/llegadas/pasos/deshacer`, {
      method: 'POST',
      headers: headersJson(),
      body: JSON.stringify({ fecha: day, cita_id: visita.id, paso }),
    })
    if (!respuesta.ok) {
      const cuerpo = await respuesta.json().catch(() => null)
      setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo deshacer ${paso}`)
      return false
    }
    onPaso({ cita_id: visita.id, paso, nombre: '', etiqueta: '', hora: '', usuario_id: 0, aviso: '', eliminado: true })
    return true
  }

  async function deshacerConsultaInicio(visita: Visit) {
    if (!window.confirm('¿Deshacer el inicio de atención médica? Se reanuda el tiempo de espera.')) return
    await deshacerHorario(visita.id, clavesConsulta.inicio)
    await deshacerHorario(visita.id, 'Consulta inicial · inicio')
    await deshacerHorario(visita.id, 'Consulta inicial')
    await deshacerHorario(visita.id, 'Inicio de atención médica')
    // El paso "consulta" también marca inicio; sin borrarlo el botón no vuelve.
    await deshacerPaso(visita, 'consulta')
    if (horaConsultaFin(visita.id)) {
      await deshacerHorario(visita.id, clavesConsulta.fin)
      await deshacerHorario(visita.id, 'Consulta inicial · fin')
      await deshacerHorario(visita.id, 'Fin de atención médica')
    }
  }

  async function deshacerConsultaFin(visita: Visit) {
    if (!window.confirm('¿Deshacer el fin de atención médica? Se quitan los avisos a Laboratorio y Coordinación.')) return
    await deshacerHorario(visita.id, clavesConsulta.fin)
    await deshacerHorario(visita.id, 'Consulta inicial · fin')
    await deshacerHorario(visita.id, 'Fin de atención médica')
  }

  const conDatos = orden.filter(visita => {
    const tieneMed = mediciones.some(item => item.cita_id === visita.id && !item.eliminado)
    const consent = consentimientosDe(visita, guiaDe(visita))
    const firmados = consent.firmar.some(item => consentimientoFirmado(visita.id, item.texto))
    return tieneMed || firmados || Boolean(horaConsultaInicio(visita.id)) || Boolean(horaRegreso(visita.id))
  }).length
  const conConsulta = orden.filter(visita => horaConsultaInicio(visita.id)).length
  const conConsultaFin = orden.filter(visita => horaConsultaFin(visita.id)).length
  const conLlegada = orden.filter(visita => horaLlegada(visita)).length

  return <section className={`clinical puesto-vista puesto-atencion${vistaTablet ? ' modo-tablet' : ''}`}>
    <header className="puesto-cabecera">
      <div>
        <p className="eyebrow">ATENCIÓN MÉDICA</p>
        <h1>Consulta, signos vitales, ECG y consentimientos</h1>
        <p>Iniciá y finalizá la atención acá. El ECG aparece solo si el esquema de la visita lo programa. Agenda y Coordinación reflejan las horas.</p>
      </div>
      <div className="atencion-toolbar">
        <label className="medico-selector">Médico
          <select aria-label="Médico" value={medicoElegido} onChange={evento => onMedico(evento.target.value)}>
            <option value="">Todos</option>
            {medicos.map(nombre => <option key={nombre} value={nombre}>{nombre}</option>)}
          </select>
        </label>
        <button
          type="button"
          className="secondary atencion-toggle-vista"
          onClick={() => setVistaTablet(actual => !actual)}
        >
          {vistaTablet ? 'Volver a la vista habitual' : 'Probar vista tablet'}
        </button>
        {orden.length > 0 && <div className="puesto-resumen" aria-label="Resumen de atención">
          <span className="puesto-chip pendiente"><strong>{orden.length}</strong> visitas</span>
          <span className="puesto-chip listo"><strong>{conLlegada}</strong> llegaron</span>
          <span className="puesto-chip listo"><strong>{conConsulta}</strong> iniciadas</span>
          <span className="puesto-chip listo"><strong>{conConsultaFin}</strong> finalizadas</span>
          <span className="puesto-chip listo"><strong>{conDatos}</strong> con datos</span>
        </div>}
      </div>
    </header>
    {vistaTablet && <p className="sync-notice">Vista tablet · vertical = esta visita · horizontal = otro paciente · orden por llegada</p>}
    {cubriendo && <p className="sync-notice">Cubriendo a {medicoElegido}</p>}
    {aviso && <p className="auth-aviso">{aviso}</p>}
    {vistaTablet && orden.length > 0 && <div className="atencion-carrusel-nav">
      <button
        type="button"
        className="secondary"
        disabled={indiceTablet <= 0}
        onClick={() => {
          const nodo = carruselRef.current
          if (!nodo) return
          const ancho = nodo.clientWidth
          nodo.scrollTo({ left: Math.max(0, (indiceTablet - 1) * ancho), behavior: 'smooth' })
        }}
      >Anterior</button>
      <span>{indiceTablet + 1} / {orden.length}{horaLlegada(orden[indiceTablet]) ? ` · llegó ${horaLlegada(orden[indiceTablet])}` : ' · sin llegada'}</span>
      <button
        type="button"
        className="secondary"
        disabled={indiceTablet >= orden.length - 1}
        onClick={() => {
          const nodo = carruselRef.current
          if (!nodo) return
          const ancho = nodo.clientWidth
          nodo.scrollTo({ left: Math.min(nodo.scrollWidth, (indiceTablet + 1) * ancho), behavior: 'smooth' })
        }}
      >Siguiente</button>
    </div>}
    <div
      className={`puesto-lista${vistaTablet ? ' atencion-carrusel' : ''}`}
      ref={vistaTablet ? carruselRef : undefined}
      onScroll={vistaTablet ? evento => {
        const nodo = evento.currentTarget
        const ancho = nodo.clientWidth || 1
        const indice = Math.round(nodo.scrollLeft / ancho)
        setIndiceTablet(Math.max(0, Math.min(orden.length - 1, indice)))
      } : undefined}
    >{agruparEntradasAgenda(orden).map(entrada => {
      const renderTarjeta = (visita: Visit, bloqueEtiqueta = '') => {
        const identidad = identidadDe(visita)
        const guia = guiaDe(visita)
        const consent = consentimientosDe(visita, guia)
        const nombre = sanitizeMedicalText(visita.participant_name || '')
        const llegada = horaLlegada(visita)
        const consultaIni = horaConsultaInicio(visita.id)
        const consultaFin = horaConsultaFin(visita.id)
        const finEspera = consultaIni
          ? (() => {
            const match = /^(\d{1,2}):(\d{2})$/.exec(consultaIni)
            if (!match) return ahora
            const corte = new Date(ahora)
            corte.setHours(Number(match[1]), Number(match[2]), 0, 0)
            return corte
          })()
          : ahora
        const esperaMin = llegada ? minutosDesdeHora(llegada, finEspera) : null
        const propsTarjeta = {
          day,
          visita,
          nombre: nombre || 'Sin nombre',
          identidad,
          mediciones,
          nota: notas.find(item => item.cita_id === visita.id) || { cita_id: visita.id, texto: '', eventos_adversos: '', med_concomitante: '', detalle: '' },
          notaProtocolo: notaCortisolDe(notasProtocoloPorCodigo[identidad.protocolo]),
          consent,
          llegada,
          espera: textoEspera(esperaMin),
          esperaActiva: Boolean(llegada && !consultaIni),
          consultaInicio: consultaIni,
          consultaFin,
          regreso: horaRegreso(visita.id),
          onIniciarConsulta: () => void iniciarConsulta(visita),
          onFinalizarConsulta: () => void finalizarConsulta(visita),
          onDeshacerConsultaInicio: () => void deshacerConsultaInicio(visita),
          onDeshacerConsultaFin: () => void deshacerConsultaFin(visita),
          onRegreso: () => void marcarPaso(visita, 'regreso'),
          onGuardar: guardarMedicion,
          onBorrar: borrarMedicion,
          onGuardarNota: (campos: Partial<NotaAtencion>) => void guardarNota(visita, campos),
          onMarcarClave: async (clave: string) => {
            await guardarHorario(visita, clave, horaAhoraLocal())
          },
          pideEcg: correspondeProcedimiento(nombresDeGuiaLocal(visita, guia), 'ecg'),
          pideDispensa: correspondeProcedimiento(nombresDeGuiaLocal(visita, guia), 'dispensada'),
          pideAplicacion: correspondeProcedimiento(nombresDeGuiaLocal(visita, guia), 'aplicada'),
          horaEcg: horaPasoLocal(pasos, visita.id, 'ecg') || horaClave(visita.id, 'ECG realizado') || horaClave(visita.id, 'ECG'),
          horaLab: horaPasoLocal(pasos, visita.id, 'laboratorio') || horaClave(visita.id, 'Laboratorio realizado') || horaClave(visita.id, 'Laboratorio'),
          horaIwrs: horaPasoLocal(pasos, visita.id, 'iwrs') || horaClave(visita.id, 'Contacto con IWRS') || horaClave(visita.id, 'IWRS'),
          horaDispensa: horaPasoLocal(pasos, visita.id, 'dispensada'),
          horaAplicacion: horaPasoLocal(pasos, visita.id, 'aplicada'),
          guia,
          onEcg: () => void marcarPaso(visita, 'ecg'),
          onDispensa: () => void marcarPaso(visita, 'dispensada'),
          onAplicacion: () => void marcarPaso(visita, 'aplicada'),
          onDeshacerEcg: async () => {
            if (!window.confirm('¿Deshacer el registro de ECG?')) return
            await deshacerPaso(visita, 'ecg')
            onHorario({ cita_id: visita.id, procedimiento: 'ECG realizado', hora: '', eliminado: true })
            onHorario({ cita_id: visita.id, procedimiento: 'ECG', hora: '', eliminado: true })
          },
          onDeshacerRegreso: async () => {
            if (!window.confirm('¿Deshacer el regreso al médico?')) return
            await deshacerPaso(visita, 'regreso')
          },
          onDeshacerDispensa: async () => {
            if (!window.confirm('¿Deshacer la dispensación de IP?')) return
            await deshacerPaso(visita, 'dispensada')
          },
          onDeshacerAplicacion: async () => {
            if (!window.confirm('¿Deshacer la aplicación de IP?')) return
            await deshacerPaso(visita, 'aplicada')
          },
          onDeshacerClave: async (clave: string, etiqueta: string) => {
            if (!window.confirm(`¿Deshacer ${etiqueta}?`)) return
            for (const alias of aliasClavesConsentimiento(clave)) {
              if (horaClave(visita.id, alias) || alias === clave) await deshacerHorario(visita.id, alias)
            }
          },
          pasosConsentimiento,
          etiquetaConsentimiento,
          consentimientoFirmado,
          horaClave,
          modoTablet: vistaTablet,
          bloqueJornada: bloqueEtiqueta,
        }
        return <TarjetaAtencion key={visita.id} {...propsTarjeta} />
      }
      if (entrada.tipo === 'jornada') {
        const { marco } = entrada
        const pendiente = idExtensionPendiente(marco.inicio)
        const cuerpo = <article className="jornada-marco-atencion" key={marco.key}>
          <header>
            <p className="eyebrow">JORNADA VINCULADA</p>
            <h2>{sanitizeMedicalText(marco.cierre.participant_name) || 'Participante'}</h2>
            <p>Cierre W72 · {marco.cierre.participant_id || 'ID sin informar'} · Inicio V1 de extensión · {pendiente ? 'ID pendiente' : marco.inicio.participant_id}</p>
          </header>
          {marco.visitas.map(visita => renderTarjeta(visita, etiquetaBloqueJornada(visita)))}
        </article>
        return vistaTablet ? <div className="atencion-slide-tablet" key={marco.key}>{cuerpo}</div> : cuerpo
      }
      const tarjeta = renderTarjeta(entrada.visit)
      return vistaTablet ? <div className="atencion-slide-tablet" key={entrada.visit.id}>{tarjeta}</div> : tarjeta
    })}</div>
    {orden.length === 0 && <p className="empty">{medicoElegido ? 'No hay visitas de ese médico para esta fecha.' : 'No hay visitas para esta fecha.'}</p>}
  </section>
}

function TarjetaAtencion({
  day,
  visita,
  nombre,
  identidad,
  mediciones,
  nota,
  notaProtocolo = null,
  consent,
  llegada,
  espera,
  esperaActiva,
  consultaInicio,
  consultaFin,
  regreso,
  onIniciarConsulta,
  onFinalizarConsulta,
  onDeshacerConsultaInicio,
  onDeshacerConsultaFin,
  onRegreso,
  onGuardar,
  onBorrar,
  onGuardarNota,
  onMarcarClave,
  onDeshacerClave,
  pasosConsentimiento,
  etiquetaConsentimiento,
  consentimientoFirmado,
  horaClave,
  pideEcg = false,
  pideDispensa = false,
  pideAplicacion = false,
  horaEcg = '',
  horaLab = '',
  horaIwrs = '',
  horaDispensa = '',
  horaAplicacion = '',
  guia,
  onEcg,
  onDeshacerEcg,
  onDeshacerRegreso,
  onDeshacerDispensa,
  onDeshacerAplicacion,
  onDispensa,
  onAplicacion,
  modoTablet = false,
  bloqueJornada = '',
}: { // modoTablet: vista de prueba opcional; la habitual es el default
  day: string
  visita: Visit
  nombre: string
  identidad: { protocolo: string; visita: string; motivo?: string; referencia?: string }
  bloqueJornada?: string
  mediciones: MedicionAtencion[]
  nota: NotaAtencion
  notaProtocolo?: NotaProtocolo | null
  consent: { hallazgos: ConsentimientoHallazgo[]; firmar: ConsentimientoHallazgo[]; revisar: ConsentimientoHallazgo[] }
  llegada: string
  espera: string
  esperaActiva: boolean
  consultaInicio: string
  consultaFin: string
  regreso: string
  onIniciarConsulta: () => void
  onFinalizarConsulta: () => void
  onDeshacerConsultaInicio: () => void
  onDeshacerConsultaFin: () => void
  onRegreso: () => void
  onGuardar: (payload: Record<string, unknown>) => Promise<MedicionAtencion | null>
  onBorrar: (citaId: string, variable: string, toma: number) => Promise<void>
  onGuardarNota: (campos: Partial<NotaAtencion>) => void
  onMarcarClave: (clave: string) => Promise<void>
  onDeshacerClave: (clave: string, etiqueta: string) => Promise<void>
  pasosConsentimiento: (nombre: string) => { clave: string; etiqueta: string }[]
  etiquetaConsentimiento: (nombre: string) => string
  consentimientoFirmado: (citaId: string, nombre: string) => boolean
  horaClave: (citaId: string, clave: string) => string
  pideEcg?: boolean
  pideDispensa?: boolean
  pideAplicacion?: boolean
  horaEcg?: string
  horaLab?: string
  horaIwrs?: string
  horaDispensa?: string
  horaAplicacion?: string
  guia?: GuiaAtencion
  onEcg?: () => void
  onDeshacerEcg?: () => void
  onDeshacerRegreso?: () => void
  onDeshacerDispensa?: () => void
  onDeshacerAplicacion?: () => void
  onDispensa?: () => void
  onAplicacion?: () => void
  modoTablet?: boolean
}) {
  const [notaLocal, setNotaLocal] = useState(nota.texto || '')
  const [eaLocal, setEaLocal] = useState(nota.eventos_adversos || '')
  const [medLocal, setMedLocal] = useState(nota.med_concomitante || '')
  const [detalleLocal, setDetalleLocal] = useState(nota.detalle || '')
  const [resumenAbierto, setResumenAbierto] = useState(false)
  const [estadoLocal, setEstadoLocal] = useState('')
  useEffect(() => {
    setNotaLocal(nota.texto || '')
    setEaLocal(nota.eventos_adversos || '')
    setMedLocal(nota.med_concomitante || '')
    setDetalleLocal(nota.detalle || '')
  }, [nota.texto, nota.eventos_adversos, nota.med_concomitante, nota.detalle, visita.id])
  useEffect(() => {
    if (!estadoLocal) return
    const t = window.setTimeout(() => setEstadoLocal(''), 2500)
    return () => window.clearTimeout(t)
  }, [estadoLocal])
  const base = {
    cita_id: visita.id,
    participante: visita.participant_id || '',
    protocolo: identidad.protocolo,
    visita: identidad.visita,
  }
  const maxPaGuardada = maxTomaDe(mediciones, visita.id, 'sistolica')
  const maxFcGuardada = maxTomaDe(mediciones, visita.id, 'fc')
  const [slotsPa, setSlotsPa] = useState(() => Math.max(1, maxTomaDe(mediciones, visita.id, 'sistolica')))
  const [slotsFc, setSlotsFc] = useState(() => Math.max(1, maxTomaDe(mediciones, visita.id, 'fc')))
  const [peso, setPeso] = useState(() => valorDe(mediciones, visita.id, 'peso'))
  const [talla, setTalla] = useState(() => valorDe(mediciones, visita.id, 'talla'))
  const [cintura, setCintura] = useState(() => valorDe(mediciones, visita.id, 'cintura'))
  const [cadera, setCadera] = useState(() => valorDe(mediciones, visita.id, 'cadera'))
  const [temperatura, setTemperatura] = useState(() => valorDe(mediciones, visita.id, 'temperatura'))
  const [fr, setFr] = useState(() => valorDe(mediciones, visita.id, 'fr'))
  const [svActivo, setSvActivo] = useState(() => Boolean(valorDe(mediciones, visita.id, 'temperatura') || valorDe(mediciones, visita.id, 'fr')))
  const [tallaOrigen, setTallaOrigen] = useState('')
  const [tallaBloqueada, setTallaBloqueada] = useState(false)
  const [borradorPa, setBorradorPa] = useState<Record<number, { sistolica: string; diastolica: string }>>({})
  const [borradorFc, setBorradorFc] = useState<Record<number, string>>({})
  const [mismaHoraPaFc, setMismaHoraPaFc] = useState(true)
  const [horaPaLocal, setHoraPaLocal] = useState<Record<number, string>>({})
  const [horaFcLocal, setHoraFcLocal] = useState<Record<number, string>>({})

  useEffect(() => {
    setPeso(valorDe(mediciones, visita.id, 'peso'))
    setCintura(valorDe(mediciones, visita.id, 'cintura'))
    setCadera(valorDe(mediciones, visita.id, 'cadera'))
    const temp = valorDe(mediciones, visita.id, 'temperatura')
    const freq = valorDe(mediciones, visita.id, 'fr')
    setTemperatura(temp)
    setFr(freq)
    if (temp || freq) setSvActivo(true)
    const propia = valorDe(mediciones, visita.id, 'talla')
    if (propia) {
      setTalla(propia)
      setTallaOrigen('')
      setTallaBloqueada(false)
      return
    }
    let cancelado = false
    const participante = encodeURIComponent(visita.participant_id || '')
    const protocolo = encodeURIComponent(identidad.protocolo || '')
    if (!visita.participant_id) return
    fetch(`${API}/api/clinical/atencion/altura?participante=${participante}&protocolo=${protocolo}`, {
      headers: { 'X-Usuario-Id': sessionStorage.getItem('sf-usuario') || '1' },
    })
      .then(respuesta => (respuesta.ok ? respuesta.json() : { altura: null }))
      .then(datos => {
        if (cancelado || !datos.altura?.valor) return
        setTalla(String(datos.altura.valor))
        setTallaOrigen(datos.altura.visita ? `desde ${datos.altura.visita}` : 'dato previo')
        setTallaBloqueada(true)
      })
      .catch(() => undefined)
    return () => { cancelado = true }
  }, [mediciones, visita.id, visita.participant_id, identidad.protocolo])

  useEffect(() => {
    setSlotsPa(n => Math.max(n, maxPaGuardada, 1))
  }, [maxPaGuardada])

  useEffect(() => {
    setSlotsFc(n => Math.max(n, maxFcGuardada, 1))
  }, [maxFcGuardada])

  const listaPa = useMemo(() => Array.from({ length: Math.max(slotsPa, 1) }, (_, i) => i + 1), [slotsPa])
  const listaFc = useMemo(() => Array.from({ length: Math.max(slotsFc, 1) }, (_, i) => i + 1), [slotsFc])

  function paValor(toma: number, campo: 'sistolica' | 'diastolica') {
    return borradorPa[toma]?.[campo] ?? valorDe(mediciones, visita.id, campo, toma)
  }

  function fcValor(toma: number) {
    return borradorFc[toma] ?? valorDe(mediciones, visita.id, 'fc', toma)
  }

  function horaPaDe(toma: number) {
    if (mismaHoraPaFc) {
      return horaPaLocal[toma]
        || horaFcLocal[toma]
        || horaMedicion(mediciones, visita.id, 'sistolica', toma)
        || horaMedicion(mediciones, visita.id, 'diastolica', toma)
        || horaMedicion(mediciones, visita.id, 'fc', toma)
        || ''
    }
    return horaPaLocal[toma]
      || horaMedicion(mediciones, visita.id, 'sistolica', toma)
      || horaMedicion(mediciones, visita.id, 'diastolica', toma)
      || ''
  }

  function horaFcDe(toma: number) {
    if (mismaHoraPaFc) return horaPaDe(toma)
    return horaFcLocal[toma] || horaMedicion(mediciones, visita.id, 'fc', toma) || ''
  }

  function marcarHoraLocal(toma: number, lado: 'pa' | 'fc', hora: string) {
    if (mismaHoraPaFc) {
      setHoraPaLocal(actual => ({ ...actual, [toma]: hora }))
      setHoraFcLocal(actual => ({ ...actual, [toma]: hora }))
      return
    }
    if (lado === 'pa') setHoraPaLocal(actual => ({ ...actual, [toma]: hora }))
    else setHoraFcLocal(actual => ({ ...actual, [toma]: hora }))
  }

  function horaParaGuardar(toma: number, lado: 'pa' | 'fc') {
    const actual = lado === 'pa' ? horaPaDe(toma) : horaFcDe(toma)
    if (actual) return actual
    const ahora = horaAhoraLocal()
    marcarHoraLocal(toma, lado, ahora)
    return ahora
  }

  async function sincronizarHoraPar(toma: number, hora: string, origen: 'pa' | 'fc') {
    if (!mismaHoraPaFc) return true
    marcarHoraLocal(toma, origen, hora)
    let ok = true
    if (origen !== 'pa') {
      const sis = numeroOVacio(paValor(toma, 'sistolica'))
      const dia = numeroOVacio(paValor(toma, 'diastolica'))
      if (sis) ok = Boolean(await onGuardar({ ...base, variable: 'sistolica', valor: sis, toma, hora })) && ok
      if (dia) ok = Boolean(await onGuardar({ ...base, variable: 'diastolica', valor: dia, toma, hora })) && ok
    }
    if (origen !== 'fc') {
      const fc = numeroOVacio(fcValor(toma))
      if (fc) ok = Boolean(await onGuardar({ ...base, variable: 'fc', valor: fc, toma, hora })) && ok
    }
    return ok
  }

  async function persistir(variable: string, valor: string, toma = 0) {
    const limpio = numeroOVacio(valor)
    if (!limpio) {
      if (valorDe(mediciones, visita.id, variable, toma)) {
        await onBorrar(visita.id, variable, toma)
        setEstadoLocal('Guardado')
      }
      return
    }
    const hora = variable === 'fc' && toma >= 1 ? horaParaGuardar(toma, 'fc') : horaAhoraLocal()
    const ok = Boolean(await onGuardar({ ...base, variable, valor: limpio, toma, hora }))
    const syncOk = variable === 'fc' && toma >= 1 ? await sincronizarHoraPar(toma, hora, 'fc') : true
    setEstadoLocal(ok && syncOk ? 'Guardado' : 'Error al guardar')
  }

  async function persistirPa(toma: number) {
    const sis = numeroOVacio(paValor(toma, 'sistolica'))
    const dia = numeroOVacio(paValor(toma, 'diastolica'))
    const hora = horaParaGuardar(toma, 'pa')
    let ok = true
    if (sis) ok = Boolean(await onGuardar({ ...base, variable: 'sistolica', valor: sis, toma, hora })) && ok
    else if (valorDe(mediciones, visita.id, 'sistolica', toma)) await onBorrar(visita.id, 'sistolica', toma)
    if (dia) ok = Boolean(await onGuardar({ ...base, variable: 'diastolica', valor: dia, toma, hora })) && ok
    else if (valorDe(mediciones, visita.id, 'diastolica', toma)) await onBorrar(visita.id, 'diastolica', toma)
    if (sis || dia) {
      const syncOk = await sincronizarHoraPar(toma, hora, 'pa')
      setEstadoLocal(ok && syncOk ? 'Guardado' : 'Error al guardar')
    }
  }

  async function persistirHoraToma(toma: number, lado: 'pa' | 'fc', hora: string) {
    const limpia = (hora || '').trim().slice(0, 5)
    if (!/^\d{2}:\d{2}$/.test(limpia)) return
    marcarHoraLocal(toma, lado, limpia)
    let ok = true
    if (lado === 'pa' || mismaHoraPaFc) {
      const sis = numeroOVacio(paValor(toma, 'sistolica'))
      const dia = numeroOVacio(paValor(toma, 'diastolica'))
      if (sis) ok = Boolean(await onGuardar({ ...base, variable: 'sistolica', valor: sis, toma, hora: limpia })) && ok
      if (dia) ok = Boolean(await onGuardar({ ...base, variable: 'diastolica', valor: dia, toma, hora: limpia })) && ok
    }
    if (lado === 'fc' || mismaHoraPaFc) {
      const fc = numeroOVacio(fcValor(toma))
      if (fc) ok = Boolean(await onGuardar({ ...base, variable: 'fc', valor: fc, toma, hora: limpia })) && ok
    }
    if (ok) setEstadoLocal('Guardado')
  }

  function guardarFlag(campos: Partial<NotaAtencion>, okMsg = 'Guardado') {
    onGuardarNota(campos)
    setEstadoLocal(okMsg)
  }

  const imc = imcDe(peso, talla)
  const ratio = ratioCinturaAltura(talla, cintura)
  const firmados = consent.firmar.filter(item => consentimientoFirmado(visita.id, item.texto)).length
  const pendientes = consent.firmar.length - firmados
  const idParticipante = visita.participant_id || (idExtensionPendiente(visita) ? 'ID de extensión pendiente' : 'sin ID')
  const estadoCabecera = consultaFin ? 'Finalizada' : consultaInicio ? 'En atención' : llegada ? 'En espera' : 'Pendiente'
  const claseHecho = consultaInicio || regreso || peso || talla || cintura || cadera || firmados > 0 ? 'hecho' : 'pendiente'
  const visitaEtiqueta = identidad.motivo && !identidad.visita.toLocaleLowerCase('es').includes(identidad.motivo.toLocaleLowerCase('es'))
    ? `${identidad.visita} · ${identidad.motivo}`
    : identidad.visita
  const avisosCalendar = [...new Set((visita.alerts || [])
    .map(item => (typeof item === 'string' ? item : item.message || ''))
    .filter(msg => msg && !/matriz protocolar|identificador|modalidad operativa|no informa una visita|referencia calendar/i.test(msg))
    .filter(msg => !avisoRepiteConsentimiento(msg, consent.hallazgos, guia?.procedimientos || [])))]

  const bloqueConsulta = <section className="atencion-bloque atencion-pasos">
    <h3>Consulta médica</h3>
    <div className="atencion-pasos-acciones">
      {consultaInicio
        ? <div className="confirmacion-con-deshacer">
          <p className="confirmacion-paso">Inicio de atención médica · {consultaInicio}</p>
          <button type="button" className="secondary btn-deshacer-paso" onClick={onDeshacerConsultaInicio}>Deshacer</button>
        </div>
        : <button className="btn-paso-medico azul" type="button" onClick={onIniciarConsulta}>Iniciar atención</button>}
    </div>
  </section>

  const bloqueNotaProtocolo = notaProtocolo && (notaProtocolo.lineas?.length || notaProtocolo.alcance) ? (
    <details className="atencion-bloque atencion-nota-protocolo">
      <summary>Nota del protocolo · Cortisol</summary>
      <div className="atencion-nota-protocolo-cuerpo">
        {notaProtocolo.alcance ? <p className="atencion-nota-protocolo-alcance">{notaProtocolo.alcance}</p> : null}
        {notaProtocolo.lineas?.length ? (
          <ul className="atencion-nota-protocolo-lineas">
            {notaProtocolo.lineas.map((linea, indice) => (
              <li key={`nota-prot-${notaProtocolo.id}-${indice}`}>{linea}</li>
            ))}
          </ul>
        ) : null}
      </div>
    </details>
  ) : null

  const bloqueConsent = (consent.firmar.length > 0 || consent.revisar.length > 0) && <section className="atencion-bloque">
    <h3>Consentimientos</h3>
    <div className="atencion-consent">
      {consent.hallazgos.map(alerta => {
        if (alerta.accion === 'revisar') {
          return <p className="alerta-fci-banner revision" key={`rev-${alerta.texto}`}>
            {alerta.etiqueta} · {alerta.texto}{alerta.condicion ? ` · ${alerta.condicion}` : ''}{alerta.opcional ? ' · opcional' : ''}
          </p>
        }
        if (alerta.accion !== 'firmar') return null
        const pasosCi = pasosConsentimiento(alerta.texto)
        const etiquetaGrupo = etiquetaConsentimiento(alerta.texto)
        return <div className="atencion-fci-grupo" key={`ci-${alerta.texto}`}>
          <p className="atencion-fci-titulo">{etiquetaGrupo}{alerta.opcional ? ' · opcional' : ''}{alerta.condicion ? ` · ${alerta.condicion}` : ''}</p>
          <div className="atencion-pasos-acciones">
            {pasosCi.map(paso => {
              const hora = horaClave(visita.id, paso.clave)
              return hora
                ? <div className="confirmacion-con-deshacer" key={`ok-${paso.clave}`}>
                  <p className="confirmacion-paso fci">{paso.etiqueta} · {hora}</p>
                  <button type="button" className="secondary btn-deshacer-paso" onClick={() => void onDeshacerClave(paso.clave, paso.etiqueta)}>Deshacer</button>
                </div>
                : <button className="btn-paso-medico fci" type="button" key={`btn-${paso.clave}`} onClick={() => void onMarcarClave(paso.clave)} disabled={!consultaInicio}>
                  {paso.etiqueta}
                </button>
            })}
          </div>
        </div>
      })}
    </div>
  </section>

  const bloqueEa = (compacto: boolean) => consultaInicio && <section className="atencion-bloque">
    <h3>Eventos adversos y medicación</h3>
    <div className="atencion-si-no">
      <div className="atencion-si-no-fila">
        <span>Eventos adversos</span>
        <div className="atencion-si-no-acciones">
          <button type="button" className={`atencion-toggle si ${eaLocal === 'si' ? 'activo' : ''}`} onClick={() => { setEaLocal('si'); guardarFlag({ eventos_adversos: 'si' }) }}>Sí</button>
          <button type="button" className={`atencion-toggle no ${eaLocal === 'no' ? 'activo' : ''}`} onClick={() => { setEaLocal('no'); guardarFlag({ eventos_adversos: 'no' }) }}>No</button>
        </div>
      </div>
      <div className="atencion-si-no-fila">
        <span>Cambio en medicación concomitante</span>
        <div className="atencion-si-no-acciones">
          <button type="button" className={`atencion-toggle si ${medLocal === 'si' ? 'activo' : ''}`} onClick={() => { setMedLocal('si'); guardarFlag({ med_concomitante: 'si' }) }}>Sí</button>
          <button type="button" className={`atencion-toggle no ${medLocal === 'no' ? 'activo' : ''}`} onClick={() => { setMedLocal('no'); guardarFlag({ med_concomitante: 'no' }) }}>No</button>
        </div>
      </div>
    </div>
    <label className="atencion-detalle-label">Detalle
      <textarea
        className={`atencion-nota${compacto ? ' atencion-nota-compacta' : ''}`}
        rows={compacto ? 2 : 3}
        value={detalleLocal}
        onChange={evento => setDetalleLocal(evento.target.value)}
        onFocus={evento => { if (compacto) evento.currentTarget.rows = 5 }}
        onBlur={evento => { guardarFlag({ detalle: detalleLocal }); if (compacto) evento.currentTarget.rows = 2 }}
        placeholder="Describí el evento adverso o el cambio de medicación, si corresponde"
      />
    </label>
    {!compacto && <p className="atencion-hint">Se guarda al marcar Sí/No o al salir del texto.</p>}
  </section>

  const tildeMismaHora = <label className="atencion-misma-hora">
    <input type="checkbox" checked={mismaHoraPaFc} onChange={evento => setMismaHoraPaFc(evento.target.checked)} />
    Misma hora PA y FC
  </label>

  const campoHora = (toma: number, lado: 'pa' | 'fc') => {
    const valor = lado === 'pa' ? horaPaDe(toma) : horaFcDe(toma)
    return <label className="atencion-hora-libre">{mismaHoraPaFc ? 'Hora' : 'Hora libre'}
      <input
        type="time"
        value={valor}
        onChange={evento => marcarHoraLocal(toma, lado, evento.target.value)}
        onBlur={evento => void persistirHoraToma(toma, lado, evento.target.value)}
      />
    </label>
  }

  const bloquePa = <section className="atencion-bloque">
    <div className="atencion-bloque-cab">
      <h3>Presión arterial</h3>
      <button type="button" className="secondary atencion-mas" onClick={() => setSlotsPa(n => n + 1)}>+ toma</button>
    </div>
    {tildeMismaHora}
    <div className="atencion-tomas">
      {listaPa.map(toma => {
        return <div className="atencion-toma" key={`pa-${toma}`}>
          <span className="atencion-toma-label">Toma {toma}</span>
          {campoHora(toma, 'pa')}
          <label>Sistólica
            <input inputMode="decimal" value={paValor(toma, 'sistolica')} onChange={evento => setBorradorPa(actual => ({ ...actual, [toma]: { sistolica: evento.target.value, diastolica: paValor(toma, 'diastolica') } }))} onBlur={() => void persistirPa(toma)} placeholder="mmHg" />
          </label>
          <span className="atencion-sep">/</span>
          <label>Diastólica
            <input inputMode="decimal" value={paValor(toma, 'diastolica')} onChange={evento => setBorradorPa(actual => ({ ...actual, [toma]: { sistolica: paValor(toma, 'sistolica'), diastolica: evento.target.value } }))} onBlur={() => void persistirPa(toma)} placeholder="mmHg" />
          </label>
        </div>
      })}
    </div>
  </section>

  const bloqueFc = <section className="atencion-bloque">
    <div className="atencion-bloque-cab">
      <h3>Frecuencia cardíaca</h3>
      <button type="button" className="secondary atencion-mas" onClick={() => setSlotsFc(n => n + 1)}>+ toma</button>
    </div>
    {!mismaHoraPaFc && <p className="atencion-hint">Hora libre · independiente de PA</p>}
    <div className="atencion-tomas">
      {listaFc.map(toma => {
        return <div className="atencion-toma" key={`fc-${toma}`}>
          <span className="atencion-toma-label">Toma {toma}</span>
          {campoHora(toma, 'fc')}
          <label>FC
            <input inputMode="decimal" value={fcValor(toma)} onChange={evento => setBorradorFc(actual => ({ ...actual, [toma]: evento.target.value }))} onBlur={() => void persistir('fc', fcValor(toma), toma)} placeholder="lpm" />
          </label>
        </div>
      })}
    </div>
  </section>

  const bloqueAntro = <section className="atencion-bloque">
    <h3>Antropometría</h3>
    <div className="atencion-antro">
      <label>Peso (kg)
        <input inputMode="decimal" value={peso} onChange={evento => setPeso(evento.target.value)} onBlur={() => void persistir('peso', peso)} />
      </label>
      <label>Altura (cm)
        <input inputMode="decimal" value={talla} readOnly={tallaBloqueada} onChange={evento => setTalla(evento.target.value)} onBlur={() => { if (tallaBloqueada) return; void persistir('talla', talla) }} />
        {tallaOrigen && tallaBloqueada && <small className="atencion-hint">Altura {tallaOrigen} · <button type="button" className="linkish" onClick={() => setTallaBloqueada(false)}>corregir</button></small>}
        {!tallaOrigen && !valorDe(mediciones, visita.id, 'talla') && <small className="atencion-hint">Se toma una vez y se reutiliza en visitas siguientes</small>}
      </label>
      <label>Cintura (cm)
        <input inputMode="decimal" value={cintura} onChange={evento => setCintura(evento.target.value)} onBlur={() => void persistir('cintura', cintura)} />
      </label>
      <label>Cadera (cm)
        <input inputMode="decimal" value={cadera} onChange={evento => setCadera(evento.target.value)} onBlur={() => void persistir('cadera', cadera)} />
      </label>
      <div className="atencion-calc">
        <span>IMC<strong>{imc || '—'}</strong></span>
        <span>Cintura/altura<strong>{ratio || '—'}</strong></span>
      </div>
    </div>
  </section>

  const bloqueSv = <section className="atencion-bloque">
    <div className="atencion-bloque-cab">
      <h3>SV · temperatura y frecuencia respiratoria</h3>
      {!svActivo && <button type="button" className="secondary atencion-mas" onClick={() => setSvActivo(true)}>+ Activar</button>}
      {svActivo && !(temperatura || fr) && <button type="button" className="secondary atencion-mas" onClick={() => setSvActivo(false)}>Ocultar</button>}
    </div>
    {svActivo && <div className="atencion-antro">
      <label>Temperatura (°C)
        <input inputMode="decimal" value={temperatura} onChange={evento => setTemperatura(evento.target.value)} onBlur={() => void persistir('temperatura', temperatura)} placeholder="36.5" />
      </label>
      <label>Frecuencia respiratoria (rpm)
        <input inputMode="decimal" value={fr} onChange={evento => setFr(evento.target.value)} onBlur={() => void persistir('fr', fr)} placeholder="16" />
      </label>
    </div>}
    {!svActivo && <p className="atencion-hint">Opcional. Activá solo si el esquema o la consulta lo requieren.</p>}
  </section>

  const bloqueEcg = (pideEcg || Boolean(horaEcg)) && <section className="atencion-bloque atencion-ecg" id={`atencion-ecg-${visita.id}`}>
    <h3>ECG</h3>
    <div className="atencion-pasos-acciones">
      {horaEcg
        ? <div className="confirmacion-con-deshacer">
          <p className="confirmacion-paso verde">ECG realizado · {horaEcg}</p>
          {onDeshacerEcg && <button type="button" className="secondary btn-deshacer-paso" onClick={onDeshacerEcg}>Deshacer</button>}
        </div>
        : <button className="btn-paso-medico verde" type="button" onClick={onEcg} disabled={!consultaInicio}>{modoTablet ? 'Marcar ECG realizado' : 'ECG realizado'}</button>}
    </div>
  </section>

  const bloqueCierre = <section className="atencion-bloque atencion-pasos">
    <h3>Cierre de atención</h3>
    <div className="atencion-pasos-acciones">
      {consultaFin
        ? <div className="confirmacion-con-deshacer">
          <p className="confirmacion-paso verde">Finalizar atención médica · {consultaFin}</p>
          <button type="button" className="secondary btn-deshacer-paso" onClick={onDeshacerConsultaFin}>Deshacer</button>
        </div>
        : <button className="btn-paso-medico verde" type="button" onClick={onFinalizarConsulta} disabled={!consultaInicio}>Finalizar atención médica</button>}
      {consultaFin && <p className="aviso-listo-lab">LISTO PARA LABORATORIO</p>}
      {consultaFin && <p className="aviso-listo-iwrs">LISTO PARA IWRS</p>}
      {horaIwrs && <p className="aviso-listo-iwrs">Coordinación registró el contacto con IWRS · {horaIwrs}</p>}
      {horaIwrs && pideDispensa && (horaDispensa
        ? <div className="confirmacion-con-deshacer">
          <p className="confirmacion-paso verde">Dispensación de IP · {horaDispensa}</p>
          {onDeshacerDispensa && <button type="button" className="secondary btn-deshacer-paso" onClick={onDeshacerDispensa}>Deshacer</button>}
        </div>
        : <button className="btn-paso-medico verde" type="button" onClick={onDispensa}>Registrar dispensación de IP</button>)}
      {horaIwrs && pideAplicacion && (horaAplicacion
        ? <div className="confirmacion-con-deshacer">
          <p className="confirmacion-paso verde">Aplicación de IP · {horaAplicacion}</p>
          {onDeshacerAplicacion && <button type="button" className="secondary btn-deshacer-paso" onClick={onDeshacerAplicacion}>Deshacer</button>}
        </div>
        : <button className="btn-paso-medico verde" type="button" onClick={onAplicacion}>Registrar aplicación de IP</button>)}
      {regreso
        ? <div className="confirmacion-con-deshacer">
          <p className="confirmacion-paso">Regreso al médico registrado · {regreso}</p>
          {onDeshacerRegreso && <button type="button" className="secondary btn-deshacer-paso" onClick={onDeshacerRegreso}>Deshacer</button>}
        </div>
        : <button className="btn-paso-medico azul" type="button" onClick={onRegreso}>Regresó al médico</button>}
    </div>
  </section>

  const bloqueNota = (compacto: boolean) => <section className="atencion-bloque">
    <h3>Nota para Coordinación</h3>
    <textarea
      className={`atencion-nota${compacto ? ' atencion-nota-compacta' : ''}`}
      rows={compacto ? 2 : 3}
      value={notaLocal}
      onChange={evento => setNotaLocal(evento.target.value)}
      onFocus={evento => { if (compacto) evento.currentTarget.rows = 5 }}
      onBlur={evento => { guardarFlag({ texto: notaLocal }); if (compacto) evento.currentTarget.rows = 2 }}
      placeholder="Indicaciones o comentarios que Coordinación debe leer"
    />
    {!compacto && <p className="atencion-hint">Se guarda al salir del cuadro. Coordinación la ve en la misma cita.</p>}
  </section>

  const pideSvGuia = /temp|fr\b|respira|signos vitales/i.test(nombresDeGuiaLocal(visita, guia).join(' '))
  const bloqueSignosTablet = <section className="atencion-bloque atencion-signos-tablet">
    <div className="atencion-bloque-cab">
      <h3>Signos vitales</h3>
      {tildeMismaHora}
    </div>
    <div className="atencion-signos-grupo">
      <div className="atencion-bloque-cab">
        <h4>Presión arterial</h4>
        <button type="button" className="secondary atencion-mas" onClick={() => setSlotsPa(n => n + 1)}>+ toma</button>
      </div>
      <div className="atencion-tomas">
        {listaPa.map(toma => {
          return <div className="atencion-toma" key={`pa-${toma}`}>
            <span className="atencion-toma-label">Toma {toma}</span>
            {campoHora(toma, 'pa')}
            <label>Sistólica
              <input inputMode="decimal" value={paValor(toma, 'sistolica')} onChange={evento => setBorradorPa(actual => ({ ...actual, [toma]: { sistolica: evento.target.value, diastolica: paValor(toma, 'diastolica') } }))} onBlur={() => void persistirPa(toma)} placeholder="mmHg" />
            </label>
            <span className="atencion-sep">/</span>
            <label>Diastólica
              <input inputMode="decimal" value={paValor(toma, 'diastolica')} onChange={evento => setBorradorPa(actual => ({ ...actual, [toma]: { sistolica: paValor(toma, 'sistolica'), diastolica: evento.target.value } }))} onBlur={() => void persistirPa(toma)} placeholder="mmHg" />
            </label>
          </div>
        })}
      </div>
    </div>
    <div className="atencion-signos-grupo">
      <div className="atencion-bloque-cab">
        <h4>Frecuencia cardíaca</h4>
        <button type="button" className="secondary atencion-mas" onClick={() => setSlotsFc(n => n + 1)}>+ toma</button>
      </div>
      <div className="atencion-tomas">
        {listaFc.map(toma => {
          return <div className="atencion-toma" key={`fc-${toma}`}>
            <span className="atencion-toma-label">Toma {toma}</span>
            {campoHora(toma, 'fc')}
            <label>FC
              <input inputMode="decimal" value={fcValor(toma)} onChange={evento => setBorradorFc(actual => ({ ...actual, [toma]: evento.target.value }))} onBlur={() => void persistir('fc', fcValor(toma), toma)} placeholder="lpm" />
            </label>
          </div>
        })}
      </div>
    </div>
  </section>

  const bloqueAntroTablet = <section className="atencion-bloque atencion-antro-tablet">
    <h3>Antropometría</h3>
    <div className="atencion-antro atencion-antro-compacta">
      <label>Peso (kg)
        <input inputMode="decimal" value={peso} onChange={evento => setPeso(evento.target.value)} onBlur={() => void persistir('peso', peso)} />
      </label>
      <label>Altura (cm)
        <input inputMode="decimal" value={talla} readOnly={tallaBloqueada} onChange={evento => setTalla(evento.target.value)} onBlur={() => { if (tallaBloqueada) return; void persistir('talla', talla) }} />
      </label>
      <label>Cintura (cm)
        <input inputMode="decimal" value={cintura} onChange={evento => setCintura(evento.target.value)} onBlur={() => void persistir('cintura', cintura)} />
      </label>
      <label>Cadera (cm)
        <input inputMode="decimal" value={cadera} onChange={evento => setCadera(evento.target.value)} onBlur={() => void persistir('cadera', cadera)} />
      </label>
      <div className="atencion-calc">
        <span>IMC<strong>{imc || '—'}</strong></span>
        <span>C/A<strong>{ratio || '—'}</strong></span>
      </div>
    </div>
    {(tallaOrigen && tallaBloqueada) && <small className="atencion-hint">Altura {tallaOrigen} · <button type="button" className="linkish" onClick={() => setTallaBloqueada(false)}>corregir</button></small>}
    <div className="atencion-sv-fila">
      <div className="atencion-bloque-cab">
        <h4>Temperatura y FR</h4>
        {!svActivo && !(pideSvGuia) && <button type="button" className="secondary atencion-mas" onClick={() => setSvActivo(true)}>+ Activar</button>}
        {(svActivo || pideSvGuia) && !(temperatura || fr) && !pideSvGuia && <button type="button" className="secondary atencion-mas" onClick={() => setSvActivo(false)}>Ocultar</button>}
      </div>
      {(svActivo || pideSvGuia || temperatura || fr) && <div className="atencion-antro atencion-antro-compacta">
        <label>Temp (°C)
          <input inputMode="decimal" value={temperatura} onChange={evento => setTemperatura(evento.target.value)} onBlur={() => void persistir('temperatura', temperatura)} placeholder="36.5" />
        </label>
        <label>FR (rpm)
          <input inputMode="decimal" value={fr} onChange={evento => setFr(evento.target.value)} onBlur={() => void persistir('fr', fr)} placeholder="16" />
        </label>
      </div>}
    </div>
  </section>

  const resumenModal = resumenAbierto && modoTablet ? <ResumenVisita
    day={day}
    identidad={identidad}
    idParticipante={idParticipante}
    mediciones={mediciones}
    nota={{ ...nota, texto: notaLocal, eventos_adversos: eaLocal, med_concomitante: medLocal, detalle: detalleLocal }}
    consent={consent}
    pasosConsentimiento={pasosConsentimiento}
    etiquetaConsentimiento={etiquetaConsentimiento}
    consentimientoFirmado={consentimientoFirmado}
    horaClave={horaClave}
    llegada={llegada}
    consultaInicio={consultaInicio}
    consultaFin={consultaFin}
    regreso={regreso}
    pideEcg={pideEcg}
    horaEcg={horaEcg}
    horaLab={horaLab}
    horaIwrs={horaIwrs}
    horaDispensa={horaDispensa}
    horaAplicacion={horaAplicacion}
    pideDispensa={pideDispensa}
    pideAplicacion={pideAplicacion}
    guia={guia}
    onCerrar={() => setResumenAbierto(false)}
  /> : null

  if (!modoTablet) {
    return <article className={`puesto-card ${claseHecho}`}>
      <div className="puesto-card-top">
        <div className="puesto-identidad">
          {bloqueJornada ? <p className="eyebrow">{bloqueJornada}</p> : null}
          <strong>{nombre}</strong>
          <p>{identidad.protocolo} · {visitaEtiqueta} · {idParticipante}</p>
          {identidad.referencia ? <p className="ref-calendario">Calendar · {identidad.referencia}</p> : null}
          {sanitizeMedicalText(visita.physician || '') && <p>{sanitizeMedicalText(visita.physician || '')}</p>}
        </div>
        <div className="puesto-estado">
          {llegada ? <span className="puesto-pill llegada">Llegó · {llegada}</span> : <span className="puesto-pill espera">Sin llegada</span>}
          {llegada && espera && <span className={`puesto-pill ${esperaActiva ? 'espera-activa' : 'neutro'}`}>{esperaActiva ? `Espera · ${espera}` : `Esperó · ${espera}`}</span>}
          <span className={`puesto-pill ${consultaInicio ? 'ok' : 'espera'}`}>{consultaInicio ? `Ini · ${consultaInicio}` : 'Sin inicio'}</span>
          {(pideEcg || horaEcg) && <span className={`puesto-pill ${horaEcg ? 'ok' : 'espera'}`}>{horaEcg ? `ECG · ${horaEcg}` : 'ECG pendiente'}</span>}
          <span className={`puesto-pill ${consultaFin ? 'ok' : 'espera'}`}>{consultaFin ? `Fin · ${consultaFin}` : 'Sin fin'}</span>
          {consultaFin && <span className="puesto-pill listo-lab">LISTO LAB</span>}
          {consultaFin && <span className="puesto-pill listo-iwrs">LISTO IWRS</span>}
          <span className={`puesto-pill ${regreso ? 'ok' : 'espera'}`}>{regreso ? `Regreso · ${regreso}` : 'Sin regreso'}</span>
          {consent.firmar.length > 0 && <span className={`puesto-pill ${pendientes === 0 ? 'ok' : 'espera'}`}>{pendientes === 0 ? `CI · ${firmados}` : `CI pendientes · ${pendientes}`}</span>}
          {imc && <span className="puesto-pill neutro">IMC {imc}</span>}
        </div>
      </div>
      <div className="puesto-card-accion atencion-cuerpo">
        {estadoLocal && <p className={`atencion-estado-guardado ${/error/i.test(estadoLocal) ? 'error' : 'ok'}`}>{estadoLocal}</p>}
        {llegada && <p className="atencion-espera-linea">
          Recepción · llegada {llegada}
          {espera ? ` · ${esperaActiva ? 'esperando' : 'esperó'} ${espera}` : ''}
          {consultaInicio ? ` · consulta desde ${consultaInicio}` : ''}
          {consultaFin ? ` · finalizó ${consultaFin}` : ''}
        </p>}
        {bloqueConsulta}
        {bloqueNotaProtocolo}
        {avisosCalendar.length > 0 && <section className="atencion-bloque">
          <h3>Avisos de Calendar</h3>
          {avisosCalendar.map(aviso => <p className="atencion-hint" key={aviso}>{aviso}</p>)}
        </section>}
        {bloqueConsent}
        {bloqueEa(false)}
        {bloquePa}
        {bloqueFc}
        {bloqueAntro}
        {bloqueSv}
        {bloqueEcg}
        {bloqueCierre}
        {bloqueNota(false)}
        <p className="atencion-fecha-ref">{day}</p>
      </div>
    </article>
  }

  return <>
    <article className={`puesto-card atencion-tarjeta-tablet ${claseHecho}`}>
      <div className="atencion-cab-compacta">
        <div className="atencion-cab-id">
          <strong>{identidad.protocolo} · {visitaEtiqueta}</strong>
          {identidad.referencia ? <span className="ref-calendario">Calendar · {identidad.referencia}</span> : null}
          <span>ID {idParticipante}</span>
          <span className={`puesto-pill ${consultaFin ? 'ok' : consultaInicio ? 'llegada' : 'espera'}`}>{estadoCabecera}</span>
          {llegada && <span className="puesto-pill llegada">Llegó · {llegada}</span>}
          {consultaInicio && <span className="puesto-pill ok">Ini · {consultaInicio}</span>}
          {(pideEcg || horaEcg) && <span className={`puesto-pill ${horaEcg ? 'ok' : 'espera'}`}>{horaEcg ? `ECG · ${horaEcg}` : 'ECG pendiente'}</span>}
          {consultaFin && <span className="puesto-pill ok">Fin · {consultaFin}</span>}
          {consent.firmar.length > 0 && <span className={`puesto-pill ${pendientes === 0 ? 'ok' : 'espera'}`}>{pendientes === 0 ? `CI · ${firmados}` : `CI pend. · ${pendientes}`}</span>}
          {imc && <span className="puesto-pill neutro">IMC {imc}</span>}
        </div>
        <button type="button" className="btn-paso-medico azul atencion-btn-resumen" onClick={() => setResumenAbierto(true)}>Ver resumen de visita</button>
      </div>
      {estadoLocal && <p className={`atencion-estado-guardado ${/error/i.test(estadoLocal) ? 'error' : 'ok'}`}>{estadoLocal}</p>}
      {bloqueNotaProtocolo}
      {avisosCalendar.length > 0 && <section className="atencion-bloque">
        <h3>Avisos de Calendar</h3>
        {avisosCalendar.map(aviso => <p className="atencion-hint" key={aviso}>{aviso}</p>)}
      </section>}
      <div className="atencion-grid-tablet">
        <div className="atencion-col-izq">
          {bloqueConsulta}
          {bloqueConsent}
          {bloqueSignosTablet}
        </div>
        <div className="atencion-col-der">
          {bloqueEa(true)}
          {bloqueEcg}
          {bloqueAntroTablet}
          {bloqueCierre}
        </div>
      </div>
      <div className="atencion-pie">
        {bloqueNota(true)}
      </div>
    </article>
    {resumenModal}
  </>
}

function ResumenVisita({
  day,
  identidad,
  idParticipante,
  mediciones,
  nota,
  consent,
  pasosConsentimiento,
  etiquetaConsentimiento,
  consentimientoFirmado,
  horaClave,
  llegada,
  consultaInicio,
  consultaFin,
  regreso,
  pideEcg,
  horaEcg,
  horaLab,
  horaIwrs,
  horaDispensa,
  horaAplicacion,
  pideDispensa,
  pideAplicacion,
  guia,
  onCerrar,
}: {
  day: string
  identidad: { protocolo: string; visita: string }
  idParticipante: string
  mediciones: MedicionAtencion[]
  nota: NotaAtencion
  consent: { hallazgos: ConsentimientoHallazgo[]; firmar: ConsentimientoHallazgo[]; revisar: ConsentimientoHallazgo[] }
  pasosConsentimiento: (nombre: string) => { clave: string; etiqueta: string }[]
  etiquetaConsentimiento: (nombre: string) => string
  consentimientoFirmado: (citaId: string, nombre: string) => boolean
  horaClave: (citaId: string, clave: string) => string
  llegada: string
  consultaInicio: string
  consultaFin: string
  regreso: string
  pideEcg?: boolean
  horaEcg: string
  horaLab: string
  horaIwrs: string
  horaDispensa: string
  horaAplicacion: string
  pideDispensa?: boolean
  pideAplicacion?: boolean
  guia?: GuiaAtencion
  onCerrar: () => void
}) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [avisoCopia, setAvisoCopia] = useState('')
  const citaId = nota.cita_id
  const tomasPa = tomasDe(mediciones, citaId, 'sistolica')
  const tomasFc = tomasDe(mediciones, citaId, 'fc')
  const peso = valorDe(mediciones, citaId, 'peso')
  const talla = valorDe(mediciones, citaId, 'talla')
  const cintura = valorDe(mediciones, citaId, 'cintura')
  const cadera = valorDe(mediciones, citaId, 'cadera')
  const temperatura = valorDe(mediciones, citaId, 'temperatura')
  const fr = valorDe(mediciones, citaId, 'fr')
  const imc = imcDe(peso, talla)
  const procsGuia = nombresDeGuiaLocal({ id: citaId, procedures: [], calendar_indications: [] } as Visit, guia)

  async function copiarImagen() {
    const nodo = panelRef.current
    if (!nodo) return
    setAvisoCopia('Generando…')
    try {
      const rect = nodo.getBoundingClientRect()
      const ancho = Math.max(900, Math.ceil(rect.width))
      const alto = Math.max(Math.ceil(nodo.scrollHeight), Math.ceil(rect.height))
      const canvas = document.createElement('canvas')
      const escala = 2
      canvas.width = ancho * escala
      canvas.height = alto * escala
      const ctx = canvas.getContext('2d')
      if (!ctx) throw new Error('canvas')
      ctx.scale(escala, escala)
      ctx.fillStyle = '#ffffff'
      ctx.fillRect(0, 0, ancho, alto)
      const lineas: { texto: string; peso?: string; color?: string; size?: number }[] = []
      const push = (texto: string, opts: { peso?: string; color?: string; size?: number } = {}) => lineas.push({ texto, ...opts })
      push(`StudyFlow · Resumen de visita`, { peso: '700', size: 18, color: '#17324f' })
      push(`${identidad.protocolo} · ${identidad.visita} · ID ${idParticipante} · ${day}`, { size: 14, color: '#365572' })
      push('')
      push('Circuito', { peso: '700', size: 13, color: '#3d5a78' })
      push(`Llegada: ${llegada || 'Pendiente'}`)
      push(`Inicio atención: ${consultaInicio || 'Pendiente'}`)
      push(`Fin atención: ${consultaFin || 'Pendiente'}`)
      push(`Regreso médico: ${regreso || 'Pendiente'}`)
      push(`Laboratorio: ${horaLab || (consultaFin ? 'Listo / pendiente de marca' : 'Pendiente')}`)
      push(`IWRS: ${horaIwrs || (consultaFin ? 'Listo / pendiente de marca' : 'Pendiente')}`)
      if (pideEcg || horaEcg) push(`ECG: ${horaEcg || 'Pendiente'}`)
      if (pideDispensa) push(`Dispensación IP: ${horaDispensa || 'Pendiente'}`)
      if (pideAplicacion) push(`Aplicación IP: ${horaAplicacion || 'Pendiente'}`)
      push('')
      push('Consentimientos', { peso: '700', size: 13, color: '#3d5a78' })
      if (!consent.firmar.length && !consent.revisar.length) push('Sin CI en esquema')
      for (const item of consent.firmar) {
        const claves = pasosConsentimiento(item.texto)
        const horas = claves.map(paso => `${paso.etiqueta}: ${horaClave(citaId, paso.clave) || 'Pendiente'}`).join(' · ')
        push(`${etiquetaConsentimiento(item.texto)} · ${consentimientoFirmado(citaId, item.texto) ? 'Firmado' : 'Pendiente'}${horas ? ` · ${horas}` : ''}`)
      }
      for (const item of consent.revisar) push(`${item.etiqueta}: ${item.texto} (revisar)`)
      push('')
      push('Signos vitales', { peso: '700', size: 13, color: '#3d5a78' })
      for (const toma of tomasPa) {
        const sis = valorDe(mediciones, citaId, 'sistolica', toma)
        const dia = valorDe(mediciones, citaId, 'diastolica', toma)
        const hora = horaMedicion(mediciones, citaId, 'sistolica', toma) || horaMedicion(mediciones, citaId, 'diastolica', toma)
        if (sis || dia) push(`PA toma ${toma}: ${sis || '—'}/${dia || '—'} mmHg${hora ? ` · ${hora}` : ''}`)
      }
      for (const toma of tomasFc) {
        const fc = valorDe(mediciones, citaId, 'fc', toma)
        const hora = horaMedicion(mediciones, citaId, 'fc', toma)
        if (fc) push(`FC toma ${toma}: ${fc} lpm${hora ? ` · ${hora}` : ''}`)
      }
      push(`Peso ${peso || '—'} kg · Altura ${talla || '—'} cm · Cintura ${cintura || '—'} · Cadera ${cadera || '—'} · IMC ${imc || '—'}`)
      if (temperatura || fr) push(`Temp ${temperatura || '—'} °C · FR ${fr || '—'} rpm`)
      push('')
      push('EA / medicación', { peso: '700', size: 13, color: '#3d5a78' })
      push(`Eventos adversos: ${etiquetaSiNo(nota.eventos_adversos)}`)
      push(`Cambio med. concomitante: ${etiquetaSiNo(nota.med_concomitante)}`)
      if ((nota.detalle || '').trim()) push(`Detalle: ${nota.detalle}`)
      if ((nota.texto || '').trim()) {
        push('')
        push('Nota Coordinación', { peso: '700', size: 13, color: '#3d5a78' })
        push(nota.texto)
      }
      if (procsGuia.length) {
        push('')
        push('Según esquema', { peso: '700', size: 13, color: '#3d5a78' })
        push(procsGuia.join(' · '))
      }
      let y = 28
      for (const linea of lineas) {
        ctx.fillStyle = linea.color || '#243447'
        ctx.font = `${linea.peso || '500'} ${linea.size || 13}px system-ui, Segoe UI, sans-serif`
        const chunks = envolverTexto(ctx, linea.texto || ' ', ancho - 48)
        for (const chunk of chunks) {
          ctx.fillText(chunk, 24, y)
          y += (linea.size || 13) + 6
        }
      }
      const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/png'))
      if (!blob) throw new Error('blob')
      if (navigator.clipboard && 'ClipboardItem' in window) {
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })])
        setAvisoCopia('PNG copiado al portapapeles')
      } else {
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = `resumen-${identidad.protocolo}-${identidad.visita}-${idParticipante}.png`
        a.click()
        URL.revokeObjectURL(url)
        setAvisoCopia('PNG descargado')
      }
    } catch {
      setAvisoCopia('No se pudo copiar la imagen')
    }
  }

  return <div className="atencion-resumen-overlay" role="dialog" aria-modal="true" aria-label="Resumen de visita">
    <div className="atencion-resumen-panel">
      <div className="atencion-resumen-toolbar">
        <button type="button" className="btn-paso-medico azul" onClick={() => void copiarImagen()}>Copiar imagen</button>
        <button type="button" className="secondary btn-deshacer-paso" onClick={onCerrar}>Cerrar</button>
      </div>
      {avisoCopia && <p className="atencion-estado-guardado ok">{avisoCopia}</p>}
      <div className="atencion-resumen-ficha" ref={panelRef}>
        <header>
          <p className="eyebrow">RESUMEN DE VISITA</p>
          <h2>{identidad.protocolo} · {identidad.motivo && !identidad.visita.toLocaleLowerCase('es').includes(identidad.motivo.toLocaleLowerCase('es')) ? `${identidad.visita} · ${identidad.motivo}` : identidad.visita}</h2>
          {identidad.referencia ? <p className="ref-calendario">Calendar · {identidad.referencia}</p> : null}
          <p>ID {idParticipante} · {day}</p>
        </header>
        <div className="atencion-resumen-grid">
          <section>
            <h3>Circuito</h3>
            <ul>
              <li><span>Llegada</span><strong className={llegada ? 'ok' : 'pend'}>{llegada || 'Pendiente'}</strong></li>
              <li><span>Inicio atención</span><strong className={consultaInicio ? 'ok' : 'pend'}>{consultaInicio || 'Pendiente'}</strong></li>
              <li><span>Fin atención</span><strong className={consultaFin ? 'ok' : 'pend'}>{consultaFin || 'Pendiente'}</strong></li>
              <li><span>Regreso médico</span><strong className={regreso ? 'ok' : 'pend'}>{regreso || 'Pendiente'}</strong></li>
              <li><span>Laboratorio</span><strong className={horaLab ? 'ok' : 'pend'}>{horaLab || 'Pendiente'}</strong></li>
              <li><span>IWRS</span><strong className={horaIwrs ? 'ok' : 'pend'}>{horaIwrs || 'Pendiente'}</strong></li>
              {(pideEcg || horaEcg) && <li><span>ECG</span><strong className={horaEcg ? 'ok' : 'pend'}>{horaEcg || 'Pendiente'}</strong></li>}
              {pideDispensa && <li><span>IP dispensada</span><strong className={horaDispensa ? 'ok' : 'pend'}>{horaDispensa || 'Pendiente'}</strong></li>}
              {pideAplicacion && <li><span>IP aplicada</span><strong className={horaAplicacion ? 'ok' : 'pend'}>{horaAplicacion || 'Pendiente'}</strong></li>}
            </ul>
          </section>
          <section>
            <h3>Consentimientos</h3>
            {!consent.firmar.length && !consent.revisar.length && <p className="atencion-hint">Sin CI en esquema</p>}
            <ul>
              {consent.firmar.map(item => {
                const firmado = consentimientoFirmado(citaId, item.texto)
                const claves = pasosConsentimiento(item.texto)
                return <li key={item.texto}>
                  <span>{etiquetaConsentimiento(item.texto)}</span>
                  <strong className={firmado ? 'ok' : 'pend'}>{firmado ? 'Firmado' : 'Pendiente'}</strong>
                  {claves.map(paso => <small key={paso.clave}>{paso.etiqueta}: {horaClave(citaId, paso.clave) || '—'}</small>)}
                </li>
              })}
            </ul>
          </section>
          <section>
            <h3>Signos vitales</h3>
            <ul>
              {tomasPa.map(toma => {
                const sis = valorDe(mediciones, citaId, 'sistolica', toma)
                const dia = valorDe(mediciones, citaId, 'diastolica', toma)
                const hora = horaMedicion(mediciones, citaId, 'sistolica', toma) || horaMedicion(mediciones, citaId, 'diastolica', toma)
                if (!sis && !dia) return null
                return <li key={`pa-${toma}`}><span>PA {toma}</span><strong className="ok">{sis || '—'}/{dia || '—'}{hora ? ` · ${hora}` : ''}</strong></li>
              })}
              {tomasFc.map(toma => {
                const fc = valorDe(mediciones, citaId, 'fc', toma)
                const hora = horaMedicion(mediciones, citaId, 'fc', toma)
                if (!fc) return null
                return <li key={`fc-${toma}`}><span>FC {toma}</span><strong className="ok">{fc} lpm{hora ? ` · ${hora}` : ''}</strong></li>
              })}
              <li><span>Antropometría</span><strong>{peso || '—'} kg · {talla || '—'} cm · IMC {imc || '—'}</strong></li>
              {(temperatura || fr) && <li><span>SV</span><strong>{temperatura || '—'} °C · FR {fr || '—'}</strong></li>}
            </ul>
          </section>
          <section>
            <h3>EA / medicación</h3>
            <ul>
              <li><span>Eventos adversos</span><strong className={nota.eventos_adversos === 'si' ? 'pend' : nota.eventos_adversos === 'no' ? 'ok' : 'pend'}>{etiquetaSiNo(nota.eventos_adversos)}</strong></li>
              <li><span>Med. concomitante</span><strong className={nota.med_concomitante === 'si' ? 'pend' : nota.med_concomitante === 'no' ? 'ok' : 'pend'}>{etiquetaSiNo(nota.med_concomitante)}</strong></li>
            </ul>
            {(nota.detalle || '').trim() && <p className="atencion-resumen-nota">{nota.detalle}</p>}
            {(nota.texto || '').trim() && <p className="atencion-resumen-nota">{nota.texto}</p>}
          </section>
        </div>
      </div>
    </div>
  </div>
}

function envolverTexto(ctx: CanvasRenderingContext2D, texto: string, maxAncho: number) {
  const palabras = texto.split(/\s+/)
  const lineas: string[] = []
  let actual = ''
  for (const palabra of palabras) {
    const prueba = actual ? `${actual} ${palabra}` : palabra
    if (ctx.measureText(prueba).width > maxAncho && actual) {
      lineas.push(actual)
      actual = palabra
    } else actual = prueba
  }
  if (actual) lineas.push(actual)
  return lineas.length ? lineas : ['']
}
