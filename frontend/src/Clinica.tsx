import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type Campo = {
  clave: string
  tipo: string
  etiqueta: string
  obligatorio?: boolean
  opciones?: string | null
  catalogo?: string | null
  sync_to?: string | null
  placeholder?: string
  campos?: Campo[]
}

type Formulario = {
  titulo: string
  orden: number
  campos: Campo[]
  condiciones: { origen: string; destinos: string[] }[]
  pendientes: string[]
}

type Visita = {
  id: number
  estado: string
  definicion: { formularios: Formulario[] }
  respuestas: { clave: string; fila: number; valor: unknown }[]
  filas: { clave: string; orden: number }[]
  documentos: { clave: string | null; fila: number; recibido: boolean; fecha: string | null; verificado: boolean; observaciones: string | null }[]
  evoluciones: { id: number; texto: string }[]
}

function esNo(valor: unknown) {
  return valor === false || valor === 'no' || valor === 'No' || valor === 'NO'
}

function ocultos(formulario: Formulario, valores: Record<string, unknown>) {
  const claves = new Set(formulario.campos.map(campo => campo.clave))
  const salida = new Set<string>()
  for (const condicion of formulario.condiciones || []) {
    if (!claves.has(condicion.origen) || !esNo(valores[condicion.origen])) continue
    for (const destino of condicion.destinos) {
      if (claves.has(destino)) salida.add(destino)
    }
  }
  return salida
}

function vacio(valor: unknown) {
  return valor === undefined || valor === null || valor === ''
}

function obligatoriosPendientes(formulario: Formulario, respuestas: Visita['respuestas'], filas: Visita['filas']) {
  const mapa = Object.fromEntries(respuestas.filter(item => item.fila === 0).map(item => [item.clave, item.valor]))
  const escondidos = ocultos(formulario, mapa)
  const lista: string[] = []
  for (const campo of formulario.campos) {
    if (escondidos.has(campo.clave) || campo.tipo === 'DividerField' || campo.tipo === 'TextField' || campo.tipo === 'BMIField') continue
    if (campo.tipo === 'ArrayField') {
      const ordenes = filas.filter(fila => fila.clave === campo.clave).map(fila => fila.orden)
      for (const orden of ordenes) {
        for (const hijo of campo.campos || []) {
          if (!hijo.obligatorio || hijo.tipo === 'DividerField' || hijo.tipo === 'TextField') continue
          const valor = respuestas.find(item => item.clave === hijo.clave && item.fila === orden)?.valor
          if (vacio(valor)) lista.push(hijo.etiqueta)
        }
      }
      continue
    }
    if (campo.obligatorio && !(campo.campos || []).length && vacio(mapa[campo.clave])) lista.push(campo.etiqueta)
  }
  return lista
}

