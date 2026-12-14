import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { filtrarAvisosCaratula } from './caratulaAvisos'
import { esModalidadTelefonica, resolverModalidadLista } from './modalidadOperativa'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type Formulario = { id: number; titulo: string }
type Version = { id: number; titulo: string; numero: number; formularios: Formulario[] }
type Configuracion = { id: number; alias: string; estado: string; matriz_version_id: number }
type Procedimiento = { orden: number; nombre: string; instrucciones: string; fuente: string; categoria: string; formulario: string | null; campo: string | null; realizado: boolean }
type Vista = { id: number; alias: string; estado: string; procedimientos: Procedimiento[] }
type Observacion = { id: number; grupo: string; diseno: string; texto: string; detalle: string; estado: string; revisor: string | null; revisado_en: string | null }
type Informe = { aprobada: boolean; impresion_operativa: boolean; confirmadas: Observacion[]; pendientes: Observacion[]; historicas: Observacion[]; observaciones: Observacion[] }

export function Caratulas() {
  const [versiones, setVersiones] = useState<Version[]>([])
  const [configs, setConfigs] = useState<Configuracion[]>([])
  const [versionId, setVersionId] = useState<number | null>(null)
  const [alias, setAlias] = useState('')
  const [elegidos, setElegidos] = useState<number[]>([])
  const [aviso, setAviso] = useState('Ningún formulario queda seleccionado solo. La aprobación es del coordinador.')
  const [drive, setDrive] = useState('Drive sin conectar')
  const [enlaceGoogle, setEnlaceGoogle] = useState('')
  const [vista, setVista] = useState<Vista | null>(null)
  const [validacion, setValidacion] = useState<Informe | null>(null)
  const headers = { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }

  function cargar() {
    fetch(`${API}/api/clinical/caratulas/versiones`, { headers }).then(response => response.json()).then(setVersiones)
    fetch(`${API}/api/clinical/caratulas/configuraciones`, { headers }).then(response => response.json()).then((filas: Configuracion[]) => {
      setConfigs(filas)
      const borrador = filas.find(item => item.estado === 'borrador' && item.alias === 'V1')
      if (borrador) {
        fetch(`${API}/api/clinical/caratulas/configuraciones/${borrador.id}`, { headers }).then(response => response.json()).then(setVista)
        fetch(`${API}/api/clinical/caratulas/configuraciones/${borrador.id}/validacion`, { headers }).then(response => response.json()).then(setValidacion)
      }
    })
  }

  useEffect(() => {
    cargar()
    fetch(`${API}/api/drive/status`).then(response => response.json()).then(data => setDrive(data.conectado ? 'Drive conectado' : data.mensaje))
  }, [])

  const version = versiones.find(item => item.id === versionId) ?? null

  function guardar() {
    if (!versionId || !alias.trim() || elegidos.length === 0) {
      setAviso('Elegí la versión, el alias exacto de la visita y al menos un formulario de esa matriz.')
      return
    }
    fetch(`${API}/api/clinical/caratulas/configuraciones`, {
      method: 'POST', headers,
      body: JSON.stringify({
        alias: alias.trim(),
        matriz_version_id: versionId,
        procedimientos: elegidos.map((id, orden) => ({ formulario_id: id, orden: orden + 1, condicion: '', instrucciones: '' })),
      }),
    }).then(async response => {
      if (!response.ok) setAviso(await response.text())
      else { setAviso('Borrador guardado. Revisalo y aprobá solo si los procedimientos son los de la visita.'); setElegidos([]); cargar() }
    })
  }

  function aprobar(id: number) {
    fetch(`${API}/api/clinical/caratulas/configuraciones/${id}/aprobar`, { method: 'POST', headers })
      .then(() => { setAviso('Configuración aprobada para ese alias. No se copió el resto de la matriz.'); cargar() })
  }

  return <section className="coordination">
    <div className="page-heading"><div><p className="eyebrow">CARÁTULAS</p><h1>Configuración por visita</h1><p>Solo J2A-MC-GZVA usa el vínculo ya cargado. El alias tiene que ser el texto exacto de la visita, no el título de la hoja.</p></div></div>
    <p className="sync-notice">{drive}</p>
    <p><button className="secondary" type="button" onClick={() => {
      const ventana = window.open('', '_blank')
      setDrive('Abriendo el consentimiento de Google…')
      setEnlaceGoogle('')
      fetch(`${API}/api/drive/conectar`, { method: 'POST' })
        .then(async response => {
          const data = await response.json().catch(() => ({}))
          if (!response.ok || !data.url) {
            if (ventana) ventana.close()
            setDrive(data.detail || data.mensaje || 'No se pudo preparar la autorización de Google.')
            return
          }
          if (ventana) {
            ventana.location.href = data.url
            setDrive('Se abrió Google. Elegí tu cuenta institucional y aceptá los permisos de lectura.')
          } else {
            setEnlaceGoogle(data.url)
            setDrive('El navegador bloqueó la ventana automática. Abrí el consentimiento con el enlace.')
          }
        })
        .catch(() => { if (ventana) ventana.close(); setDrive('No se pudo contactar al servidor para abrir Google.') })
    }}>Conectar Google Drive</button></p>
    {enlaceGoogle && <p><a href={enlaceGoogle} target="_blank" rel="noopener">Abrir consentimiento de Google</a></p>}
    <p className="sync-notice">{aviso}</p>
    <label>Alias de la visita <input value={alias} onChange={event => setAlias(event.target.value)} placeholder="V1" /></label>
    <label> Versión de matriz <select value={versionId ?? ''} onChange={event => { setVersionId(Number(event.target.value)); setElegidos([]) }}>
      <option value="">Elegir</option>
      {versiones.map(item => <option key={item.id} value={item.id}>{item.titulo} · versión {item.numero} · {item.formularios.length} formularios</option>)}
    </select></label>
    {version && version.formularios.length === 0 && <p>Esta versión no tiene formularios importados. No se pueden inventar procedimientos.</p>}
    {version && version.formularios.map(item => <label key={item.id}><input type="checkbox" checked={elegidos.includes(item.id)} onChange={() => setElegidos(actual => actual.includes(item.id) ? actual.filter(id => id !== item.id) : [...actual, item.id])} /> {item.titulo}</label>)}
    <p><button className="primary" type="button" onClick={guardar}>Guardar borrador</button></p>
    {vista && vista.estado === 'borrador' && <VistaBorrador vista={vista} />}
    {vista && vista.estado === 'borrador' && <ListaJornada procedimientos={vista.procedimientos.map(fila => fila.nombre)} />}
    {vista && validacion && <Validacion configId={vista.id} informe={validacion} onCambio={informe => setValidacion(informe)} />}
    <table className="sc-table"><thead><tr><th>Alias</th><th>Versión</th><th>Estado</th><th></th></tr></thead>
      <tbody>{configs.map(item => <tr key={item.id}><td>{item.alias}</td><td>{item.matriz_version_id}</td><td>{item.estado}</td><td>{item.estado === 'borrador' && <button className="secondary" type="button" onClick={() => aprobar(item.id)}>Aprobar</button>}</td></tr>)}</tbody>
    </table>
  </section>
}

