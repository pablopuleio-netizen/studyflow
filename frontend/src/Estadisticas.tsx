import { useEffect, useMemo, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type PacienteRow = {
  protocolo: string
  participante: string
  nombre: string | null
  ultima_visita: string
  ultima_fecha: string | null
  ultimo_peso: string | null
  delta_peso_basal: number | null
  ultima_pa: string | null
  cobertura: { visitas_total: number; completas: number; parciales: number; sin_mediciones: number }
  hallazgos: number
}

type Tarjeta = {
  id: string
  etiqueta: string
  variable: string
  unidad: string | null
  ultimo: { valor: string; fecha: string | null; visita: string | null; toma: number | null; posicion: string | null; hora: string | null }
  referencia: { origen: string; valor: string; fecha: string | null; visita: string | null }
  delta: number | null
  delta_abs: number | null
  delta_pct: number | null
  derivado?: boolean
  serie: { fecha: string | null; visita: string | null; valor: string; toma: number | null; posicion: string | null }[]
}

type PuntoSerie = {
  visita: string
  visita_id: string
  fecha: string | null
  valor: string
  unidad?: string | null
  hora?: string | null
  toma?: number | null
  posicion?: string | null
  referencia_alpha?: string | null
  medicion_id?: number | null
  disponibilidad?: string
  derivado?: boolean
}

type Ficha360 = {
  protocolo: string
  participante: string
  nombre: string | null
  encabezado: {
    ultima_visita: string | null
    ultima_fecha: string | null
    ultima_medicion: string | null
    ultima_sincronizacion: string | null
    cobertura: { visitas_total: number; completas: number; parciales: number; sin_mediciones: number }
  }
  tarjetas: Tarjeta[]
  series: Record<string, PuntoSerie[]>
  timeline: { visita: string; visita_id: string; fecha: string | null; basal: boolean; rol_visita: string; captura: string }[]
  eventos_adversos: { visitas: { visita: string; visita_id: string; fecha: string | null; valor: string; disponibilidad: string }[]; nota: string }
  hallazgos: { regla: string; tipo?: string; visita?: string; certeza?: string; evidencia?: Record<string, unknown> }[]
  historico: {
    visitas: {
      visita: string
      visita_id: string
      fecha: string | null
      basal: boolean
      captura: string
      mediciones: {
        variable: string
        toma: number | null
        valor: string
        unidad: string | null
        hora: string | null
        posicion: string | null
        referencia_alpha: string
        medicion_id?: number | null
        disponibilidad?: string
      }[]
    }[]
  }
}

function fmtDelta(n: number | null | undefined) {
  if (n == null || Number.isNaN(n)) return '—'
  return n > 0 ? `+${n}` : `${n}`
}

function MiniSpark({ serie }: { serie: { valor: string }[] }) {
  const nums = serie.map(p => Number(String(p.valor).replace(',', '.'))).filter(n => !Number.isNaN(n))
  if (nums.length < 2) {
    return <svg className="p360-spark" viewBox="0 0 64 24" aria-hidden><path d="M4 12 H60" stroke="currentColor" strokeWidth="1.5" fill="none" opacity="0.35" /></svg>
  }
  const min = Math.min(...nums)
  const max = Math.max(...nums)
  const span = max - min || 1
  const pts = nums.map((n, i) => {
    const x = 4 + (i * 56) / (nums.length - 1)
    const y = 20 - ((n - min) / span) * 16
    return `${x},${y}`
  }).join(' ')
  return (
    <svg className="p360-spark" viewBox="0 0 64 24" aria-hidden>
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

function VariableCard({
  tarjeta,
  activa,
  onSelect,
}: {
  tarjeta: Tarjeta
  activa: boolean
  onSelect: () => void
}) {
  const refLabel = tarjeta.referencia.origen === 'basal' ? 'Basal' : '1.er registro'
  return (
    <button type="button" className={`p360-card${activa ? ' is-active' : ''}`} onClick={onSelect}>
      <div className="p360-card-top">
        <span className="p360-card-label">{tarjeta.etiqueta}{tarjeta.derivado ? ' · derivado' : ''}</span>
        <MiniSpark serie={tarjeta.serie} />
      </div>
      <div className="p360-card-valor">
        {tarjeta.ultimo.valor}
        <small>{tarjeta.unidad || ''}</small>
      </div>
      <div className="p360-card-meta">
        <span>{refLabel} {tarjeta.referencia.valor}</span>
        <span>Δ {fmtDelta(tarjeta.delta)}{tarjeta.delta_pct != null ? ` (${fmtDelta(tarjeta.delta_pct)}%)` : ''}</span>
      </div>
      <div className="p360-card-fecha">{tarjeta.ultimo.fecha || '—'}</div>
    </button>
  )
}

function ChartPrincipal({ puntos, etiqueta }: { puntos: PuntoSerie[]; etiqueta: string }) {
  const nums = puntos
    .map(p => ({ ...p, n: Number(String(p.valor).replace(',', '.')) }))
    .filter(p => !Number.isNaN(p.n))
  if (!nums.length) return <p className="p360-muted">Sin serie numérica para {etiqueta}.</p>
  const min = Math.min(...nums.map(p => p.n))
  const max = Math.max(...nums.map(p => p.n))
  const span = max - min || 1
  const w = 560
  const h = 160
  const pad = 20
  const coords = nums.map((p, i) => {
    const x = pad + (i * (w - pad * 2)) / Math.max(nums.length - 1, 1)
    const y = h - pad - ((p.n - min) / span) * (h - pad * 2)
    return { x, y, p }
  })
  const line = coords.map(c => `${c.x},${c.y}`).join(' ')
  return (
    <div className="p360-chart">
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Evolución ${etiqueta}`}>
        <polyline points={line} fill="none" stroke="#3d4f66" strokeWidth="2" />
        {coords.map((c, i) => (
          <circle key={i} cx={c.x} cy={c.y} r="3.5" fill="#1680e9" />
        ))}
      </svg>
      <ul className="p360-chart-legend">
        {nums.map((p, i) => (
          <li key={`${p.visita_id}-${p.toma}-${i}`}>
            <strong>{p.visita}</strong> · {p.fecha || '—'} · {p.valor}{p.unidad ? ` ${p.unidad}` : ''}
            {p.hora ? ` · ${p.hora}` : ''}
            {p.toma != null ? ` · toma ${p.toma}` : ''}
            {p.posicion ? ` · ${p.posicion}` : ''}
            {p.derivado ? ' · derivado' : ''}
            {p.referencia_alpha ? ` · ref ${p.referencia_alpha}` : ''}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Paciente360View({
  ficha,
  onBack,
  headers,
}: {
  ficha: Ficha360
  onBack: () => void
  headers: Record<string, string>
}) {
  const [varId, setVarId] = useState(ficha.tarjetas[0]?.id || 'peso')
  const [tablaAbierta, setTablaAbierta] = useState(false)
  const [revisiones, setRevisiones] = useState<{ medicion_id: number; valor_vigente: string; revisiones: { valor: string; reemplazado_en: string }[] } | null>(null)

  const puntos = useMemo(() => ficha.series[varId] || [], [ficha, varId])
  const tarjetaActiva = ficha.tarjetas.find(t => t.id === varId)
  const cob = ficha.encabezado.cobertura

  async function verRevisiones(medicionId: number | null | undefined) {
    if (!medicionId) return
    const r = await fetch(`${API}/api/clinical/historico/mediciones/${medicionId}/revisiones`, { headers })
    if (!r.ok) return
    setRevisiones(await r.json())
  }

  return (
    <div className="p360">
      <div className="p360-head">
        <button type="button" className="p360-back" onClick={onBack}>← Pacientes</button>
        <div>
          <p className="eyebrow">PACIENTE 360°</p>
          <h2>{ficha.participante}{ficha.nombre ? ` · ${ficha.nombre}` : ''}</h2>
          <p className="p360-sub">{ficha.protocolo}</p>
        </div>
        <ul className="p360-kpis">
          <li><span>Última visita</span><strong>{ficha.encabezado.ultima_visita || '—'}</strong></li>
          <li><span>Última medición</span><strong>{ficha.encabezado.ultima_medicion || '—'}</strong></li>
          <li><span>Sincronización</span><strong>{ficha.encabezado.ultima_sincronizacion?.slice(0, 16) || '—'}</strong></li>
          <li><span>Cobertura</span><strong>{cob.completas}/{cob.visitas_total} completa · {cob.parciales} parcial</strong></li>
        </ul>
      </div>

      <div className="p360-cards">
        {ficha.tarjetas.map(t => (
          <VariableCard key={t.id} tarjeta={t} activa={t.id === varId} onSelect={() => setVarId(t.id)} />
        ))}
      </div>

      <section className="p360-panel">
        <h3>{tarjetaActiva?.etiqueta || varId}</h3>
        <ChartPrincipal puntos={puntos} etiqueta={tarjetaActiva?.etiqueta || varId} />
      </section>

      <div className="p360-grid">
        <section className="p360-panel">
          <h3>Línea temporal</h3>
          <ol className="p360-timeline">
            {ficha.timeline.map(v => (
              <li key={v.visita_id} data-captura={v.captura}>
                <strong>{v.visita}</strong>
                <span>{v.fecha || '—'}</span>
                <em>{v.captura}{v.basal ? ' · basal' : ''}{v.rol_visita === 'telefonica' ? ' · telefónica' : ''}</em>
              </li>
            ))}
          </ol>
        </section>
        <section className="p360-panel">
          <h3>Eventos adversos (flag por visita)</h3>
          <p className="p360-muted">{ficha.eventos_adversos.nota}</p>
          <ul className="p360-ea">
            {ficha.eventos_adversos.visitas.length === 0 && <li>Sin captura de EA</li>}
            {ficha.eventos_adversos.visitas.map(e => (
              <li key={e.visita_id} data-ea={e.disponibilidad}>
                {e.visita} · {e.fecha || '—'} · <strong>{e.valor}</strong>
              </li>
            ))}
          </ul>
        </section>
        <section className="p360-panel">
          <h3>Hallazgos</h3>
          <ul className="p360-hallazgos">
            {(ficha.hallazgos || []).length === 0 && <li className="p360-muted">Sin hallazgos sustentados</li>}
            {(ficha.hallazgos || []).map((h, i) => (
              <li key={`${h.regla || 'regla'}-${h.visita || i}-${i}`} data-tipo={h.tipo || ''}>
                <strong>{h.regla || '—'}</strong>
                {h.visita ? ` · ${h.visita}` : ''}
                {h.tipo ? ` · ${h.tipo}` : ''}
                {h.certeza ? ` · ${h.certeza}` : ''}
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="p360-panel">
        <button type="button" className="p360-toggle" onClick={() => setTablaAbierta(v => !v)}>
          {tablaAbierta ? 'Ocultar tabla histórica' : 'Mostrar tabla histórica'}
        </button>
        {tablaAbierta && (
          <table className="historico-tabla p360-tabla">
            <thead>
              <tr>
                <th>Visita</th>
                <th>Fecha</th>
                <th>Variable</th>
                <th>Valor</th>
                <th>Toma / pos.</th>
                <th>Origen</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {ficha.historico.visitas.flatMap(v =>
                (v.mediciones.length ? v.mediciones : [null]).map((m, i) => (
                  <tr key={`${v.visita_id}-${m?.variable || 'x'}-${i}`}>
                    <td>{v.visita}{v.basal ? ' · basal' : ''}</td>
                    <td>{v.fecha || '—'}</td>
                    <td>{m?.variable || '—'}</td>
                    <td>{m ? `${m.valor}${m.unidad ? ` ${m.unidad}` : ''}` : 'Sin mediciones'}</td>
                    <td>{m?.toma != null ? `toma ${m.toma}` : '—'}{m?.posicion ? ` · ${m.posicion}` : ''}{m?.hora ? ` · ${m.hora}` : ''}</td>
                    <td>{m?.referencia_alpha || '—'}</td>
                    <td>
                      {m?.medicion_id ? (
                        <button type="button" className="p360-link" onClick={() => void verRevisiones(m.medicion_id)}>Versiones</button>
                      ) : null}
                    </td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        )}
        {revisiones && (
          <div className="p360-revisiones">
            <p>Vigente: {revisiones.valor_vigente} · historial (solo lectura)</p>
            <ul>
              {revisiones.revisiones.length === 0 && <li>Sin revisiones previas</li>}
              {revisiones.revisiones.map((r, i) => (
                <li key={i}>{r.valor} · reemplazado {r.reemplazado_en?.slice(0, 19)}</li>
              ))}
            </ul>
            <button type="button" className="p360-link" onClick={() => setRevisiones(null)}>Cerrar</button>
          </div>
        )}
      </section>
    </div>
  )
}

type SyncEstado = {
  sincronizacion: {
    id: number
    alcance: string
    protocolo: string | null
    participante: string | null
    estado: string
    motivo_bloqueo: string | null
    extension: { conectada: boolean; heartbeat: string | null; heartbeat_stale?: boolean }
    progreso: {
      pct: number
      participantes_procesados: number
      visitas_procesadas: number
      capturas_nuevas: number
      capturas_actualizadas: number
      capturas_sin_cambio: number
      errores: number
      total_estimado: number | null
      protocolos_completados?: number
      protocolos_totales?: number | null
      protocolo_alpha_actual?: string | null
      protocolo_codigo_actual?: string | null
      protocolo_etiqueta_actual?: string | null
      visitas_procesadas_actual?: number | null
      visitas_inventariadas_actual?: number | null
      pct_protocolo_actual?: number | null
      participantes_unicos?: number
      visitas_unicas?: number
      protocolos_pendientes?: string[]
      tiempo_transcurrido_seg?: number | null
    }
    finalizado_en?: string | null
    ultima_exitosa_en: string | null
  } | null
  ultima_exitosa_en?: string | null
}

const SYNC_ACTIVOS = new Set(['pendiente', 'en_curso', 'pausada', 'esperando_sesion', 'esperando_extension'])
const SYNC_BLOQUEANTES = new Set([...SYNC_ACTIVOS, 'interrumpida', 'parcial'])
const SYNC_REANUDABLES = new Set(['pausada', 'cancelada', 'error', 'esperando_sesion', 'en_curso', 'interrumpida', 'parcial'])

function fmtDuracion(seg: number | null | undefined): string {
  if (seg == null || seg < 0) return '—'
  const h = Math.floor(seg / 3600)
  const m = Math.floor((seg % 3600) / 60)
  const s = seg % 60
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

export function Estadisticas() {
  const [usuario] = useState(() => localStorage.getItem('studyflow-usuario') || '1')
  const [protocolo, setProtocolo] = useState('')
  const [q, setQ] = useState('')
  const [opciones, setOpciones] = useState<{ protocolos: string[] }>({ protocolos: [] })
  const [pacientes, setPacientes] = useState<PacienteRow[]>([])
  const [ficha, setFicha] = useState<Ficha360 | null>(null)
  const [aviso, setAviso] = useState('')
  const [cargando, setCargando] = useState(false)
  const [sync, setSync] = useState<SyncEstado | null>(null)
  const [syncMsg, setSyncMsg] = useState('')

  const headers = { 'X-Usuario-Id': usuario }

  useEffect(() => {
    fetch(`${API}/api/clinical/estadisticas/opciones`, { headers })
      .then(r => r.ok ? r.json() : null)
      .then(data => data && setOpciones({ protocolos: data.protocolos || [] }))
      .catch(() => setOpciones({ protocolos: [] }))
  }, [usuario])

  async function cargarListado(proto = protocolo, busqueda = q) {
    setCargando(true)
    setAviso('')
    const params = new URLSearchParams()
    if (proto.trim()) params.set('protocolo', proto.trim())
    if (busqueda.trim()) params.set('q', busqueda.trim())
    const r = await fetch(`${API}/api/clinical/estadisticas/pacientes?${params}`, { headers })
    setCargando(false)
    if (!r.ok) {
      setAviso('No se pudo cargar el listado.')
      setPacientes([])
      return
    }
    const data = await r.json()
    setPacientes(data.pacientes || [])
  }

  useEffect(() => {
    const proto = localStorage.getItem('studyflow-360-protocolo') || ''
    const part = localStorage.getItem('studyflow-360-participante') || ''
    if (proto || part) {
      setProtocolo(proto)
      setQ(part)
      localStorage.removeItem('studyflow-360-protocolo')
      localStorage.removeItem('studyflow-360-participante')
      void cargarListado(proto, part)
      if (proto && part) {
        void abrirPaciente({ protocolo: proto, participante: part } as PacienteRow)
      }
      return
    }
    void cargarListado()
  }, [usuario])

  async function refrescarSync() {
    // Sin filtros de alcance: el backend prioriza la sync activa del centro (heartbeat real).
    const r = await fetch(`${API}/api/clinical/sincronizacion`, { headers })
    if (r.ok) setSync(await r.json())
  }

  useEffect(() => {
    void refrescarSync()
    const t = window.setInterval(() => { void refrescarSync() }, 5000)
    return () => window.clearInterval(t)
  }, [usuario, protocolo, q])

  async function iniciarSync(alcance: 'paciente' | 'protocolo' | 'centro') {
    setSyncMsg('')
    const body: Record<string, string> = { alcance }
    if (alcance !== 'centro') body.protocolo = protocolo.trim()
    if (alcance === 'paciente') body.participante = q.trim()
    const r = await fetch(`${API}/api/clinical/sincronizacion`, {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    const data = await r.json().catch(() => ({}))
    if (!r.ok) {
      setSyncMsg(typeof data.detail === 'string' ? data.detail : 'No se pudo iniciar la sincronización.')
      return
    }
    if (data.ok === false) {
      setSyncMsg(data.mensaje || 'Sincronización activa para este alcance.')
      setSync({ sincronizacion: data.sincronizacion })
      return
    }
    setSync({ sincronizacion: data.sincronizacion })
    setSyncMsg('Trabajo creado. Abrí la extensión Alpha → «Procesar sincronizaciones pendientes».')
  }

  async function cancelarSync() {
    const id = sync?.sincronizacion?.id
    if (!id) return
    const r = await fetch(`${API}/api/clinical/sincronizacion/${id}/cancelar`, { method: 'POST', headers })
    if (r.ok) setSync({ sincronizacion: await r.json() })
  }

  async function reanudarSync() {
    const id = sync?.sincronizacion?.id
    if (!id) return
    const r = await fetch(`${API}/api/clinical/sincronizacion/${id}/reanudar`, { method: 'POST', headers })
    if (r.ok) {
      setSync({ sincronizacion: await r.json() })
      setSyncMsg('Reanudado. Procesá desde la extensión con sesión Alpha.')
    }
  }

  async function abrirPaciente(row: PacienteRow) {    setCargando(true)
    setAviso('')
    const r = await fetch(
      `${API}/api/clinical/estadisticas/paciente?participante=${encodeURIComponent(row.participante)}&protocolo=${encodeURIComponent(row.protocolo)}`,
      { headers },
    )
    setCargando(false)
    if (!r.ok) {
      setAviso('No se pudo abrir el paciente.')
      return
    }
    setFicha(await r.json())
  }

  if (ficha) {
    return (
      <section className="estadisticas">
        <Paciente360View ficha={ficha} onBack={() => setFicha(null)} headers={headers} />
      </section>
    )
  }

  const s = sync?.sincronizacion
  const prog = s?.progreso
  const syncActiva = !!(s && SYNC_BLOQUEANTES.has(s.estado))
  const protoLabel = prog?.protocolo_codigo_actual
    || (prog?.protocolo_alpha_actual ? `Alpha ${prog.protocolo_alpha_actual}` : null)
  const protoMeta = prog?.protocolo_etiqueta_actual && prog.protocolo_etiqueta_actual !== protoLabel
    ? prog.protocolo_etiqueta_actual
    : null

  return (
    <section className="estadisticas">
      <p className="eyebrow">ESTADÍSTICAS</p>
      <h1>Pacientes</h1>
      <p className="p360-muted">Seleccioná un participante para ver la ficha 360°. Solo fuente Alpha por defecto.</p>

      <div className="sync-panel">
        <div className="sync-panel-head">
          <strong>Sincronización histórica</strong>
          <span className={`sync-ext ${s?.extension?.conectada ? 'is-on' : 'is-off'}`}>
            Extensión: {s?.extension?.conectada ? 'conectada' : 'sin heartbeat'}
          </span>
        </div>
        <p className="p360-muted">
          Alpha solo lectura vía extensión. Sin sesión autorizada no se simula éxito.
          Última exitosa: {s?.ultima_exitosa_en?.slice(0, 19) || sync?.ultima_exitosa_en?.slice(0, 19) || '—'}.
        </p>
        <div className="estadisticas-filtros sync-actions">
          <button type="button" onClick={() => void iniciarSync('paciente')} disabled={syncActiva || !protocolo.trim() || !q.trim()}>
            Actualizar paciente
          </button>
          <button type="button" onClick={() => void iniciarSync('protocolo')} disabled={syncActiva || !protocolo.trim()}>
            Actualizar protocolo
          </button>
          <button type="button" onClick={() => void iniciarSync('centro')} disabled={syncActiva}>
            Actualizar centro
          </button>
          <button type="button" onClick={() => void cancelarSync()} disabled={!s || ['completada', 'cancelada', 'parcial', 'interrumpida'].includes(s.estado)}>
            Cancelar
          </button>
          <button type="button" onClick={() => void reanudarSync()} disabled={!s || !SYNC_REANUDABLES.has(s.estado)}>
            Reanudar
          </button>
          <button type="button" onClick={() => void refrescarSync()}>Estado</button>
        </div>
        {s && (
          <div className="sync-status">
            <div>
              Sync #{s.id} · Estado: <strong>{s.estado}</strong>
              {s.motivo_bloqueo ? ` — ${s.motivo_bloqueo}` : ''}
            </div>
            {protoLabel && (
              <div className="p360-muted">
                Protocolo actual: <strong>{protoLabel}</strong>
                {protoMeta ? ` (${protoMeta})` : ''}
                {prog?.visitas_inventariadas_actual != null
                  ? ` · visitas ${prog.visitas_procesadas_actual ?? 0}/${prog.visitas_inventariadas_actual}`
                  : ''}
                {prog?.pct_protocolo_actual != null ? ` · ${prog.pct_protocolo_actual}% del protocolo` : ''}
              </div>
            )}
            <div className="sync-bar" aria-label="Progreso">
              <div className="sync-bar-fill" style={{ width: `${prog?.pct ?? 0}%` }} />
            </div>
            <div className="p360-muted">
              General: {prog?.protocolos_completados ?? 0}/{prog?.protocolos_totales ?? '—'} protocolos
              {' '}· {prog?.pct ?? 0}%
              {' '}· part. únicos {prog?.participantes_unicos ?? prog?.participantes_procesados ?? 0}
              {' '}· visitas únicas {prog?.visitas_unicas ?? prog?.visitas_procesadas ?? 0}
              {' '}· nuevas {prog?.capturas_nuevas ?? 0} · act. {prog?.capturas_actualizadas ?? 0}
              {' '}· sin cambio {prog?.capturas_sin_cambio ?? 0} · errores {prog?.errores ?? 0}
              {' '}· tiempo {fmtDuracion(prog?.tiempo_transcurrido_seg)}
            </div>
            {(prog?.protocolos_pendientes?.length ?? 0) > 0 && (
              <div className="p360-muted">
                Pendientes: Alpha {(prog?.protocolos_pendientes || []).join(', ')}
              </div>
            )}
          </div>
        )}
        {syncMsg && <p className="sync-notice">{syncMsg}</p>}
      </div>

      <div className="estadisticas-filtros">
        <label>Protocolo
          <input
            list="stats-protocolos"
            value={protocolo}
            onChange={e => setProtocolo(e.target.value)}
            onBlur={() => void cargarListado(protocolo, q)}
          />
        </label>
        <datalist id="stats-protocolos">{opciones.protocolos.map(c => <option key={c} value={c} />)}</datalist>
        <label>Buscar
          <input
            value={q}
            placeholder="Nº participante"
            onChange={e => setQ(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') void cargarListado(protocolo, q) }}
          />
        </label>
        <button type="button" onClick={() => void cargarListado(protocolo, q)} disabled={cargando}>
          {cargando ? 'Cargando…' : 'Actualizar'}
        </button>
      </div>
      {aviso && <p className="sync-notice">{aviso}</p>}
      <table className="historico-tabla p360-listado">
        <thead>
          <tr>
            <th>Participante</th>
            <th>Protocolo</th>
            <th>Última visita</th>
            <th>Peso</th>
            <th>Δ basal</th>
            <th>PA</th>
            <th>Cobertura</th>
            <th>Hallazgos</th>
          </tr>
        </thead>
        <tbody>
          {pacientes.length === 0 && (
            <tr><td colSpan={8}>{cargando ? 'Cargando…' : 'Sin pacientes en el alcance'}</td></tr>
          )}
          {pacientes.map(p => (
            <tr key={`${p.protocolo}-${p.participante}`} className="p360-row" onClick={() => void abrirPaciente(p)}>
              <td>
                <strong>{p.participante}</strong>
                {p.nombre ? <div className="p360-muted">{p.nombre}</div> : null}
              </td>
              <td>{p.protocolo}</td>
              <td>{p.ultima_visita}{p.ultima_fecha ? ` · ${p.ultima_fecha}` : ''}</td>
              <td>{p.ultimo_peso ?? '—'}</td>
              <td>{fmtDelta(p.delta_peso_basal)}</td>
              <td>{p.ultima_pa ?? '—'}</td>
              <td>{p.cobertura.completas}/{p.cobertura.visitas_total}</td>
              <td>{p.hallazgos}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
