import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type Autor = { id_externo: string; evoluciones: number; usuario_id: number | null; actualizado_en: string | null }
type Medico = { id: number; nombre: string; rol: string }
type Fila = { evolucion_id: string; visita_id: string; participante: string; creado: string; modificado: string | null; usuario_id: number | null }
type Tablero = { alcance: string; evoluciones: Fila[]; por_participante: { participante: string; evoluciones: number }[]; visitas_pendientes: string[]; controles: Record<string, { disponible: boolean; motivo: string }> }
type Cambio = { cuando: string; actor_id: number | null; antes: number | null; despues: number | null }

type AvisoIntervalo = { aviso: string; visita: string; pasos: string[]; instruccion: string; registrado?: string; requerido?: string }

function Secuencia() {
  const [datos, setDatos] = useState<{ avisos: { aviso: string; visita: string; pasos: string[]; fuente: string; paso?: string; falta?: string[] }[]; sin_evaluar: { protocolo: string; visita: string }[]; intervalos?: AvisoIntervalo[] } | null>(null)
  useEffect(() => {
    fetch(`${API}/api/clinical/auditoria/secuencia`, { headers: { 'X-Usuario-Id': '1' } }).then(respuesta => respuesta.json()).then(setDatos).catch(() => setDatos(null))
  }, [])
  return <section className="secuencia">
    <p className="eyebrow">AUDITORÍA</p>
    <h1>Secuencia de horas</h1>
    <p>Se evalúa solo cuando hay una regla explícita para ese protocolo y esa visita.</p>
    <ul>{(datos?.avisos || []).map((aviso, indice) => <li key={indice}>{aviso.aviso}. Visita {aviso.visita}. Pasos comparados: {aviso.pasos.join(' y ')}.{aviso.paso ? ` Paso sin hora: ${aviso.paso}.` : ''}{aviso.falta?.length ? ` Falta: ${aviso.falta.join(' y ')}.` : ''} Fuente: {aviso.fuente}</li>)}</ul>
    <p>Sin evaluar, porque no hay regla definida: {(datos?.sin_evaluar || []).map(item => `${item.protocolo} · ${item.visita}`).join(', ') || 'ninguno'}.</p>
    <h2>Intervalo entre procedimientos</h2>
    <ul>{(datos?.intervalos || []).map((aviso, indice) => <li key={indice}>{aviso.aviso}. Visita {aviso.visita}. Pasos: {aviso.pasos.join(' y ')}.{aviso.registrado ? ` Intervalo registrado: ${aviso.registrado}.` : ''}{aviso.requerido ? ` Requerido: ${aviso.requerido}.` : ''} Instrucción: {aviso.instruccion}</li>)}</ul>
  </section>
}