function ListaRepetible({ campo, filas, respuestas, editable, onChange, visitaId, headers, documentos, catalogos }: {
  campo: Campo
  filas: number[]
  respuestas: { clave: string; fila: number; valor: unknown }[]
  editable: boolean
  onChange: (filas: number[], respuestas: { clave: string; fila: number; valor: unknown }[]) => void
  visitaId: number
  headers: Record<string, string>
  documentos: Visita['documentos']
  catalogos: Record<string, { codigo: string; titulo: string }[]>
}) {
  function valor(clave: string, fila: number) {
    return respuestas.find(item => item.clave === clave && item.fila === fila)?.valor
  }
  function cambiar(clave: string, fila: number, valorNuevo: unknown) {
    const otras = respuestas.filter(item => !(item.clave === clave && item.fila === fila))
    onChange(filas, [...otras, { clave, fila, valor: valorNuevo }])
  }
  function agregar() {
    const orden = filas.length ? Math.max(...filas) + 1 : 1
    onChange([...filas, orden], respuestas)
  }
  function quitar(orden: number) {
    onChange(filas.filter(fila => fila !== orden), respuestas.filter(item => item.fila !== orden || !(campo.campos || []).some(hijo => hijo.clave === item.clave)))
  }
  return <section className="array-field">
    <h3>{campo.etiqueta}</h3>
    {filas.map((orden, indice) => <article key={orden}>
      <header>Registro {indice + 1}</header>
      {(campo.campos || []).map(hijo => <CampoControl key={hijo.clave} campo={hijo} disabled={!editable} visitaId={visitaId} fila={orden} headers={headers} documentos={documentos} catalogos={catalogos} valor={valor(hijo.clave, orden)} onChange={nuevo => cambiar(hijo.clave, orden, nuevo)} />)}
      {editable && <button type="button" onClick={() => quitar(orden)}>Eliminar registro</button>}
    </article>)}
    {editable && <button type="button" onClick={agregar}>Agregar registro</button>}
    {filas.length === 0 && <p className="field-note">Sin registros</p>}
  </section>
}
function Papel({ campo, visitaId, fila, headers, documentos, disabled }: { campo: Campo; visitaId: number; fila: number; headers: Record<string, string>; documentos: Visita['documentos']; disabled: boolean }) {
  const previo = documentos.find(item => item.clave === campo.clave && item.fila === fila)
  const [recibido, setRecibido] = useState(previo?.recibido === true)
  const [fecha, setFecha] = useState(previo?.fecha || '')
  const [verificado, setVerificado] = useState(previo?.verificado === true)
  const [observaciones, setObservaciones] = useState(previo?.observaciones || '')
  const [aviso, setAviso] = useState('')
  async function registrar() {
    const respuesta = await fetch(`${API}/api/clinical/ejecucion/visitas/${visitaId}/documentos`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ clave: campo.clave, fila, recibido, fecha: fecha || null, verificado, observaciones }),
    })
    setAviso(respuesta.ok ? 'Control registrado' : 'No se pudo registrar')
  }
  return <fieldset>
    <legend>{campo.etiqueta}</legend>
    <p className="field-note">Documento en papel. No hay copia digital.</p>
    <label className="check"><input type="checkbox" disabled={disabled} checked={recibido} onChange={event => setRecibido(event.target.checked)} /> Recibido</label>
    <label>Fecha<input type="date" disabled={disabled} value={fecha} onChange={event => setFecha(event.target.value)} /></label>
    <label className="check"><input type="checkbox" disabled={disabled} checked={verificado} onChange={event => setVerificado(event.target.checked)} /> Verificado</label>
    <label>Observaciones<textarea disabled={disabled} value={observaciones} onChange={event => setObservaciones(event.target.value)} /></label>
    {disabled ? null : <button type="button" onClick={registrar}>Registrar control</button>}
    {aviso && <p className="field-note">{aviso}</p>}
  </fieldset>
}

function CampoControl({ campo, valor, onChange, disabled = false, visitaId, fila = 0, headers, documentos = [], catalogos = {} }: { campo: Campo; valor: unknown; onChange: (valor: unknown) => void; disabled?: boolean; visitaId?: number; fila?: number; headers?: Record<string, string>; documentos?: Visita['documentos']; catalogos?: Record<string, { codigo: string; titulo: string }[]> }) {
  if (campo.tipo === 'FileUploadField' && visitaId && headers) {
    return <Papel campo={campo} visitaId={visitaId} fila={fila} headers={headers} documentos={documentos} disabled={disabled} />
  }
  if (campo.tipo === 'SnomedField') {
    return <label>{campo.etiqueta}<input disabled={disabled} value={String(valor ?? '')} onChange={event => onChange(event.target.value)} placeholder="Sin búsqueda SNOMED" /><span className="field-note">No hay un servicio SNOMED confirmado. No se inventan resultados.</span></label>
  }
  if (campo.tipo === 'BMIField') {
    return <label>{campo.etiqueta}<input disabled value={String(valor ?? '')} placeholder="Se calcula con altura y peso" /></label>
  }
  if (campo.tipo === 'PersonalHistoryOpenItemsField' || campo.tipo === 'DrugsOpenItemsField' || campo.tipo === 'AdverseEventsOpenItemsField' || campo.tipo === 'AdverseEventsAsyncField') {
    return <p className="field-note">{campo.etiqueta}. La definición importada no trae ítems para este tipo.</p>
  }
  if (campo.tipo === 'DividerField' || campo.tipo === 'TextField') return <p className="field-note">{campo.etiqueta}</p>
  if (campo.tipo === 'BooleanField' || campo.tipo === 'YesNoField') {
    return <label className="check"><input type="checkbox" disabled={disabled} checked={valor === true} onChange={event => onChange(event.target.checked)} /> {campo.etiqueta}</label>
  }
  if (campo.tipo === 'MultiLineField') {
    return <label>{campo.etiqueta}<textarea disabled={disabled} value={String(valor ?? '')} onChange={event => onChange(event.target.value)} /></label>
  }
  if (campo.tipo === 'RadioField' || campo.tipo === 'SelectField' || campo.tipo === 'SelectAsyncField') {
    const delCatalogo = campo.catalogo ? catalogos[campo.catalogo] || [] : []
    const propias = (campo.opciones || '').split('\n').filter(Boolean).map(opcion => ({ codigo: opcion, titulo: opcion }))
    const opciones = delCatalogo.length ? delCatalogo : propias
    return <label>{campo.etiqueta}<select disabled={disabled} value={String(valor ?? '')} onChange={event => onChange(event.target.value)}><option value="" />{opciones.map(opcion => <option key={opcion.codigo} value={opcion.codigo}>{opcion.titulo}</option>)}</select></label>
  }
  if (campo.tipo === 'MultiCheckBoxField') {
    return <label>{campo.etiqueta}<input value={String(valor ?? '')} onChange={event => onChange(event.target.value)} placeholder="valores separados por coma" /></label>
  }
  const tipo = campo.tipo === 'IntegerField' || campo.tipo === 'DecimalField' ? 'number' : campo.tipo === 'DateField' ? 'date' : campo.tipo === 'TimeField' ? 'time' : 'text'
  return <label>{campo.etiqueta}<input disabled={disabled} type={tipo} value={String(valor ?? '')} placeholder={campo.placeholder || ''} onChange={event => onChange(tipo === 'number' ? Number(event.target.value) : event.target.value)} /></label>
}

