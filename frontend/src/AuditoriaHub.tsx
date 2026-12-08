/**
 * Etapa 3 — shell unificado de Auditoría (Clínica + Operativa).
 * Marcador de build: auditoria-hub-etapa3-v3d
 */
import { useEffect, useMemo, useState } from 'react'
import { Auditoria } from './Auditoria'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const PAGE_SIZE = 25

type Tab = 'clinica' | 'operativa'

type Hallazgo = {
  id: number
  identidad: string
  regla_codigo: string
  regla_version: number
  categoria: string
  protocolo: string
  participante: string
  visita: string
  visita_origen: string
  fecha_clinica: string | null
  motivo: string
  valores: Record<string, unknown>
  evidencia: Record<string, unknown>
  vigencia: string
  estado_revision: string
  responsable_id: number | null
  observaciones: string
  detectado_en: string | null
  evaluado_en: string | null
  historial?: { accion: string; ocurrido_en: string | null; actor_id: number | null }[]
}

type Lista = {
  indicadores?: Record<string, number | Record<string, number>> | null
  hallazgos?: Hallazgo[] | null
  total?: number | null
  facetas?: {
    protocolos?: string[]
    categorias?: string[]
    por_regla?: Record<string, number>
    total_vigentes?: number
  } | null
  umbrales?: { peso_delta_kg?: number | null; peso_delta_pct?: number | null; nota?: string | null } | null
  nota_umbrales?: string | null
}

const ESTADOS: { value: string; label: string }[] = [
  { value: 'pendiente', label: 'Pendiente' },
  { value: 'en_revision', label: 'En revisión' },
  { value: 'justificado', label: 'Justificado' },
  { value: 'corregido_en_origen', label: 'Corregido en origen' },
  { value: 'falso_positivo', label: 'Falso positivo' },
]

const TITULOS: Record<string, string> = {
  'clin.peso_delta': 'Variación de peso',
  'clin.talla_delta': 'Variación de talla',
  'clin.cintura_delta': 'Variación de cintura',
  'clin.pa_variacion': 'Variación de presión arterial',
  'clin.pa_incompatible': 'PA incompatible (PAS ≤ PAD)',
  'clin.fc_inusual': 'Frecuencia cardíaca fuera de rango',
  'clin.unidad_inconsistente': 'Inconsistencia de unidades',
  'clin.medicion_duplicada': 'Posible medición duplicada',
  'clin.repeticion_multiparametro': 'Repetición de varios parámetros',
  'clin.discrepancia_fuentes': 'Discrepancia entre fuentes',
  'clin.horario_inconsistente': 'Inconsistencia de horarios',
  'clin.cambio_historico': 'Cambio histórico a revisar',
  'clin.dato_faltante_esperado': 'Dato faltante esperado',
}

const PARAM_LABEL: Record<string, string> = {
  peso: 'Peso',
  talla: 'Talla',
  cintura: 'Cintura',
  pa_sistolica: 'PAS',
  pa_diastolica: 'PAD',
  fc: 'FC',
  expectativa: 'Expectativa',
  unidad: 'Unidad',
  variable: 'Parámetro',
  variable_esperada: 'Parámetro esperado',
  actual: 'Actual',
  anterior: 'Previo',
  referencia: 'Referencia',
  pas: 'PAS',
  pad: 'PAD',
  delta_abs: 'Diferencia',
  delta_pct: 'Diferencia %',
  dias_entre: 'Días entre mediciones',
  toma: 'Toma',
  posicion: 'Posición',
  parametros: 'Parámetros',
  visita_anterior: 'Visita previa',
  fci_inicio: 'Inicio FCI',
  horas_vitales: 'Horas de signos vitales',
}

const CATEGORIA_LABEL: Record<string, string> = {
  antropometria: 'Antropometría',
  signos_vitales: 'Signos vitales',
  duplicidad: 'Duplicidad',
  unidades: 'Unidades',
  horarios: 'Horarios',
  faltantes: 'Faltantes',
  fuentes: 'Fuentes',
  historico: 'Histórico',
}

function fmt(n: unknown): string {
  if (n == null || n === '') return '—'
  return String(n)
}