const GRUPOS: Record<string, string> = {
  caratula: 'Carátula, 29 procedimientos',
  hoja: 'Hoja de trabajo, 13 registros',
  correspondencia: 'Alpha y Drive',
  condicion: 'Condiciones pendientes',
  revision: 'Revisión clínica',
  hora: 'Hora de la segunda toma',
  paginacion: 'Páginas A4, carátula actual',
}

function Validacion({ configId, informe, onCambio }: { configId: number; informe: Informe; onCambio: (informe: Informe) => void }) {
  const headers = { 'Content-Type': 'application/json', 'X-Usuario-Id': '1' }
  function marcar(id: number, estado: string) {
    fetch(`${API}/api/clinical/caratulas/validacion/${id}`, { method: 'POST', headers, body: JSON.stringify({ estado }) })
      .then(() => fetch(`${API}/api/clinical/caratulas/configuraciones/${configId}/validacion`, { headers }).then(response => response.json()).then(onCambio))
  }
  const grupos = Object.keys(GRUPOS).map(grupo => ({ grupo, filas: informe.observaciones.filter(item => item.grupo === grupo) })).filter(item => item.filas.length)
  return <section className="audit-sheet">
    <h2>Validación de GZVA V1</h2>
    <p>No aprueba las plantillas ni habilita la impresión de visitas reales. Quien marca es el operador local ya existente.</p>
    <p>Confirmadas: {informe.confirmadas.length}. Pendientes: {informe.pendientes.length}.</p>
    <h3>Informe</h3>
    <p>Pendiente: {informe.pendientes.map(item => item.texto).join(' · ') || 'Nada pendiente.'}</p>
    <p>Confirmado: {informe.confirmadas.map(item => `${item.texto} (${item.estado}${item.revisor ? `, ${item.revisor}` : ''})`).join(' · ') || 'Todavía no hay observaciones revisadas ni justificadas.'}</p>
    {informe.historicas.length > 0 && <div>
      <h3>Histórico, carátula de dos páginas</h3>
      <p>Registro anterior. No forma parte de la validación del borrador actual y no se modifica.</p>
      <table className="sc-table"><thead><tr><th>Observación</th><th>Detalle</th><th>Estado</th></tr></thead>
        <tbody>{informe.historicas.map(fila => <tr key={fila.id}><td>{fila.texto}</td><td>{fila.detalle}</td><td>{fila.estado}</td></tr>)}</tbody>
      </table>
    </div>}
    {grupos.map(grupo => <div key={grupo.grupo}>
      <h3>{GRUPOS[grupo.grupo]}</h3>
      <table className="sc-table"><thead><tr><th>Observación</th><th>Detalle</th><th>Estado</th><th>Revisión</th></tr></thead>
        <tbody>{grupo.filas.map(fila => <tr key={fila.id}>
          <td>{fila.texto}</td>
          <td>{fila.detalle}</td>
          <td>{fila.estado}{fila.revisor ? ` · ${fila.revisor}` : ''}{fila.revisado_en ? ` · ${new Date(fila.revisado_en).toLocaleString('es-AR')}` : ''}</td>
          <td>
            <button type="button" className="secondary" onClick={() => marcar(fila.id, 'pendiente')}>Pendiente</button>
            <button type="button" className="secondary" onClick={() => marcar(fila.id, 'revisada')}>Revisada</button>
            <button type="button" className="secondary" onClick={() => marcar(fila.id, 'justificada')}>Justificada</button>
          </td>
        </tr>)}
        </tbody>
      </table>
    </div>)}
  </section>
}

function agrupar(filas: Procedimiento[]) {
  const grupos: { titulo: string | null; filas: Procedimiento[] }[] = []
  for (const fila of filas) {
    const titulo = fila.formulario
    const ultimo = grupos[grupos.length - 1]
    if (titulo && ultimo && ultimo.titulo === titulo) ultimo.filas.push(fila)
    else grupos.push({ titulo, filas: [fila] })
  }
  return grupos
}

export type VisitaDia = { citaId?: string; medico: string; protocolo: string; visita: string; participante: string; nombre?: string; modalidad?: string; telefono?: string; remis?: string; nacimiento?: string; discontinuado?: boolean; indicaciones: string[]; alertas: string[]; horarioCalendario: string; procedimientos?: string[]; items?: { nombre: string; condicion: string }[]; enfatizados?: string[]; avisosEtiquetaCalendar?: string[]; origenOperativo?: 'esquemas' | 'calendar' | 'vacio'; motivo?: string; motivoCita?: string; referenciaCalendario?: string; auditoria?: string; aviso?: string; jornadaId?: string; jornadaOrden?: number; jornadaBloque?: string; cargado?: { etiqueta: string; enlace: string; seccion: string; version: string; modificado?: string } | null }