type Medicion = { variable: string; toma: number | null; valor: string; unidad: string | null; hora: string | null; seccion: string | null; anterior: string | null; basal: string | null; referencia_alpha: string }
type VisitaHistorico = { visita: string; visita_id: string; fecha: string | null; basal: boolean; captura: string; mediciones: Medicion[] }
type Historico = { participante: string; protocolo: string; visitas: VisitaHistorico[] }

function medida(visita: VisitaHistorico, variable: string, toma?: number) {
  return visita.mediciones.find(item => item.variable === variable && (toma === undefined || item.toma === toma))
}

function textoMedida(item: Medicion | undefined, vacio: string) {
  if (!item) return vacio
  const extra = [item.anterior ? `anterior ${item.anterior}` : '', item.basal ? `basal ${item.basal}` : ''].filter(Boolean).join(' · ')
  return `${item.valor} ${item.unidad || ''}${extra ? ` (${extra})` : ''}`.trim()
}

function TablaHistorico({ historico }: { historico: Historico }) {
  return <table className="historico-tabla">
    <thead><tr><th>Visita</th><th>Fecha</th><th>Peso</th><th>Talla</th><th>Cintura</th><th>IMC</th><th>PA y FC</th><th>Inicio del consentimiento</th><th>Fin del consentimiento</th><th>Horarios</th><th>Eventos adversos</th><th>Referencia Alpha</th></tr></thead>
    <tbody>
      {historico.visitas.map(visita => {
        const tomas = [...new Set(visita.mediciones.filter(item => item.variable.startsWith('pa_') || item.variable === 'fc').map(item => item.toma))].sort((a, b) => (a || 0) - (b || 0))
        const refs = [...new Set(visita.mediciones.map(item => item.referencia_alpha).filter(Boolean))]
        return <tr key={visita.visita_id}>
          <td>{visita.visita}{visita.captura === 'parcial' ? ' · Captura parcial' : ''}{visita.captura === 'sin_mediciones' ? ' · Sin mediciones importadas' : ''}</td>
          <td>{visita.fecha || ''}</td>
          <td>{textoMedida(medida(visita, 'peso'), '')}</td>
          <td>{textoMedida(medida(visita, 'talla'), '')}</td>
          <td>{visita.mediciones.filter(item => item.variable === 'cintura').map(item => textoMedida(item, '')).join(' · ')}</td>
          <td>{textoMedida(medida(visita, 'imc'), visita.captura === 'sin_mediciones' ? '' : 'Sin dato registrado')}</td>
          <td>{textoMedida(medida(visita, 'consentimiento_inicio'), visita.captura === 'sin_mediciones' ? '' : 'Sin dato registrado')}</td>
          <td>{textoMedida(medida(visita, 'consentimiento_fin'), visita.captura === 'sin_mediciones' ? '' : 'Sin dato registrado')}</td>
          <td>{visita.mediciones.filter(item => item.variable === 'horario').map(item => `${item.seccion || 'Horario'} ${item.hora || item.valor}`).join(' · ') || (visita.captura === 'sin_mediciones' ? '' : 'Sin dato registrado')}</td>
          <td>{textoMedida(medida(visita, 'eventos_adversos'), visita.captura === 'sin_mediciones' ? '' : 'Sin dato registrado')}</td>
          <td>{tomas.map(toma => {
            const sistolica = medida(visita, 'pa_sistolica', toma || undefined)
            const diastolica = medida(visita, 'pa_diastolica', toma || undefined)
            const fc = medida(visita, 'fc', toma || undefined)
            const hora = sistolica?.hora || diastolica?.hora || fc?.hora || ''
            return `Toma ${toma || 1}${hora ? ` ${hora}` : ''} ${textoMedida(sistolica, '')} / ${textoMedida(diastolica, '')} FC ${textoMedida(fc, '')}`
          }).join(' · ')}</td>
          <td>{refs.join(' · ')}</td>
        </tr>
      })}
    </tbody>
  </table>
}