function tituloRegla(codigo: string): string {
  return TITULOS[codigo] || codigo.replace(/^clin\./, '').replace(/_/g, ' ')
}

function labelEstado(estado: string): string {
  return ESTADOS.find(e => e.value === estado)?.label || estado.replace(/_/g, ' ')
}

function labelCategoria(cat: string): string {
  return CATEGORIA_LABEL[cat] || cat.replace(/_/g, ' ')
}

function labelParam(clave: string): string {
  return PARAM_LABEL[clave] || clave.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
}

/** ISO o YYYY-MM-DD → DD/MM/AAAA */
function fechaDMY(v: string | null | undefined): string {
  if (!v) return '—'
  const m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (m) return `${m[3]}/${m[2]}/${m[1]}`
  const d = new Date(v)
  if (Number.isNaN(d.getTime())) return String(v)
  const dd = String(d.getDate()).padStart(2, '0')
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  return `${dd}/${mm}/${d.getFullYear()}`
}

function fechaHoraDMY(v: string | null | undefined): string {
  if (!v) return '—'
  const m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/)
  if (m) return `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}`
  return fechaDMY(v)
}

function humanizarListaParams(vals: unknown): string {
  if (!Array.isArray(vals)) return fmt(vals)
  return vals.map(v => labelParam(String(v))).join(', ')
}

function humanizarMotivo(motivo: string): string {
  let out = motivo || ''
  const reemplazos: [string, string][] = [
    ['pa_sistolica', 'PAS'],
    ['pa_diastolica', 'PAD'],
    ['variable_esperada', 'parámetro esperado'],
    ['horas_vitales', 'horas de signos vitales'],
    ['cintura', 'cintura'],
    ['talla', 'talla'],
    ['peso', 'peso'],
    ['expectativa', 'expectativa'],
  ]
  for (const [desde, hacia] of reemplazos) {
    out = out.split(desde).join(hacia)
  }
  // FC solo como token entre separadores/paréntesis/comas (evitar falsos positivos).
  out = out.replace(/(^|[^A-Za-zÁÉÍÓÚáéíóú])fc([^A-Za-zÁÉÍÓÚáéíóú]|$)/g, '$1FC$2')
  return out
}

function textoValores(h: Hallazgo): string {
  const v = h.valores || {}
  const partes: string[] = []
  if (v.actual != null && v.referencia != null) {
    partes.push(`Actual ${fmt(v.actual)} · referencia ${fmt(v.referencia)}`)
  } else if (v.actual != null && v.anterior != null) {
    partes.push(`Actual ${fmt(v.actual)} · previo ${fmt(v.anterior)}`)
  } else if (v.pas != null && v.pad != null) {
    partes.push(`PAS ${fmt(v.pas)} / PAD ${fmt(v.pad)}`)
  } else if (v.fc != null) {
    partes.push(`FC ${fmt(v.fc)} lpm`)
  } else if (v.variable_esperada != null) {
    partes.push(`Esperado: ${labelParam(String(v.variable_esperada))}`)
  } else if (Array.isArray(v.parametros)) {
    partes.push(`Parámetros: ${humanizarListaParams(v.parametros)}`)
  } else if (v.variable != null) {
    partes.push(labelParam(String(v.variable)))
  }
  if (v.delta_abs != null) {
    const pct = v.delta_pct != null ? ` (${fmt(v.delta_pct)}%)` : ''
    partes.push(`Diferencia ${fmt(v.delta_abs)}${pct}`)
  }
  if (v.dias_entre != null) partes.push(`${fmt(v.dias_entre)} días entre mediciones`)
  if (v.toma != null && v.toma !== '' && v.toma !== 0) partes.push(`toma ${fmt(v.toma)}`)
  if (v.posicion) partes.push(String(v.posicion))
  if (v.visita_anterior) partes.push(`visita previa ${fmt(v.visita_anterior)}`)
  return partes.join(' · ') || humanizarMotivo(h.motivo) || 'Sin detalle de valores'
}