const JORNADA: VisitaDia[] = [
  { medico: 'Médico ficticio B', protocolo: 'J2A-MC-GZVA', visita: 'V2', participante: 'FICTICIO-010', indicaciones: [], alertas: [], horarioCalendario: '11:00' },
  { medico: 'Médico ficticio A', protocolo: 'OTRO-001', visita: 'V1', participante: 'FICTICIO-003', indicaciones: [], alertas: ['Preparación previa'], horarioCalendario: '09:15' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V10', participante: 'FICTICIO-004', indicaciones: [], alertas: ['Visita fuera de ventana'], horarioCalendario: '16:40' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V3', participante: 'FICTICIO-002', indicaciones: [], alertas: [], horarioCalendario: '10:00' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V1', participante: 'FICTICIO-000', indicaciones: ['ECG de 12 derivaciones'], alertas: [], horarioCalendario: '08:00' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V2', participante: 'FICTICIO-001', indicaciones: ['Hacer también densitometría ósea'], alertas: [], horarioCalendario: '08:30', telefono: '11 0000-0001', remis: 'Sí · 07:40', nacimiento: '01/01/1980' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V8', participante: 'FICTICIO-008', indicaciones: [], alertas: [], horarioCalendario: '09:40', telefono: '11 0000-0002', remis: 'No', nacimiento: '02/02/1981' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V9', participante: 'FICTICIO-009', indicaciones: [], alertas: [], horarioCalendario: '09:50' },
  { medico: '', protocolo: 'FICTICIO', visita: 'V1', participante: 'FICTICIO-TEL', nombre: 'TELEFONICO FICTICIO', modalidad: 'Telefónica', indicaciones: [], alertas: [], horarioCalendario: '', telefono: '11 0000-0003', remis: 'Sí · 18:00', nacimiento: '03/03/1982' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V2', participante: 'FICTICIO-011', indicaciones: [], alertas: [], horarioCalendario: '09:00' },
  { medico: 'Médico ficticio A', protocolo: 'J2A-MC-GZVA', visita: 'V1', participante: 'FICTICIO-020', indicaciones: [], alertas: [], horarioCalendario: '08:20' },
  { medico: 'Médico ficticio B', protocolo: 'OTRO-001', visita: 'V3', participante: 'FICTICIO-030', indicaciones: [], alertas: ['Remis 08:00'], horarioCalendario: '12:10' },
  { medico: 'Médico ficticio B', protocolo: 'J2A-MC-GZVA', visita: 'V1', participante: 'FICTICIO-012', indicaciones: [], alertas: [], horarioCalendario: '13:00' },
  { medico: 'Médico ficticio B', protocolo: 'J2A-MC-GZVA', visita: 'V10', participante: 'FICTICIO-013', indicaciones: [], alertas: [], horarioCalendario: '15:00' },
  { medico: 'Médico ficticio C', protocolo: 'OTRO-001', visita: 'V2', participante: 'FICTICIO-040', indicaciones: [], alertas: ['Visita fuera de ventana'], horarioCalendario: '17:00' },
]

function ordenVisita(visita: string) {
  const explicita = visita.match(/\bV(\d+)\b/i)
  return explicita ? Number(explicita[1]) : 1e9
}

function esTelefonica(visita: VisitaDia) {
  return esModalidadTelefonica(resolverModalidadLista({
    modality: visita.modalidad,
    protocol: visita.protocolo,
    participant_name: visita.nombre || '',
    seccionGuia: visita.cargado?.seccion,
  }))
}

function compararJornada(a: VisitaDia, b: VisitaDia) {
  const finalA = a.medico === 'Médico sin definir' ? 1 : 0
  const finalB = b.medico === 'Médico sin definir' ? 1 : 0
  return finalA - finalB || Number(!a.medico) - Number(!b.medico) || a.medico.localeCompare(b.medico, 'es') || a.protocolo.localeCompare(b.protocolo, 'es') || (a.jornadaId || '').localeCompare(b.jornadaId || '', 'es') || (a.jornadaOrden || 0) - (b.jornadaOrden || 0) || ordenVisita(a.visita) - ordenVisita(b.visita) || a.participante.localeCompare(b.participante, 'es')
}

function ordenarLista(visitas: VisitaDia[]) {
  const presenciales = visitas.filter(visita => !esTelefonica(visita)).sort(compararJornada)
  const telefonicas = visitas.filter(esTelefonica).map(visita => ({ ...visita, medico: visita.medico || 'Médico sin definir' })).sort(compararJornada)
  return [...presenciales, ...telefonicas]
}

function agruparJornada(visitas: VisitaDia[]) {
  const ordenadas = ordenarLista(visitas)
  const grupos: { medico: string; protocolos: { protocolo: string; visitas: VisitaDia[] }[] }[] = []
  for (const visita of ordenadas) {
    let medico = grupos.find(grupo => grupo.medico === visita.medico)
    if (!medico) grupos.push(medico = { medico: visita.medico, protocolos: [] })
    let protocolo = medico.protocolos.find(item => item.protocolo === visita.protocolo)
    if (!protocolo) medico.protocolos.push(protocolo = { protocolo: visita.protocolo, visitas: [] })
    protocolo.visitas.push(visita)
  }
  return grupos
}

const HORARIOS_COORDINACION: Record<string, { etiqueta: string; coincide: (nombre: string) => boolean }[]> = {
  'J2A-MC-GZVA|V1': [
    { etiqueta: 'ECG', coincide: nombre => nombre.toLocaleLowerCase('es').includes('ecg') },
    { etiqueta: 'Extracción', coincide: nombre => nombre.toLocaleLowerCase('es').includes('extracci') },
  ],
}

function procedimientosVisita(visita: VisitaDia, procedimientos: string[]) {
  if (visita.procedimientos) return visita.procedimientos
  if (visita.motivo) return []
  const numero = visita.visita.match(/\bV\d+\b/i)?.[0]?.toUpperCase()
  return numero && HORARIOS_COORDINACION[`${visita.protocolo}|${numero}`] ? procedimientos : []
}

export function llevaHora(_visita: VisitaDia, nombre: string) {
  const texto = nombre.toLocaleLowerCase('es')
  if (/cuestionario/.test(texto)) return true
  if (/\b(ea|eas|aes)\b|eventos?\s+adversos?/.test(texto)) return true
  if (/signos\s+vitales|presi[oó]n\s+arterial|\b(pa|ta)\b/.test(texto)) return true
  if (/\becg\b/.test(texto)) return true
  if (/\blab(?:o|oratorio)?\b|extracci[oó]n|muestras?\s+pk|\bpk\b/.test(texto)) return true
  if (/\biwrs\b/.test(texto)) return true
  if (/aplicaci[oó]n|administraci[oó]n/.test(texto)) return true
  return false
}

export function camposHora(nombre: string) {
  if (!llevaHora({} as VisitaDia, nombre)) return []
  const varias = nombre.match(/x\s*(\d+)|\b(\d+)\s*tomas?\b/i)
  const cantidad = Number(varias?.[1] || varias?.[2] || 1)
  if (cantidad <= 1) return [nombre]
  return Array.from({ length: cantidad }, (_, indice) => `${nombre} · toma ${indice + 1}`)
}

function fechaCorta(iso?: string) {
  if (!iso) return ''
  const [year, month, day] = iso.slice(0, 10).split('-')
  return `${day}/${month}/${year}`
}

function etiquetaSeccion(seccion: string) {
  const rango = seccion.match(/visita\s+(\d+)\s+a\s+visita\s+(\d+)/i)
  if (rango) return `Visitas ${rango[1]}–${rango[2]}`
  const igual = seccion.match(/=\s*V\s*(\d+)/i)
  if (igual) return `V${igual[1]}`
  const una = seccion.match(/\bV\s*(\d+)\b/i)
  if (una) return `V${una[1]}`
  return seccion.replace(/:\s*$/, '')
}

function itemsVisita(visita: VisitaDia, procedimientos: string[]) {
  if (visita.items?.length) return visita.items
  return procedimientosVisita(visita, procedimientos).map(nombre => ({ nombre, condicion: '' }))
}

function avisosEstado(visita: VisitaDia) {
  const avisos: string[] = []
  const modalidad = resolverModalidadLista({
    modality: visita.modalidad,
    protocol: visita.protocolo,
    participant_name: visita.nombre || '',
    seccionGuia: visita.cargado?.seccion,
  })
  if (esModalidadTelefonica(modalidad)) avisos.push('Visita telefónica')
  if (visita.discontinuado) avisos.push('Discontinuado')
  return avisos
}

function textoItem(item: { nombre: string; condicion: string }) {
  if (!item.condicion || item.nombre.toLocaleLowerCase('es').includes(item.condicion.toLocaleLowerCase('es'))) return item.nombre
  return `${item.nombre} (${item.condicion})`
}

function altoConMargen(nodo: Element) {
  const estilo = getComputedStyle(nodo)
  return nodo.getBoundingClientRect().height + parseFloat(estilo.marginTop) + parseFloat(estilo.marginBottom)
}

/** Pagina por espacio útil. El encabezado de protocolo (y médico/sección) viaja con la primera visita: si no entra el bloque, pasa entero a la hoja siguiente. Sin salto forzado al terminar un protocolo. */
export function partirMedido(filas: VisitaDia[], medico: Record<string, number>, protocolo: Record<string, number>, visita: number[], util: number) {
  const paginas: VisitaDia[][] = []
  let pagina: VisitaDia[] = []
  let usado = 0
  const costo = (indice: number, enBlanco: boolean) => {
    const actual = filas[indice]
    const previa = enBlanco ? undefined : pagina[pagina.length - 1]
    const seccion = esTelefonica(actual) && (!previa || !esTelefonica(previa)) ? medico['Telefónicas'] || 0 : 0
    const encabezadoMedico = !previa || previa.medico !== actual.medico || (esTelefonica(actual) !== esTelefonica(previa || actual)) ? medico[actual.medico] || 0 : 0
    const encabezadoProtocolo = !previa || previa.medico !== actual.medico || previa.protocolo !== actual.protocolo || (esTelefonica(actual) !== esTelefonica(previa || actual)) ? protocolo[actual.protocolo] || 0 : 0
    return seccion + encabezadoMedico + encabezadoProtocolo + (visita[indice] || 0)
  }
  for (let indice = 0; indice < filas.length; indice += 1) {
    const actual = filas[indice]
    if (pagina.length && usado + costo(indice, false) > util) {
      paginas.push(pagina)
      pagina = []
      usado = 0
    }
    usado += costo(indice, pagina.length === 0)
    pagina.push(actual)
  }
  if (pagina.length) paginas.push(pagina)
  return paginas
}

export function HojasLista({ visitas, procedimientos, fecha }: { visitas: VisitaDia[]; procedimientos: string[]; fecha: string }) {
  const filas = ordenarLista(visitas)
  const medida = useRef<HTMLDivElement>(null)
  const firma = useRef('')
  const [paginas, setPaginas] = useState<VisitaDia[][]>([])
  useLayoutEffect(() => {
    const raiz = medida.current
    const hoja = raiz?.querySelector('.day-sheet')
    if (!hoja || !filas.length) {
      firma.current = ''
      setPaginas([])
      return
    }
    const estilo = getComputedStyle(hoja)
    // En media print la caja de medida queda display:none; no paginar con altos 0.
    if (estilo.display === 'none' || hoja.clientHeight < 40) return
    const encabezado = hoja.querySelector('.hoja-top')
    const util = hoja.clientHeight - parseFloat(estilo.paddingTop) - parseFloat(estilo.paddingBottom) - (encabezado ? altoConMargen(encabezado) : 0)
    if (util < 40) return
    const medicos: Record<string, number> = {}
    const protocolos: Record<string, number> = {}
    hoja.querySelectorAll('h2, h3').forEach(nodo => { medicos[nodo.textContent || ''] = Math.max(altoConMargen(nodo), 18) })
    hoja.querySelectorAll('h4').forEach(nodo => { protocolos[nodo.textContent || ''] = Math.max(altoConMargen(nodo), 14) })
    const altos = [...hoja.querySelectorAll('article.visita')].map((nodo, indice) => {
      const medido = altoConMargen(nodo)
      if (medido > 8) return medido
      const items = Math.max(1, (filas[indice]?.procedimientos || filas[indice]?.items || []).length + (filas[indice]?.alertas || []).length)
      return 48 + items * 18
    })
    const cortes = partirMedido(filas, medicos, protocolos, altos, util)
    const marca = cortes.map(pagina => pagina.map(visita => `${visita.medico}|${visita.protocolo}|${visita.visita}|${visita.participante}`).join(',')).join(';')
    if (marca === firma.current) return
    firma.current = marca
    setPaginas(cortes)
  }, [filas, procedimientos, fecha])
  return <div className="hojas-preview">
    {createPortal(<div className="medida-jornada" ref={medida} aria-hidden="true">
      <article className="day-sheet">
        <header className="hoja-top">
          <div><strong>CEMEDIC · Lista de trabajo del día</strong><p className="fecha-jornada">{fecha}</p></div>
          <div className="marca-der"><span className="page-no">Página 1 de 1</span></div>
        </header>
        {filas.map((visita, indice) => {
          const anterior = filas[indice - 1]
          return <div key={`medida-${visita.protocolo}-${visita.visita}-${visita.participante}`}>
            {esTelefonica(visita) && (!anterior || !esTelefonica(anterior)) && <h2 className="seccion-telefonicas">Telefónicas</h2>}
            {visita.medico && (!anterior || anterior.medico !== visita.medico || esTelefonica(visita) !== esTelefonica(anterior)) && <h3>{visita.medico}</h3>}
            {(!anterior || anterior.medico !== visita.medico || anterior.protocolo !== visita.protocolo) && <h4>{visita.protocolo}</h4>}
            <CuerpoVisita visita={visita} procedimientos={procedimientos} />
          </div>
        })}
      </article>
    </div>, document.body)}
    {visitas.length === 0 && <article className="day-sheet">
      <header className="hoja-top">
        <div><strong>CEMEDIC · Lista de trabajo del día</strong><p className="fecha-jornada">{fecha}</p></div>
        <div className="marca-der"><span className="page-no">Página 1 de 1</span></div>
      </header>
      <p className="vacia">Sin visitas para esta fecha</p>
    </article>}
    {paginas.map((pagina, indice) => <article className="day-sheet" key={indice}>
      <header className="hoja-top">
        <div><strong>CEMEDIC · Lista de trabajo del día</strong><p className="fecha-jornada">{fecha}</p></div>
        <div className="marca-der"><span className="page-no">Página {indice + 1} de {paginas.length}</span></div>
      </header>
      {pagina.map((visita, orden) => {
        const anterior = orden > 0 ? pagina[orden - 1] : undefined
        const nuevoMedico = orden === 0 || !anterior || anterior.medico !== visita.medico || esTelefonica(visita) !== esTelefonica(anterior)
        const nuevoProtocolo = orden === 0 || nuevoMedico || !anterior || anterior.protocolo !== visita.protocolo
        const mismaJornada = Boolean(visita.jornadaId) && anterior && anterior.jornadaId === visita.jornadaId
        const abreJornada = Boolean(visita.jornadaId) && !mismaJornada
        return <div key={`${visita.protocolo}-${visita.visita}-${visita.participante}-${visita.citaId || orden}`}>
          {esTelefonica(visita) && (orden === 0 || !anterior || !esTelefonica(anterior)) && <h2 className="seccion-telefonicas">Telefónicas</h2>}
          {nuevoMedico && visita.medico && <h3>{visita.medico}</h3>}
          {nuevoProtocolo && <h4>{visita.protocolo}</h4>}
          {abreJornada && <p className="jornada-print-titulo">Jornada vinculada · {visita.nombre || 'Participante'}</p>}
          <CuerpoVisita visita={visita} procedimientos={procedimientos} jornadaAgrupada={Boolean(visita.jornadaId)} />
        </div>
      })}
    </article>)}
  </div>
}

function metaOperativa(visita: VisitaDia) {
  const modalidad = resolverModalidadLista({
    modality: visita.modalidad,
    protocol: visita.protocolo,
    participant_name: visita.nombre || '',
    seccionGuia: visita.cargado?.seccion,
  })
  const partes = [
    visita.participante || 'sin ID',
    visita.visita || '',
    visita.motivoCita || '',
    visita.aviso || '',
    `Modalidad ${modalidad}`,
    visita.telefono ? `Tel. ${visita.telefono}` : '',
    visita.remis ? `Remís ${visita.remis}` : '',
  ].map(item => item.trim()).filter(Boolean)
  return partes.join(' · ')
}

function CuerpoVisita({ visita, procedimientos, jornadaAgrupada = false }: { visita: VisitaDia; procedimientos: string[]; jornadaAgrupada?: boolean }) {
  const items = itemsVisita(visita, procedimientos)
  const nombres = items.map(item => item.nombre)
  const filtrado = visita.enfatizados
    ? {
      avisos: visita.alertas || [],
      enfatizados: visita.enfatizados,
      avisosEtiquetaCalendar: visita.avisosEtiquetaCalendar || [],
    }
    : filtrarAvisosCaratula(nombres, visita.alertas, {
      enfatizarCoincidencias: visita.origenOperativo === 'calendar',
    })
  const hayProcedimientos = items.length > 0
  const etiquetarCalendar = new Set(filtrado.avisosEtiquetaCalendar)
  const avisosFila = filtrado.avisos.map(alerta => ({
    original: alerta,
    texto: alerta.startsWith('Remis') ? `Horario del remis: ${alerta.replace(/^Remis\s*/, '')}` : alerta,
  }))
  return <article className={`visita${jornadaAgrupada ? ' visita-jornada-bloque' : ''}${visita.origenOperativo === 'calendar' ? ' visita-calendar' : ''}`}>
    <header className="visita-cab">
      <p className="visita-nombre">
        <strong>{jornadaAgrupada ? (visita.jornadaBloque || visita.visita) : (visita.nombre || 'No informado')}</strong>
        {avisosEstado(visita).map(aviso => <strong className="aviso-estado" key={aviso}>{aviso}</strong>)}
      </p>
      {!jornadaAgrupada && <p className="visita-meta">{metaOperativa(visita)}</p>}
      {jornadaAgrupada && <p className="visita-meta">{visita.participante} · {visita.visita}{visita.motivoCita ? ` · ${visita.motivoCita}` : ''}{visita.aviso ? ` · ${visita.aviso}` : ''}</p>}
      {visita.referenciaCalendario ? <p className="ref-calendario">Calendar · {visita.referenciaCalendario}</p> : null}
      {visita.origenOperativo === 'calendar' ? <p className="origen-calendar">Según Calendar · sin esquema en ESQUEMAS</p> : null}
    </header>
    {visita.motivo && !hayProcedimientos ? <p className="resumen fila-lista">{visita.motivo}</p> : <ul className="procs">
      {items.map((item, indice) => {
        const enfatizado = filtrado.enfatizados.includes(item.nombre)
        const conHora = llevaHora(visita, item.nombre)
        return <li key={`${indice}-${item.nombre}`} className={enfatizado ? 'proc-enfatizado' : undefined}>
          <span className="texto"><span className="punto">·</span>{textoItem(item)}{visita.jornadaBloque ? ` · ${visita.jornadaBloque}` : ''}</span>
          <span className="hora-slot">{conHora ? <span className="guia-hora"><b className="etiqueta">Hora</b><i /><b>:</b><i /></span> : null}</span>
        </li>
      })}
      {!visita.motivo && !hayProcedimientos && <li>
        <span className="texto"><span className="punto">·</span>Procedimientos de Drive sin cargar</span>
        <span className="hora-slot" aria-hidden="true" />
      </li>}
      {avisosFila.map(alerta => {
        const etiquetar = etiquetarCalendar.has(alerta.original)
        return <li className={etiquetar ? 'fila-aviso aviso-calendar' : 'fila-aviso'} key={alerta.texto}>
          <span className="texto">
            <span className="punto">·</span>
            {etiquetar ? <span className="etiqueta-aviso-calendar">Aviso de Calendar</span> : null}
            {etiquetar ? ' ' : null}{alerta.texto}
          </span>
          <span className="hora-slot" aria-hidden="true" />
        </li>
      })}
    </ul>}
    {visita.motivo && !hayProcedimientos && avisosFila.map(alerta => {
      const etiquetar = etiquetarCalendar.has(alerta.original)
      return <p className={etiquetar ? 'alerta fila-lista aviso-calendar' : 'alerta fila-lista'} key={alerta.texto}>
        {etiquetar ? <span className="etiqueta-aviso-calendar">Aviso de Calendar</span> : null}
        {etiquetar ? ' ' : null}{alerta.texto}
      </p>
    })}
    {visita.cargado && visita.cargado.etiqueta !== 'calendar' && <p className="origen-drive"><a href={visita.cargado.enlace}>Drive</a> · {etiquetaSeccion(visita.cargado.seccion)} · {fechaCorta(visita.cargado.modificado)}</p>}
    <p className="notas"><span>Notas</span></p>
  </article>
}

function ListaJornada({ procedimientos }: { procedimientos: string[] }) {
  return <>
    <p><button className="secondary" type="button" onClick={() => { document.body.classList.add('print-jornada'); window.print(); document.body.classList.remove('print-jornada') }}>Vista previa de la lista del día</button></p>
    <HojasLista visitas={JORNADA} procedimientos={procedimientos} fecha="07/10/2026" />
  </>
}

function VistaBorrador({ vista }: { vista: Vista }) {
  return <>
    <p>
      <button className="secondary" type="button" onClick={() => { document.body.classList.add('print-borrador'); window.print(); document.body.classList.remove('print-borrador') }}>Vista previa de la carátula</button>
      <button className="secondary" type="button" onClick={() => { document.body.classList.add('print-hoja'); window.print(); document.body.classList.remove('print-hoja') }}>Vista previa de la hoja de trabajo</button>
      <button className="secondary" type="button" disabled>Imprimir carátula y hoja juntas</button>
    </p>
    <p className="sync-notice">Las dos siguen en borrador. La impresión operativa se habilita solo cuando ambas estén aprobadas.</p>
    <PaginaCaratula procedimientos={vista.procedimientos} />
    <HojaTrabajo procedimientos={vista.procedimientos} />
    <section className="audit-sheet">
      <h2>Auditoría y configuración</h2>
      <p>No se imprime en la carátula. El borrador no está aprobado.</p>
      <table className="sc-table"><thead><tr><th>Orden</th><th>Procedimiento</th><th>Categoría</th><th>Correspondencia Alpha</th><th>Campo</th><th>Origen de la fila</th><th>Indicación</th></tr></thead>
        <tbody>{vista.procedimientos.map(fila => <tr key={fila.orden} className={fila.categoria === 'revision' ? 'revision' : undefined}>
          <td>{fila.orden}</td><td>{fila.nombre}</td><td>{fila.categoria === 'revision' ? 'Revisión clínica' : fila.categoria}</td><td>{fila.formulario || '—'}</td><td>{fila.campo || '—'}</td><td>Drive / SC</td><td>{fila.instrucciones}</td>
        </tr>)}</tbody>
      </table>
      <p>Trazabilidad, fuera de la carátula: «ECG de 12 derivaciones» coincide con el procedimiento 21 y no se agrega de nuevo. «Hacer también densitometría ósea» y «Hacer los cuestionarios antes del consentimiento» no están respaldadas por Drive. No entran como procedimientos ni reordenan la visita.</p>
      <p>«Antes de la extracción» no figura como instrucción de V1. Se había deducido del orden y se retiró de la carátula. El ECG sigue antes de la extracción.</p>
      <p>Pendiente del sponsor, fuera de V1: C-SSRS en V2. Eventos adversos está en la matriz de selección y no entra porque la planilla de V1 no lo indica.</p>
    </section>
  </>
}

function PaginaCaratula({ procedimientos }: { procedimientos: Procedimiento[] }) {
  return <article className="cover-sheet draft-sheet page-1">
    <p className="marca-caratula"><span className="draft-mark">Borrador de prueba</span><span className="page-no">Página 1 de 1</span></p>
    <header><p>CEMEDIC · V1 - Selección, versión 5</p><h2>Carátula de visita</h2></header>
    <dl className="draft-id">
      <div><dt>Participante</dt><dd>FICTICIO-001</dd></div>
      <div><dt>Protocolo</dt><dd>J2A-MC-GZVA</dd></div>
      <div><dt>Visita</dt><dd>V1</dd></div>
      <div><dt>Fecha</dt><dd>07/10/2026</dd></div>
      <div><dt>Médico</dt><dd>Médico ficticio</dd></div>
    </dl>
    <ol className="procedimientos">
      {procedimientos.map(fila => <li key={fila.orden}><span className="box" />{fila.nombre}</li>)}
    </ol>
    <section className="notas-operativas">
      <h3>Notas operativas</h3>
      <span /><span /><span />
    </section>
  </article>
}

function conciliar(procedimientos: string[], indicaciones: string[]) {
  const ruido = new Set(['hacer', 'tambien', 'también', 'para', 'esta', 'este', 'visita', 'del', 'los', 'las', 'con', 'una', 'uno', 'que'])
  const piezas = (texto: string) => texto.toLocaleLowerCase('es').normalize('NFD').replace(/[\u0300-\u036f]/g, '').split(/[^a-z0-9]+/).filter(pieza => pieza && !ruido.has(pieza) && (pieza.length >= 4 || pieza === 'ecg' || pieza === 'imc' || pieza === 'fsh'))
  return indicaciones.filter(indicacion => !procedimientos.some(nombre => piezas(indicacion).some(pieza => piezas(nombre).includes(pieza))))
}

const REGISTRO: Record<number, { etiqueta: string; hora: boolean; dato: string }[]> = {
  1: [{ etiqueta: 'Horario de inicio de lectura del consentimiento', hora: true, dato: '' }],
  2: [{ etiqueta: 'Horario de fin del proceso de toma del consentimiento informado', hora: true, dato: '' }],
  11: [{ etiqueta: 'Hora', hora: true, dato: '' }, { etiqueta: 'PA sistólica', hora: false, dato: '' }, { etiqueta: 'PA diastólica', hora: false, dato: '' }, { etiqueta: 'FC', hora: false, dato: '' }],
  12: [{ etiqueta: 'PA sistólica', hora: false, dato: '' }, { etiqueta: 'PA diastólica', hora: false, dato: '' }, { etiqueta: 'FC', hora: false, dato: '' }],
  13: [{ etiqueta: 'Hora', hora: true, dato: '' }, { etiqueta: 'PA sistólica', hora: false, dato: '' }, { etiqueta: 'PA diastólica', hora: false, dato: '' }, { etiqueta: 'FC', hora: false, dato: '' }],
  16: [{ etiqueta: 'Altura (cms)', hora: false, dato: '' }],
  17: [{ etiqueta: 'Peso (kg)', hora: false, dato: '' }],
  18: [{ etiqueta: 'P.Cintura | Primera medición', hora: false, dato: '' }, { etiqueta: 'P.Cintura | Segunda medición', hora: false, dato: '' }],
  19: [{ etiqueta: 'IMC', hora: false, dato: '' }],
  21: [{ etiqueta: 'Horario de realización del ECG', hora: true, dato: '' }, { etiqueta: 'Resultado', hora: false, dato: 'Normal · Anormal NO clínicamente significativo · No evaluable · Anormal clínicamente significativo' }],
  22: [{ etiqueta: 'Horario de recolección de las muestras', hora: true, dato: '' }],
  23: [{ etiqueta: '¿Se realizó la prueba de FSH sérica para confirmar el estado posmenopáusico?', hora: false, dato: 'Sí / No' }],
  24: [{ etiqueta: '¿Se realizó una prueba de embarazo en suero?', hora: false, dato: 'Sí / No' }],
}

const OPCIONES_ECG = ['Normal', 'Anormal NO clínicamente significativo', 'No evaluable', 'Anormal clínicamente significativo']

export type CitaHoja = { participante: string; protocolo: string; visita: string; fecha: string; medico: string }

const PLANTILLA_GZVA_V1 = { estado: 'borrador' as const, versionPublicada: 0 }

export function plantillaHoja(protocolo: string, visita: string) {
  const codigo = protocolo.replace(/^J2A-MC-/i, '').trim().toUpperCase()
  const numero = visita.match(/\bV(\d+)\b/i)
  if (codigo === 'GZVA' && numero?.[1] === '1') return PLANTILLA_GZVA_V1
  return null
}

export function pieHoja(plantilla: { estado: 'borrador' | 'publicada'; versionPublicada: number }) {
  if (plantilla.estado !== 'publicada') return 'GZVA · Visita 1 · Borrador'
  return `GZVA · Visita 1 · Hoja de trabajo v${plantilla.versionPublicada}`
}

export function HojaTrabajo({ procedimientos, cita, pie, comparar = true }: { procedimientos: Procedimiento[]; cita?: CitaHoja; pie?: string; comparar?: boolean }) {
  const datos = cita || { participante: 'FICTICIO-001', protocolo: 'J2A-MC-GZVA', visita: 'V1', fecha: '07/10/2026', medico: 'Médico ficticio' }
  const marca = pie || pieHoja(PLANTILLA_GZVA_V1)
  return <>
    <div className="hojas-preview">
    <article className="worksheet v1">
      <header className="hoja-top">
        <div><strong>CEMEDIC</strong><h2>Hoja de trabajo</h2></div>
        <div className="marca-der"><span className="draft-mark">Borrador de prueba</span><span className="page-no">Página 1 de 1</span></div>
      </header>
      <dl className="hoja-id">
        <div><dt>Participante / ID</dt><dd>{datos.participante}</dd></div>
        <div><dt>Protocolo</dt><dd>{datos.protocolo}</dd></div>
        <div><dt>Visita</dt><dd>{datos.visita}</dd></div>
        <div><dt>Fecha</dt><dd>{datos.fecha}</dd></div>
        <div><dt>Médico</dt><dd>{datos.medico}</dd></div>
      </dl>
      <section className="bloque">
        <h3>Consentimiento informado</h3>
        <div className="fila-horas">
          <p>Inicio de lectura <GuiaHora /></p>
          <p>Fin del consentimiento <GuiaHora /></p>
        </div>
      </section>
      <section className="bloque">
        <h3>Tensión arterial</h3>
        <table className="grilla tension">
          <colgroup><col className="col-toma" /><col className="col-hora" /><col /><col /><col /></colgroup>
          <thead><tr><th>Toma</th><th>Hora</th><th>PA sistólica</th><th>PA diastólica</th><th>FC</th></tr></thead>
          <tbody>
            <tr><td>Primera</td><td><GuiaHora /></td><td /><td /><td /></tr>
            <tr><td>Segunda</td><td><GuiaHora punteada /></td><td /><td /><td /></tr>
            <tr><td>Tercera</td><td><GuiaHora /></td><td /><td /><td /></tr>
          </tbody>
        </table>
      </section>
      <section className="bloque">
        <h3>Antropometría</h3>
        <table className="grilla medidas">
          <colgroup><col className="etiq" /><col className="valor" /><col className="etiq" /><col className="valor" /></colgroup>
          <tbody>
            <tr><th>Altura (cms)</th><td /><th>Peso (kg)</th><td /></tr>
            <tr><th>Circunferencia de cintura · Primera medición</th><td /><th>Circunferencia de cintura · Segunda medición</th><td /></tr>
            <tr><th>IMC</th><td /><td colSpan={2} /></tr>
          </tbody>
        </table>
      </section>
      <section className="bloque">
        <h3>ECG de 12 derivaciones</h3>
        <p className="hora-ecg">Hora <GuiaHora /></p>
        <p className="regla">Marcar una opción</p>
        <ul className="opciones">
          <li><span className="caja" />{OPCIONES_ECG[0]}</li>
          <li><span className="caja" />{OPCIONES_ECG[2]}</li>
          <li className="larga"><span className="caja" />{OPCIONES_ECG[1]}</li>
          <li className="larga"><span className="caja" />{OPCIONES_ECG[3]}</li>
        </ul>
      </section>
      <section className="bloque">
        <h3>Extracción de laboratorio</h3>
        <p>Hora de recolección <GuiaHora /></p>
      </section>
      <section className="bloque">
        <h3>FSH sérica <small>Condicional · cuando corresponda · pendiente de revisión</small></h3>
        <p className="pregunta">¿Se realizó la prueba de FSH sérica para confirmar el estado posmenopáusico?</p>
        <p className="sino"><span className="caja" />Sí <span className="caja" />No</p>
      </section>
      <section className="bloque">
        <h3>Embarazo sérico <small>Condicional · IOCBP · pendiente de revisión</small></h3>
        <p className="pregunta">¿Se realizó una prueba de embarazo en suero?</p>
        <p className="sino"><span className="caja" />Sí <span className="caja" />No</p>
      </section>
      <section className="bloque cierre">
        <h3>Observaciones</h3>
        <div className="obs" />
        <HojaFirma />
      </section>
      <p className="pie-hoja">{marca}</p>
    </article>
    </div>
    {comparar && <section className="audit-sheet">
      <h2>Comparación</h2>
      <p>La carátula lista los procedimientos de Drive. La hoja de trabajo registra solo campos de Alpha. La hora de la segunda toma no existe en Alpha y queda fuera de la hoja.</p>
      <table className="sc-table"><thead><tr><th>Procedimiento</th><th>Carátula</th><th>Hoja de trabajo</th></tr></thead>
        <tbody>{procedimientos.map(fila => <tr key={fila.orden}>
          <td>{fila.orden}. {fila.nombre}</td>
          <td>Verificación</td>
          <td>{REGISTRO[fila.orden] ? REGISTRO[fila.orden].map(campo => campo.etiqueta).join(' · ') : 'No. No tiene un resultado verificable para anotar.'}</td>
        </tr>)}</tbody>
      </table>
    </section>}
  </>
}

function HojaEncabezado({ titulo, marca }: { titulo: string; marca: string }) {
  return <header className="hoja-top">
    <div><strong>CEMEDIC</strong><small>Centro de Especialidades Médicas</small></div>
    <div><h2>{titulo}</h2><span className="draft-mark">{marca}</span></div>
    <table className="hoja-id"><tbody><tr>
      <td>Protocolo / estudio<br />J2A-MC-GZVA<br />V1 - Selección, versión 5</td>
      <td>Participante / ID<br />FICTICIO-001</td>
      <td>Visita<br />V1</td>
      <td>Fecha<br />07/10/2026<br />Médico ficticio</td>
    </tr></tbody></table>
  </header>
}

function GuiaHora({ punteada = false }: { punteada?: boolean }) {
  return <span className={punteada ? 'guia-hora punteada' : 'guia-hora'}><i /><b>:</b><i /></span>
}

function HojaFirma() {
  return <div className="hoja-firma">
    <div className="firma"><span className="linea" /><small>Firma</small></div>
    <div className="sello"><span className="linea" /><small>Sello / aclaración</small></div>
    <div className="fecha"><span className="linea" /><small>Fecha</small></div>
  </div>
}