export function Clinica() {
  const [usuario, setUsuario] = useState(localStorage.getItem('studyflow-usuario') || '')
  const [protocolos, setProtocolos] = useState<{ id: number; codigo: string; titulo: string }[]>([])
  const [matrices, setMatrices] = useState<{ id: number; codigo_logico: number; versiones: { id: number; numero: number; titulo: string; estado: string }[] }[]>([])
  const [visita, setVisita] = useState<Visita | null>(null)
  const [catalogos, setCatalogos] = useState<Record<string, { codigo: string; titulo: string }[]>>({})
  const [aviso, setAviso] = useState('')
  const [sucio, setSucio] = useState(false)
  const [faltanCierre, setFaltanCierre] = useState<string[]>([])
  const [protocoloCodigo, setProtocoloCodigo] = useState('')
  const [participanteCodigo, setParticipanteCodigo] = useState('')
  const [opcionesHistorico, setOpcionesHistorico] = useState<{ protocolos: string[]; participantes: { participante: string; protocolo: string }[] }>({ protocolos: [], participantes: [] })
  const [historico, setHistorico] = useState<Historico | null>(null)
  const headers = { 'Content-Type': 'application/json', 'X-Usuario-Id': usuario }

  useEffect(() => {
    if (!usuario) return
    fetch(`${API}/api/clinical/ejecucion/protocolos`, { headers }).then(response => response.json()).then(setProtocolos).catch(() => setAviso('No se pudieron leer los protocolos'))
    fetch(`${API}/api/clinical/ejecucion/catalogos`, { headers }).then(response => response.json()).then(setCatalogos).catch(() => setCatalogos({}))
  }, [usuario])

  useEffect(() => {
    if (!usuario) return
    fetch(`${API}/api/clinical/historico/opciones`, { headers })
      .then(response => response.json())
      .then(data => setOpcionesHistorico({ protocolos: data.protocolos || [], participantes: data.participantes || [] }))
      .catch(() => setOpcionesHistorico({ protocolos: [], participantes: [] }))
  }, [usuario])

  async function elegir(protocoloId: number) {
    const elegido = protocolos.find(item => item.id === protocoloId)
    if (elegido) setProtocoloCodigo(elegido.codigo)
    const response = await fetch(`${API}/api/clinical/ejecucion/protocolos/${protocoloId}/matrices`, { headers })
    setMatrices(await response.json())
  }

  async function verHistorico() {
    if (!participanteCodigo.trim() || !protocoloCodigo.trim()) {
      setAviso('Elegí el protocolo y el participante.')
      return
    }
    const respuesta = await fetch(`${API}/api/clinical/historico?participante=${encodeURIComponent(participanteCodigo.trim())}&protocolo=${encodeURIComponent(protocoloCodigo.trim())}`, { headers })
    if (!respuesta.ok) { setAviso('No se pudo leer el histórico.'); return }
    setHistorico(await respuesta.json())
    setAviso('')
  }

  async function abrir(versionId: number) {
    setAviso('')
    const participante = await fetch(`${API}/api/clinical/ejecucion/participantes`, { method: 'POST', headers, body: JSON.stringify({ protocolo_id: protocolos[0].id, codigo: `PRUEBA-${Date.now()}` }) })
    const creado = await participante.json()
    const visitaRes = await fetch(`${API}/api/clinical/ejecucion/visitas`, { method: 'POST', headers, body: JSON.stringify({ participante_id: creado.id, matriz_version_id: versionId }) })
    if (!visitaRes.ok) { setAviso('No se pudo abrir la visita'); return }
    const data = await visitaRes.json()
    setVisita({ ...data, respuestas: data.respuestas || [], filas: data.filas || [], documentos: data.documentos || [], evoluciones: data.evoluciones || [] })
    setSucio(false)
    setFaltanCierre([])
  }

  async function recargar() {
    if (!visita) return
    const leida = await fetch(`${API}/api/clinical/ejecucion/visitas/${visita.id}`, { headers })
    if (leida.ok) setVisita(await leida.json())
  }

  async function guardar() {
    if (!visita) return
    const respuestas = visita.respuestas.map(item => ({ clave: item.clave, fila: item.fila, valor: item.valor }))
    const filas = visita.filas
    const response = await fetch(`${API}/api/clinical/ejecucion/visitas/${visita.id}/respuestas`, { method: 'PUT', headers, body: JSON.stringify({ respuestas, filas }) })
    if (!response.ok) {
      setAviso('Error de guardado. La visita no se grabó.')
      return
    }
    const leida = await fetch(`${API}/api/clinical/ejecucion/visitas/${visita.id}`, { headers })
    const data = await leida.json()
    setVisita(data)
    setSucio(false)
    const pendientes = data.definicion.formularios.reduce((total: number, formulario: Formulario) => total + obligatoriosPendientes(formulario, data.respuestas || [], data.filas || []).length, 0)
    setAviso(pendientes ? `Guardado. Quedan ${pendientes} campos obligatorios.` : 'Guardado.')
  }

  async function cerrar() {
    if (!visita) return
    if (sucio) {
      setAviso('Hay cambios sin guardar. Guardá antes de cerrar.')
      return
    }
    const response = await fetch(`${API}/api/clinical/ejecucion/visitas/${visita.id}/cerrar`, { method: 'POST', headers })
    if (response.status === 422) {
      const cuerpo = await response.json()
      const claves = cuerpo.detail?.obligatorios || []
      setFaltanCierre(claves)
      setAviso(`No se cerró. Faltan ${claves.length} obligatorios. Seguí editando el borrador.`)
      return
    }
    if (!response.ok) {
      setAviso('Error de cierre. La visita sigue en borrador.')
      return
    }
    const leida = await fetch(`${API}/api/clinical/ejecucion/visitas/${visita.id}`, { headers })
    setVisita(await leida.json())
    setFaltanCierre([])
    setAviso('Visita cerrada. Ya no admite cambios.')
  }

  function valor(clave: string) {
    return visita?.respuestas.find(item => item.clave === clave && item.fila === 0)?.valor
  }

  function cambiar(clave: string, valorNuevo: unknown) {
    if (!visita) return
    let respuestas = visita.respuestas.filter(item => !(item.clave === clave && item.fila === 0))
    respuestas = [...respuestas, { clave, fila: 0, valor: valorNuevo }]
    const mapa: Record<string, unknown> = {}
    for (const item of respuestas) if (item.fila === 0) mapa[item.clave] = item.valor
    for (const formulario of visita.definicion.formularios) {
      const peso = formulario.campos.find(campo => campo.sync_to === 'Weight')
      const altura = formulario.campos.find(campo => campo.sync_to === 'Height')
      const imc = formulario.campos.find(campo => campo.tipo === 'BMIField')
      if (!peso || !altura || !imc || (clave !== peso.clave && clave !== altura.clave)) continue
      const kg = Number(mapa[peso.clave])
      const cm = Number(mapa[altura.clave])
      const calculado = kg > 0 && cm > 0 ? Math.round((kg / (cm / 100) ** 2) * 10) / 10 : ''
      respuestas = respuestas.filter(item => item.clave !== imc.clave)
      respuestas.push({ clave: imc.clave, fila: 0, valor: calculado })
    }
    setVisita({ ...visita, respuestas })
    setSucio(true)
  }

  return <section className="clinical">
    <p className="eyebrow">EJECUCIÓN CLÍNICA</p>
    <h1>Visitas del protocolo</h1>
    <label>Usuario de desarrollo<input value={usuario} onChange={event => { setUsuario(event.target.value); localStorage.setItem('studyflow-usuario', event.target.value) }} /></label>
    {aviso && <p className="sync-notice">{aviso}</p>}
    <section className="historico">
      <h2>Histórico</h2>
      <label>Protocolo<input list="historico-protocolos" value={protocoloCodigo} onChange={event => setProtocoloCodigo(event.target.value)} /></label>
      <datalist id="historico-protocolos">{opcionesHistorico.protocolos.map(codigo => <option key={codigo} value={codigo} />)}</datalist>
      <label>Participante<input list="historico-participantes" value={participanteCodigo} onChange={event => {
        const valor = event.target.value
        const marca = ' · '
        if (!opcionesHistorico.protocolos.includes(protocoloCodigo) && valor.includes(marca)) {
          const [codigo, protocolo] = valor.split(marca)
          setParticipanteCodigo(codigo)
          setProtocoloCodigo(protocolo)
          return
        }
        setParticipanteCodigo(valor)
      }} /></label>
      <datalist id="historico-participantes">{opcionesHistorico.participantes.filter(item => !opcionesHistorico.protocolos.includes(protocoloCodigo) || item.protocolo === protocoloCodigo).map(item => {
        const conProtocolo = !opcionesHistorico.protocolos.includes(protocoloCodigo)
        const valor = conProtocolo ? `${item.participante} · ${item.protocolo}` : item.participante
        return <option key={`${item.protocolo}-${item.participante}`} value={valor} />
      })}</datalist>
      <button type="button" onClick={verHistorico}>Ver histórico</button>
      {historico && <TablaHistorico historico={historico} />}
    </section>
    <div className="clinical-layout">
      <aside>
        {protocolos.map(protocolo => <button key={protocolo.id} onClick={() => elegir(protocolo.id)}>{protocolo.codigo}</button>)}
        {matrices.map(hoja => hoja.versiones.map(version => <button key={version.id} onClick={() => abrir(version.id)}>{version.titulo} v{version.numero} ({version.estado})</button>))}
      </aside>
      {visita && <div className="clinical-form">
        <p>Visita {visita.id} · {visita.estado}</p>
        {sucio && <p className="field-note">Hay cambios sin guardar.</p>}
        <nav className="form-index">
          {visita.definicion.formularios.map(formulario => {
            const pendientes = obligatoriosPendientes(formulario, visita.respuestas, visita.filas)
            return <a key={formulario.orden} href={`#form-${formulario.orden}`}>{formulario.titulo} · {pendientes.length ? `${pendientes.length} pendientes` : 'completo'}</a>
          })}
        </nav>
        {visita.definicion.formularios.map(formulario => {
          const mapa = Object.fromEntries(visita.respuestas.map(item => [item.clave, item.valor]))
          const escondidos = ocultos(formulario, mapa)
          const pendientes = obligatoriosPendientes(formulario, visita.respuestas, visita.filas)
          return <article key={formulario.orden} id={`form-${formulario.orden}`}>
            <h2>{formulario.titulo}</h2>
            {formulario.pendientes.length > 0 && <p className="field-note">Condiciones sin campo de destino: {formulario.pendientes.length}. No se inventaron.</p>}
            {pendientes.length > 0 && <p className="field-note">Obligatorios de este formulario: {pendientes.join(', ')}</p>}
            {formulario.campos.filter(campo => !escondidos.has(campo.clave)).map(campo => campo.tipo === 'ArrayField'
              ? <ListaRepetible key={campo.clave} campo={campo} editable={visita.estado === 'borrador'} visitaId={visita.id} headers={headers} documentos={visita.documentos || []} catalogos={catalogos} filas={visita.filas.filter(fila => fila.clave === campo.clave).map(fila => fila.orden)} respuestas={visita.respuestas} onChange={(ordenes, respuestas) => {
                const otras = visita.filas.filter(fila => fila.clave !== campo.clave)
                setVisita({ ...visita, respuestas, filas: [...otras, ...ordenes.map(orden => ({ clave: campo.clave, orden }))] })
                setSucio(true)
              }} />
              : <CampoControl key={campo.clave} campo={campo} visitaId={visita.id} headers={headers} documentos={visita.documentos || []} catalogos={catalogos} disabled={visita.estado !== 'borrador'} valor={valor(campo.clave)} onChange={nuevo => cambiar(campo.clave, nuevo)} />)}
          </article>
        })}
        <button type="button" onClick={guardar}>Guardar</button>
        {visita.estado === 'borrador' && <button type="button" onClick={cerrar}>Cerrar visita</button>}
        {faltanCierre.length > 0 && <p className="field-note">El cierre rechazó {faltanCierre.length} obligatorios. Corregilos y volvé a intentar.</p>}
        <h2>Evolución</h2>
        {visita.evoluciones.map(item => <p key={item.id}>{item.texto}</p>)}
      </div>}
    </div>
  </section>
}