export function Auditoria() {
  const [usuario, setUsuario] = useState('1')
  const [autores, setAutores] = useState<Autor[]>([])
  const [medicos, setMedicos] = useState<Medico[]>([])
  const [elegido, setElegido] = useState<Record<string, string>>({})
  const [historial, setHistorial] = useState<Record<string, Cambio[]>>({})
    const [tablero, setTablero] = useState<Tablero | null>(null)
  const [deteccion, setDeteccion] = useState<{ visitas: number; con_datos: { evoluciones: number }; confirmados: { control: string; visitas?: string[] }[]; advertencias: { control: string; cantidad: number }[]; revision?: { control: string; cantidad: number; motivo: string }[]; no_disponibles: { control: string; motivo: string }[]; hallazgos?: { id: number; certeza: string; estado: string; control: string; visita: string; evidencia: { motivo: string; campos: { clave: string; hora: string | null }[] } }[] } | null>(null)
  const [aviso, setAviso] = useState('')

  const cabeceras = { 'X-Usuario-Id': usuario }

  async function cargar() {
    const [correspondencia, panel, lectura] = await Promise.all([
      fetch(`${API}/api/clinical/auditoria/correspondencias`, { headers: cabeceras }),
      fetch(`${API}/api/clinical/auditoria/tablero`, { headers: cabeceras }),
      fetch(`${API}/api/clinical/auditoria/deteccion`, { headers: cabeceras }),
    ])
    if (!correspondencia.ok || !panel.ok || !lectura.ok) {
      setAviso('No se pudo leer la auditoría.')
      return
    }
    const datos = await correspondencia.json()
    setAutores(datos.autores)
    setMedicos(datos.medicos)
    setTablero(await panel.json())
    setDeteccion(await lectura.json())
    setAviso('')
  }

  useEffect(() => { void cargar() }, [usuario])

  async function confirmar(autor: Autor) {
    const medico = elegido[autor.id_externo]
    if (!medico) return
    if (!window.confirm('¿Confirmás esta correspondencia?')) return
    const respuesta = await fetch(`${API}/api/clinical/auditoria/correspondencias`, {
      method: 'POST',
      headers: { ...cabeceras, 'Content-Type': 'application/json' },
      body: JSON.stringify({ id_externo: autor.id_externo, usuario_id: Number(medico) }),
    })
    const cuerpo = await respuesta.json()
    if (!respuesta.ok) {
      setAviso(cuerpo.detail || 'No se guardó la correspondencia.')
      return
    }
    setAviso('Correspondencia guardada.')
    await cargar()
  }

  async function verHistorial(id: string) {
    const respuesta = await fetch(`${API}/api/clinical/auditoria/correspondencias/${id}/historial`, { headers: cabeceras })
    if (respuesta.ok) {
      const cambios = await respuesta.json()
      setHistorial(actual => ({ ...actual, [id]: cambios }))
    }
  }

  const propias = (tablero?.evoluciones || []).filter(fila => fila.usuario_id !== null)
  const pendientes = tablero?.visitas_pendientes || []

  return <section className="clinical audit">
    <Secuencia />
    <p className="eyebrow">MEDICAL AUDIT</p>
    <h1>Autoría de evoluciones</h1>
    <label>Usuario StudyFlow <input value={usuario} onChange={evento => setUsuario(evento.target.value)} /></label>
    {aviso && <p>{aviso}</p>}
    <h2>Correspondencias</h2>
    <table className="audit-table">
      <thead><tr><th>Autor Alpha</th><th>Evoluciones</th><th>Médico del centro</th><th></th></tr></thead>
      <tbody>
        {autores.map(autor => <tr key={autor.id_externo}>
          <td><code>{autor.id_externo}</code></td>
          <td>{autor.evoluciones}</td>
          <td>
            <select value={elegido[autor.id_externo] ?? (autor.usuario_id ? String(autor.usuario_id) : '')} onChange={evento => setElegido(actual => ({ ...actual, [autor.id_externo]: evento.target.value }))}>
              <option value="">Sin asignar</option>
              {medicos.map(medico => <option key={medico.id} value={medico.id}>{medico.nombre} · {medico.rol}</option>)}
            </select>
          </td>
          <td>
            <button type="button" onClick={() => confirmar(autor)}>Confirmar</button>
            <button type="button" className="secondary" onClick={() => verHistorial(autor.id_externo)}>Historial</button>
          </td>
        </tr>)}
      </tbody>
    </table>
    {Object.entries(historial).map(([id, cambios]) => <div key={id}><h3>Historial {id}</h3><ul>{cambios.map(cambio => <li key={cambio.cuando}>{cambio.cuando}: usuario {cambio.actor_id} cambió {cambio.antes ?? 'vacío'} por {cambio.despues}</li>)}</ul></div>)}
    <h2>Detección</h2>
    <p>{deteccion?.con_datos.evoluciones ?? 0} de {deteccion?.visitas ?? 0} visitas tienen evolución guardada.</p>
    <h3>Evoluciones</h3>
    <ul>{(deteccion?.confirmados || []).map(item => <li key={item.control}>{item.control}: {(item.visitas || []).length}</li>)}</ul>
    <h3>Pendiente de revisión</h3>
    <ul>{(deteccion?.revision || []).map(item => <li key={item.control}>{item.control}: {item.cantidad}. {item.motivo}</li>)}</ul>
    <h3>Hallazgos</h3>
    <p>{(deteccion?.hallazgos || []).filter(item => item.estado === 'descartado').length} descartados por condición válida o por fecha. No están pendientes de corrección.</p>
    {['error_confirmado', 'requiere_revision', 'sin_datos'].map(estado => <div key={estado}>
      <h3>{estado === 'error_confirmado' ? 'Error confirmado' : estado === 'requiere_revision' ? 'Requiere revisión' : 'Sin datos suficientes'}</h3>
      <ul>{(deteccion?.hallazgos || []).filter(item => item.certeza === estado).map(item => <li key={item.id}>{item.control} · visita {item.visita} · {item.estado}. {item.evidencia?.motivo} {(item.evidencia?.campos || []).map(campo => campo.hora ? `${campo.clave.slice(0, 8)} ${campo.hora}` : campo.clave.slice(0, 8)).join(', ')}</li>)}</ul>
    </div>)}
    <h3>Controles sin regla</h3>
    <ul>{(deteccion?.no_disponibles || []).map(item => <li key={item.control}>{item.control}: {item.motivo}</li>)}</ul>
    <h2>{tablero?.alcance === 'centro' ? 'Estado del centro' : 'Mis evoluciones'}</h2>
    <p>{propias.length} evoluciones vinculadas. {pendientes.length} visitas con autoría pendiente.</p>
    <ul>{(tablero?.por_participante || []).map(fila => <li key={fila.participante}>{fila.participante}: {fila.evoluciones}</li>)}</ul>
    {pendientes.length > 0 && <p>Visitas pendientes: {pendientes.join(', ')}</p>}
    <h2>Controles aún sin datos</h2>
    <ul>{Object.entries(tablero?.controles || {}).map(([nombre, estado]) => <li key={nombre}>{nombre}: {estado.motivo}</li>)}</ul>
  </section>
}
