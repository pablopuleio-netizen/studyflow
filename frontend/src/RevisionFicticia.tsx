import { useEffect, useState } from 'react'
import { analizar } from './auditor/coherencia.js'
import { casos } from './auditor/eval-casos.js'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function RevisionFicticia() {
  const [indice, setIndice] = useState(0)
  const [usuario, setUsuario] = useState('1')
  const [juicios, setJuicios] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState('')
  const caso = casos[indice]
  const resultado = analizar({ ...caso, evolucion: caso.texto }).find(item => item.regla === caso.regla)
  const estructurado = {
    procedimientos: caso.procedimientos,
    ecg: caso.ecg,
    eventos: caso.eventos,
    laboratorio: caso.laboratorio,
  }

  useEffect(() => {
    fetch(`${API}/api/clinical/auditoria/evaluaciones-ficticias`, { headers: { 'X-Usuario-Id': usuario } })
      .then(respuesta => respuesta.json())
      .then(filas => setJuicios(Object.fromEntries((filas || []).map((fila: { caso_id: string; juicio: string }) => [fila.caso_id, fila.juicio]))))
      .catch(() => setAviso('No se pudieron leer las evaluaciones guardadas.'))
  }, [usuario])

  async function juzgar(juicio: string) {
    const respuesta = await fetch(`${API}/api/clinical/auditoria/evaluaciones-ficticias`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Usuario-Id': usuario },
      body: JSON.stringify({ caso_id: caso.id, juicio }),
    })
    if (!respuesta.ok) {
      setAviso('No se guardó la evaluación.')
      return
    }
    setJuicios(actual => ({ ...actual, [caso.id]: juicio }))
    setAviso('Evaluación guardada. El texto no se almacenó.')
  }

  return <section className="clinical">
    <p className="eyebrow">CASOS FICTICIOS</p>
    <h1>Revisión del auditor</h1>
    <p>Ejemplo {indice + 1} de {casos.length}. No son visitas reales.</p>
    <label>Usuario StudyFlow<input value={usuario} onChange={evento => setUsuario(evento.target.value)} /></label>
    <h2>{caso.regla}</h2>
    <p>{caso.texto}</p>
    <pre>{JSON.stringify(estructurado, null, 2)}</pre>
    <p>Auditor: {resultado?.clasificacion}. {resultado?.motivo}</p>
    <p>Evaluación guardada: {juicios[caso.id] || 'sin evaluar'}</p>
    <button type="button" onClick={() => juzgar('correcto')}>Correcto</button>
    <button type="button" onClick={() => juzgar('incorrecto')}>Incorrecto</button>
    <button type="button" onClick={() => juzgar('requiere_interpretacion')}>Requiere interpretación clínica</button>
    <button type="button" onClick={() => setIndice(actual => Math.max(0, actual - 1))}>Anterior</button>
    <button type="button" onClick={() => setIndice(actual => Math.min(casos.length - 1, actual + 1))}>Siguiente</button>
    {aviso && <p>{aviso}</p>}
  </section>
}