function textoEvidenciaHumana(h: Hallazgo): string {
  const e = h.evidencia || {}
  const partes: string[] = []
  if (e.etiqueta) partes.push(String(e.etiqueta))
  if (e.nota) partes.push(String(e.nota))
  if (e.min_parametros != null) partes.push(`Mínimo de parámetros iguales: ${fmt(e.min_parametros)}`)
  const umb = e.umbrales as Record<string, unknown> | undefined
  if (umb && typeof umb === 'object') {
    const bits = Object.entries(umb)
      .filter(([, val]) => val != null && val !== '')
      .map(([k, val]) => `${labelParam(k)}: ${val}`)
    if (bits.length) partes.push(`Umbrales orientativos: ${bits.join(', ')}`)
  }
  if (e.fci_inicio || (h.valores && h.valores.fci_inicio)) {
    partes.push(`Inicio FCI: ${fmt(e.fci_inicio ?? h.valores.fci_inicio)}`)
  }
  if (Array.isArray(h.valores?.horas_vitales)) {
    partes.push(`Horas de signos vitales: ${(h.valores.horas_vitales as string[]).join(', ')}`)
  }
  if (!partes.length) return 'Evidencia registrada en StudyFlow (calidad de datos QA).'
  return partes.join(' · ')
}

export function AuditoriaHub({ tabInicial = 'clinica' as Tab }: { tabInicial?: Tab }) {
  const inicial: Tab = tabInicial === 'operativa' ? 'operativa' : 'clinica'
  const [tab, setTab] = useState<Tab>(inicial)
  const [usuario] = useState(() => sessionStorage.getItem('sf-usuario') || localStorage.getItem('studyflow-usuario') || '1')
  const [protocolo, setProtocolo] = useState('')
  const [participante, setParticipante] = useState('')
  const [categoria, setCategoria] = useState('')
  const [estado, setEstado] = useState('')
  const [reglaFiltro, setReglaFiltro] = useState('')
  const [fechaDesde, setFechaDesde] = useState('')
  const [fechaHasta, setFechaHasta] = useState('')
  const [datos, setDatos] = useState<Lista | null>(null)
  const [sel, setSel] = useState<Hallazgo | null>(null)
  const [aviso, setAviso] = useState('')
  const [obs, setObs] = useState('')
  const [estadoEdit, setEstadoEdit] = useState<string>('en_revision')
  const [serie, setSerie] = useState<{ etiqueta: string; valor: number }[] | null>(null)
  const [pagina, setPagina] = useState(1)
  const [cargando, setCargando] = useState(false)

  const headers = useMemo(() => ({ 'X-Usuario-Id': usuario, 'Content-Type': 'application/json' }), [usuario])

  useEffect(() => {
    setTab(inicial)
  }, [inicial])

  async function cargar() {
    setCargando(true)
    const params = new URLSearchParams()
    if (protocolo.trim()) params.set('protocolo', protocolo.trim())
    if (participante.trim()) params.set('participante', participante.trim())
    if (categoria.trim()) params.set('categoria', categoria.trim())
    if (estado.trim()) params.set('estado_revision', estado.trim())
    if (reglaFiltro.trim()) params.set('regla_codigo', reglaFiltro.trim())
    if (fechaDesde.trim()) params.set('fecha_desde', fechaDesde.trim())
    if (fechaHasta.trim()) params.set('fecha_hasta', fechaHasta.trim())
    const r = await fetch(`${API}/api/clinical/auditoria-clinica/hallazgos?${params}`, { headers })
    setCargando(false)
    if (!r.ok) {
      setAviso('No se pudo cargar la auditoría clínica (QA).')
      setDatos({
        hallazgos: [],
        indicadores: { total: 0, pendiente: 0, en_revision: 0, justificado: 0, corregido_en_origen: 0, falso_positivo: 0 },
        facetas: { protocolos: [], categorias: [], por_regla: {}, total_vigentes: 0 },
      })
      return
    }
    const data = (await r.json().catch(() => null)) as Lista | null
    if (!data || typeof data !== 'object') {
      setAviso('Respuesta de auditoría incompleta.')
      setDatos({ hallazgos: [], indicadores: { total: 0 } })
      return
    }
    let hallazgos = Array.isArray(data.hallazgos) ? data.hallazgos : []
    if (reglaFiltro.trim()) {
      hallazgos = hallazgos.filter(h => h.regla_codigo === reglaFiltro)
    }
    const porReglaFacetas = data.facetas?.por_regla
    const porReglaCalc: Record<string, number> = { ...(porReglaFacetas || {}) }
    if (!porReglaFacetas) {
      for (const h of (Array.isArray(data.hallazgos) ? data.hallazgos : hallazgos)) {
        porReglaCalc[h.regla_codigo] = (porReglaCalc[h.regla_codigo] || 0) + 1
      }
    }
    const indicadores = {
      ...(data.indicadores && typeof data.indicadores === 'object' ? data.indicadores : {}),
      total: hallazgos.length,
      pendiente: hallazgos.filter(h => h.estado_revision === 'pendiente').length,
      en_revision: hallazgos.filter(h => h.estado_revision === 'en_revision').length,
      justificado: hallazgos.filter(h => h.estado_revision === 'justificado').length,
      corregido_en_origen: hallazgos.filter(h => h.estado_revision === 'corregido_en_origen').length,
      falso_positivo: hallazgos.filter(h => h.estado_revision === 'falso_positivo').length,
      por_regla: porReglaCalc,
    }
    const facetas = {
      protocolos: data.facetas?.protocolos || [...new Set(hallazgos.map(h => h.protocolo).filter(Boolean))].sort(),
      categorias: data.facetas?.categorias || [...new Set(hallazgos.map(h => h.categoria).filter(Boolean))].sort(),
      por_regla: porReglaCalc,
      total_vigentes: data.facetas?.total_vigentes ?? Object.values(porReglaCalc).reduce((a, n) => a + n, 0),
    }
    setDatos({ ...data, hallazgos, indicadores, facetas })
    setAviso('')
    setPagina(1)
    if (sel) setSel(hallazgos.find(h => h.id === sel.id) || null)
  }

  async function evaluar() {
    setAviso('Evaluando reglas QA…')
    const r = await fetch(`${API}/api/clinical/auditoria-clinica/evaluar`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ protocolo: protocolo.trim(), participante: participante.trim() }),
    })
    if (!r.ok) {
      setAviso('Evaluación fallida.')
      return
    }
    const out = await r.json().catch(() => ({}))
    setAviso(`Evaluación: +${out.creados ?? 0} nuevos · ${out.actualizados ?? 0} actualizados · ${out.no_reproducibles ?? 0} no reproducibles.`)
    await cargar()
  }

  async function abrirDetalle(h: Hallazgo) {
    const r = await fetch(`${API}/api/clinical/auditoria-clinica/hallazgos/${h.id}`, { headers })
    const full = r.ok ? ((await r.json()) as Hallazgo) : h
    setSel(full)
    setObs(full.observaciones || '')
    setEstadoEdit(full.estado_revision === 'pendiente' ? 'en_revision' : full.estado_revision)
    const v = full.valores || {}
    if (typeof v.actual === 'number' && (typeof v.referencia === 'number' || typeof v.anterior === 'number')) {
      setSerie([
        { etiqueta: 'Referencia', valor: Number(v.referencia ?? v.anterior) },
        { etiqueta: 'Actual', valor: Number(v.actual) },
      ])
    } else {
      setSerie(null)
    }
  }

  async function guardarRevision() {
    if (!sel) return
    const r = await fetch(`${API}/api/clinical/auditoria-clinica/hallazgos/${sel.id}/revision`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ estado_revision: estadoEdit, observaciones: obs }),
    })
    if (!r.ok) {
      setAviso('No se pudo guardar la revisión.')
      return
    }
    setSel(await r.json())
    await cargar()
  }

  function ir360() {
    if (!sel) return
    localStorage.setItem('studyflow-360-protocolo', sel.protocolo)
    localStorage.setItem('studyflow-360-participante', sel.participante)
    window.dispatchEvent(new CustomEvent('studyflow-abrir-360', {
      detail: { protocolo: sel.protocolo, participante: sel.participante },
    }))
  }

  useEffect(() => {
    if (tab === 'clinica') void cargar()
  }, [tab, usuario])

  const ind = datos?.indicadores
  const lista = Array.isArray(datos?.hallazgos) ? datos!.hallazgos! : []
  const facetas = datos?.facetas
  const protocolos = facetas?.protocolos || []
  const categorias = facetas?.categorias || []
  const porRegla = facetas?.por_regla || (typeof ind?.por_regla === 'object' ? (ind.por_regla as Record<string, number>) : {})
  const reglasOrdenadas = Object.entries(porRegla).sort((a, b) => b[1] - a[1])
  const totalPaginas = Math.max(1, Math.ceil(lista.length / PAGE_SIZE))
  const paginaSegura = Math.min(pagina, totalPaginas)
  const slice = lista.slice((paginaSegura - 1) * PAGE_SIZE, paginaSegura * PAGE_SIZE)

  function toggleRegla(codigo: string) {
    setReglaFiltro(actual => (actual === codigo ? '' : codigo))
  }

  useEffect(() => {
    if (tab !== 'clinica') return
    void cargar()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reglaFiltro, protocolo])

  return (
    <section className="auditoria-hub" data-testid="auditoria-hub-etapa3" data-build="etapa3-v3d">
      <div className="page-heading">
        <div>
          <p className="eyebrow">AUDITORÍA</p>
          <h1>Auditoría</h1>
          <p className="field-note">
            Calidad de datos sobre histórico sintético (QA). Umbrales orientativos — no requisitos clínicos ni diagnósticos.
          </p>
        </div>
        <div className="heading-actions">
          {tab === 'clinica' && (
            <>
              <button type="button" className="secondary" onClick={() => void cargar()} disabled={cargando}>
                {cargando ? 'Cargando…' : 'Actualizar'}
              </button>
              <button type="button" className="primary" onClick={() => void evaluar()}>Evaluar reglas</button>
            </>
          )}
        </div>
      </div>

      <div className="auditoria-tabs" role="tablist" aria-label="Ámbito de auditoría">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'clinica'}
          className={tab === 'clinica' ? 'is-on' : ''}
          onClick={() => setTab('clinica')}
        >
          Clínica
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'operativa'}
          className={tab === 'operativa' ? 'is-on' : ''}
          onClick={() => setTab('operativa')}
        >
          Operativa
        </button>
      </div>

      {tab === 'operativa' && (
        <div className="auditoria-tab-panel auditoria-operativa-embed" data-testid="auditoria-tab-operativa">
          <Auditoria />
        </div>
      )}

      {tab === 'clinica' && (
        <div className="auditoria-tab-panel auditoria-clinica-board" data-testid="auditoria-tab-clinica">
          <div className="auditoria-proto-atajos" aria-label="Conjuntos QA">
            <span className="auditoria-proto-label">Conjunto</span>
            <button
              type="button"
              className={`auditoria-regla-chip${!protocolo ? ' is-on' : ''}`}
              onClick={() => { setProtocolo(''); setPagina(1) }}
            >
              Todos
            </button>
            {['QA-AUDIT-V2', 'QA-AUDIT', ...protocolos.filter(p => !['QA-AUDIT-V2', 'QA-AUDIT'].includes(p))].map(p => (
              <button
                key={p}
                type="button"
                className={`auditoria-regla-chip${protocolo === p ? ' is-on' : ''}`}
                onClick={() => { setProtocolo(p); setPagina(1) }}
                title={p === 'QA-AUDIT-V2' ? 'Sintético V2 (test) — casos conocidos' : p === 'QA-AUDIT' ? 'Sintético legado (demo)' : p}
              >
                {p === 'QA-AUDIT-V2' ? 'QA-AUDIT-V2 (nuevo)' : p === 'QA-AUDIT' ? 'QA-AUDIT (legado)' : p}
              </button>
            ))}
          </div>

          <div className="estadisticas-filtros">
            <label>Protocolo
              <select value={protocolo} onChange={e => { setProtocolo(e.target.value); setPagina(1) }}>
                <option value="">Todos</option>
                {['QA-AUDIT-V2', 'QA-AUDIT', ...protocolos.filter(p => !['QA-AUDIT-V2', 'QA-AUDIT'].includes(p))].filter((p, i, arr) => arr.indexOf(p) === i).map(p => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </label>
            <label>Participante
              <input value={participante} onChange={e => setParticipante(e.target.value)} placeholder="Nº participante" />
            </label>
            <label>Categoría
              <select value={categoria} onChange={e => setCategoria(e.target.value)}>
                <option value="">Todas</option>
                {categorias.map(c => <option key={c} value={c}>{labelCategoria(c)}</option>)}
              </select>
            </label>
            <label>Desde
              <input type="date" value={fechaDesde} onChange={e => setFechaDesde(e.target.value)} />
            </label>
            <label>Hasta
              <input type="date" value={fechaHasta} onChange={e => setFechaHasta(e.target.value)} />
            </label>
            <label>Estado
              <select value={estado} onChange={e => setEstado(e.target.value)}>
                <option value="">Todos</option>
                {ESTADOS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </label>
            <button type="button" className="secondary" onClick={() => void cargar()}>Filtrar</button>
          </div>

          {aviso && <p className="sync-notice">{aviso}</p>}

          <ul className="estadisticas-resumen auditoria-kpis" aria-label="Indicadores de revisión">
            <li><span>Total</span><strong>{fmt(ind?.total ?? lista.length)}</strong></li>
            <li><span>Pendiente</span><strong>{fmt(ind?.pendiente ?? 0)}</strong></li>
            <li><span>En revisión</span><strong>{fmt(ind?.en_revision ?? 0)}</strong></li>
            <li><span>Justificado</span><strong>{fmt(ind?.justificado ?? 0)}</strong></li>
            <li><span>Corregido en origen</span><strong>{fmt(ind?.corregido_en_origen ?? 0)}</strong></li>
            <li><span>Falso positivo</span><strong>{fmt(ind?.falso_positivo ?? 0)}</strong></li>
          </ul>

          {reglasOrdenadas.length > 0 && (
            <div className="auditoria-reglas-resumen" aria-label="Hallazgos por tipo de regla">
              <p className="auditoria-reglas-titulo">Por tipo de regla</p>
              <div className="auditoria-regla-chips">
                <button
                  type="button"
                  className={`auditoria-regla-chip${!reglaFiltro ? ' is-on' : ''}`}
                  onClick={() => setReglaFiltro('')}
                >
                  Todas <strong>{facetas?.total_vigentes ?? reglasOrdenadas.reduce((a, [, n]) => a + n, 0)}</strong>
                </button>
                {reglasOrdenadas.map(([codigo, n]) => (
                  <button
                    key={codigo}
                    type="button"
                    className={`auditoria-regla-chip${reglaFiltro === codigo ? ' is-on' : ''}`}
                    onClick={() => toggleRegla(codigo)}
                    title={codigo}
                  >
                    {tituloRegla(codigo)} <strong>{n}</strong>
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="auditoria-split">
            <div className="auditoria-lista">
              <table className="historico-tabla p360-listado auditoria-tabla-compacta">
                <thead>
                  <tr>
                    <th>Hallazgo</th>
                    <th>Protocolo</th>
                    <th>Participante</th>
                    <th>Visita</th>
                    <th>Fecha</th>
                    <th>Estado</th>
                  </tr>
                </thead>
                <tbody>
                  {slice.length === 0 && (
                    <tr>
                      <td colSpan={6}>{cargando ? 'Cargando…' : 'Sin hallazgos con los filtros actuales.'}</td>
                    </tr>
                  )}
                  {slice.map(h => (
                    <tr
                      key={h.id}
                      className={`p360-row${sel?.id === h.id ? ' is-selected' : ''}`}
                      onClick={() => void abrirDetalle(h)}
                    >
                      <td>
                        <strong>{tituloRegla(h.regla_codigo)}</strong>
                        <div className="p360-muted">{humanizarMotivo(h.motivo)}</div>
                      </td>
                      <td>{h.protocolo}</td>
                      <td>{h.participante}</td>
                      <td>{h.visita}</td>
                      <td>{fechaDMY(h.fecha_clinica)}</td>
                      <td>{labelEstado(h.estado_revision)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="auditoria-paginacion" aria-label="Paginación">
                <button
                  type="button"
                  className="secondary"
                  disabled={paginaSegura <= 1}
                  onClick={() => setPagina(p => Math.max(1, p - 1))}
                >
                  Anterior
                </button>
                <span>
                  Página {paginaSegura} de {totalPaginas}
                  {' · '}
                  {lista.length} hallazgo{lista.length === 1 ? '' : 's'}
                </span>
                <button
                  type="button"
                  className="secondary"
                  disabled={paginaSegura >= totalPaginas}
                  onClick={() => setPagina(p => Math.min(totalPaginas, p + 1))}
                >
                  Siguiente
                </button>
              </div>
            </div>

            <aside className="auditoria-detalle" aria-live="polite">
              {!sel && <p className="p360-muted">Seleccioná un hallazgo para ver el detalle y resolverlo.</p>}
              {sel && (
                <>
                  <h2>{tituloRegla(sel.regla_codigo)}</h2>
                  <p className="auditoria-motivo">{humanizarMotivo(sel.motivo)}</p>
                  <dl className="auditoria-dl">
                    <div><dt>Participante</dt><dd>{sel.participante}</dd></div>
                    <div><dt>Protocolo</dt><dd>{sel.protocolo}</dd></div>
                    <div><dt>Visita</dt><dd>{sel.visita}</dd></div>
                    <div><dt>Fecha clínica</dt><dd>{fechaDMY(sel.fecha_clinica)}</dd></div>
                    <div><dt>Categoría</dt><dd>{labelCategoria(sel.categoria)}</dd></div>
                    <div><dt>Valores</dt><dd>{textoValores(sel)}</dd></div>
                    <div><dt>Evidencia</dt><dd>{textoEvidenciaHumana(sel)}</dd></div>
                    <div><dt>Vigencia</dt><dd>{sel.vigencia}</dd></div>
                    <div><dt>Detectado</dt><dd>{fechaHoraDMY(sel.detectado_en)}</dd></div>
                    <div><dt>Última eval.</dt><dd>{fechaHoraDMY(sel.evaluado_en)}</dd></div>
                  </dl>

                  {serie && (
                    <div className="auditoria-spark" aria-label="Comparación de valores">
                      {serie.map(p => (
                        <div
                          key={p.etiqueta}
                          className="auditoria-spark-bar"
                          style={{ height: `${Math.max(12, Math.min(72, Math.abs(Number(p.valor))))}px` }}
                          title={`${p.etiqueta}: ${p.valor}`}
                        >
                          <span>{p.valor}</span>
                        </div>
                      ))}
                      <div className="auditoria-spark-legend">
                        {serie.map(p => <span key={p.etiqueta}>{p.etiqueta}</span>)}
                      </div>
                    </div>
                  )}

                  <div className="auditoria-revision">
                    <label>Estado de revisión
                      <select value={estadoEdit} onChange={e => setEstadoEdit(e.target.value)}>
                        {ESTADOS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
                      </select>
                    </label>
                    <label>Observaciones
                      <textarea value={obs} onChange={e => setObs(e.target.value)} rows={3} placeholder="Justificación o notas de revisión" />
                    </label>
                    <div className="auditoria-detalle-actions">
                      <button type="button" className="primary" onClick={() => void guardarRevision()}>Guardar revisión</button>
                      <button type="button" className="secondary" onClick={ir360}>Paciente 360°</button>
                    </div>
                  </div>

                  {(sel.historial || []).length > 0 && (
                    <div className="auditoria-historial-block">
                      <h3>Historial</h3>
                      <ol className="auditoria-historial">
                        {sel.historial!.map((e, i) => (
                          <li key={i}>
                            {fechaHoraDMY(e.ocurrido_en)} · {e.accion.replace(/_/g, ' ')}
                            {e.actor_id != null ? ` · usuario ${e.actor_id}` : ''}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </>
              )}
            </aside>
          </div>
        </div>
      )}
    </section>
  )
}
