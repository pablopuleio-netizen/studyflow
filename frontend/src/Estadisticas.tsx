import { useEffect, useMemo, useRef, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type ProtocoloCatalogo = {
  codigo: string
  alpha_id: string
  etiqueta: string
  nombre_completo?: string
  participantes: number
  visitas: number
}

function protocolosVisibles(filas: ProtocoloCatalogo[]): ProtocoloCatalogo[] {
  const conNombre = new Set(
    filas.filter(f => !/^\d+$/.test(f.codigo)).map(f => f.alpha_id),
  )
  const porClave = new Map<string, ProtocoloCatalogo>()
  for (const fila of filas) {
    if (/^\d+$/.test(fila.codigo) && conNombre.has(fila.alpha_id)) continue
    const clave = fila.codigo.toLowerCase()
    const previa = porClave.get(clave)
    const mejor = !previa || (previa.codigo === previa.codigo.toLowerCase() && fila.codigo !== fila.codigo.toLowerCase())
    if (mejor) porClave.set(clave, fila)
  }
  return [...porClave.values()].sort((a, b) => (
    etiquetaProtocolo(a).localeCompare(etiquetaProtocolo(b), 'es', { sensitivity: 'base', numeric: true })
  ))
}

function nombreProtocolo(fila: ProtocoloCatalogo): string {
  const completo = (fila.nombre_completo || '').trim()
  const etiqueta = (fila.etiqueta || '').trim()
  const completoUtil = completo && completo.toLowerCase() !== fila.codigo.toLowerCase() ? completo : ''
  const etiquetaUtil = etiqueta && !/^\d+$/.test(etiqueta) && !/^alpha /i.test(etiqueta) && etiqueta.toLowerCase() !== fila.codigo.toLowerCase()
    ? etiqueta
    : ''
  if (completoUtil && etiquetaUtil && !completoUtil.toLowerCase().includes(etiquetaUtil.toLowerCase())) {
    return `${completoUtil} · ${etiquetaUtil}`
  }
  return completoUtil || etiquetaUtil
}

function etiquetaProtocolo(fila: ProtocoloCatalogo): string {
  const nombre = nombreProtocolo(fila)
  const cantidad = fila.participantes > 0 ? ` (${fila.participantes})` : ''
  if (/^\d+$/.test(fila.codigo)) {
    return nombre ? `${nombre} · Alpha ${fila.codigo}${cantidad}` : `Alpha ${fila.codigo}${cantidad}`
  }
  return nombre ? `${fila.codigo} · ${nombre}${cantidad}` : `${fila.codigo}${cantidad}`
}

function rotuloProtocolo(codigo: string, filas: ProtocoloCatalogo[]): string {
  const fila = filas.find(item => item.codigo.toLowerCase() === codigo.toLowerCase())
  if (!fila) return codigo
  const nombre = nombreProtocolo(fila)
  if (!nombre) return codigo
  if (/^\d+$/.test(fila.codigo)) return `${nombre} · Alpha ${fila.codigo}`
  return `${fila.codigo} · ${nombre}`
}

function MenuProtocolos({
  valor,
  opciones,
  onElegir,
}: {
  valor: string
  opciones: ProtocoloCatalogo[]
  onElegir: (codigo: string) => void
}) {
  const [abierto, setAbierto] = useState(false)
  const elegido = opciones.find(fila => fila.codigo === valor)
  return (
    <div className="p360-menu-wrap">
      <button
        type="button"
        className="p360-menu-btn"
        aria-expanded={abierto}
        aria-haspopup="listbox"
        onClick={() => setAbierto(valorActual => !valorActual)}
      >
        {elegido ? etiquetaProtocolo(elegido) : 'Elegir protocolo'}
      </button>
      {abierto && (
        <ul className="p360-menu" role="listbox" aria-label="Protocolos descargados">
          <li>
            <button type="button" onClick={() => { onElegir(''); setAbierto(false) }}>Elegir protocolo</button>
          </li>
          {opciones.length === 0 && <li className="p360-muted">Todavía no hay protocolos descargados.</li>}
          {opciones.map(fila => (
            <li key={fila.codigo}>
              <button
                type="button"
                role="option"
                aria-selected={fila.codigo === valor}
                onClick={() => { onElegir(fila.codigo); setAbierto(false) }}
              >
                {etiquetaProtocolo(fila)}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

type PacienteRow = {
  protocolo: string
  protocolos?: string[]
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

type LabDelta = { absoluto: number | null; porcentual: number | null }

type LabPunto = {
  id: number
  visita: string
  visita_origen: string
  fecha: string | null
  valor: string
  valor_numerico: number | null
  operador: string | null
  unidad_original: string | null
  unidad_normalizada: string | null
  ref_min: number | null
  ref_max: number | null
  ref_texto: string | null
  laboratorio_origen: string | null
  tipo_muestra: string | null
  anormal_informado: boolean | null
  cs_ncs: string | null
  es_basal: boolean
  delta_basal: LabDelta
  delta_anterior: LabDelta
}

type LabTarjeta = {
  id: string
  etiqueta: string
  en_catalogo: boolean
  ultimo: {
    valor: string | null
    valor_numerico: number | null
    unidad: string | null
    fecha: string | null
    visita: string | null
    ref_min: number | null
    ref_max: number | null
    anormal_informado: boolean | null
    cs_ncs: string | null
  } | null
  basal: { valor: string | null; valor_numerico: number | null; unidad: string | null } | null
  delta_basal: LabDelta | null
  delta_anterior: LabDelta | null
  puntos: number
}

type Laboratorio360 = {
  protocolo: string
  participante: string
  parametros_disponibles: string[]
  parametro_seleccionado: string | null
  tarjetas: LabTarjeta[]
  series: Record<string, { puntos: LabPunto[]; basal: Record<string, unknown> | null; total: number; etiqueta: string }>
  historico: {
    id: number
    parametro_codigo: string
    parametro_original: string
    visita: string
    resultado_en: string | null
    valor: string
    unidad_original: string | null
    ref_min: number | null
    ref_max: number | null
    laboratorio_origen: string | null
    es_basal: boolean
    cs_ncs: string | null
    anormal_informado: boolean | null
    fuera_de_rango_referencia: boolean | null
  }[]
  limitaciones: string[]
}

type TimelineVisita = { visita: string; visita_id: string; fecha: string | null; basal: boolean; rol_visita: string; captura: string }

type Ficha360 = {
  protocolo: string
  protocolos_disponibles?: string[]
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
  timeline: TimelineVisita[]
  eventos_adversos: { visitas: { visita: string; visita_id: string; fecha: string | null; valor: string; disponibilidad: string }[]; nota: string }
  hallazgos: { regla: string; tipo?: string; visita?: string; visita_id?: string; certeza?: string; evidencia?: Record<string, unknown> }[]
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
  laboratorio?: Laboratorio360
}

function tituloPaciente(nombre: string | null | undefined, participante: string) {
  const n = (nombre || '').trim()
  if (!n) return participante
  if (n.includes(',')) return n
  const partes = n.split(/\s+/).filter(Boolean)
  if (partes.length >= 2) return `${partes[0]}, ${partes.slice(1).join(' ')}`
  return n
}

const ETIQUETAS_VARIABLE: Record<string, string> = {
  peso: 'Peso',
  talla: 'Talla',
  cintura: 'Cintura',
  cadera: 'Cadera',
  imc: 'IMC',
  pa_sistolica: 'PA sistólica',
  pa_diastolica: 'PA diastólica',
  fc: 'Frecuencia cardíaca',
  fr: 'Frecuencia respiratoria',
  temperatura: 'Temperatura',
  eventos_adversos: 'Eventos adversos',
  consentimiento_inicio: 'Inicio del consentimiento',
}

const ORDEN_SIGNOS = ['fc', 'peso', 'imc', 'cintura', 'talla', 'cadera', 'temperatura', 'fr']

function etiquetaVariable(codigo: string) {
  return ETIQUETAS_VARIABLE[codigo] || codigo.replaceAll('_', ' ')
}

function fechaCorta(iso: string | null | undefined) {
  const dia = (iso || '').slice(0, 10)
  const [anio, mes, numero] = dia.split('-').map(Number)
  if (!anio || !mes || !numero) return dia
  return new Date(anio, mes - 1, numero).toLocaleDateString('es-AR', { day: 'numeric', month: 'short', year: 'numeric' })
}

function fechaHora(iso: string | null | undefined) {
  if (!iso) return '—'
  const fecha = fechaCorta(iso)
  const hora = iso.length >= 16 ? iso.slice(11, 16) : ''
  return hora ? `${fecha} · ${hora}` : fecha
}

function etiquetaCaptura(captura: string) {
  if (captura === 'completa') return 'Completa'
  if (captura === 'parcial') return 'Parcial'
  if (captura === 'sin_mediciones') return 'Sin mediciones'
  return captura
}

type MedicionVisita = Ficha360['historico']['visitas'][number]['mediciones'][number]

function unidadVisible(unidad: string | null | undefined) {
  if (!unidad) return ''
  return unidad.replace(/m2/g, 'm²')
}

function metaToma(m: { toma: number | null; hora: string | null; posicion: string | null }, varias = false) {
  const partes: string[] = []
  if (m.toma != null && (varias || m.hora || m.posicion)) partes.push(`Toma ${m.toma}`)
  if (m.hora) partes.push(m.hora)
  if (m.posicion) partes.push(m.posicion)
  return partes.join(' · ')
}

function DetalleVisita({
  titulo,
  fecha,
  captura,
  basal,
  mediciones,
  ocultar,
  revisiones,
  onVersiones,
  onCerrarRevisiones,
}: {
  titulo: string
  fecha: string | null
  captura: string
  basal: boolean
  mediciones: MedicionVisita[]
  ocultar: string[]
  revisiones: { valor_vigente: string; revisiones: { valor: string; reemplazado_en: string }[] } | null
  onVersiones: (medicionId: number | null | undefined) => void
  onCerrarRevisiones: () => void
}) {
  const porVariable = new Map<string, MedicionVisita[]>()
  for (const medicion of mediciones) {
    const lista = porVariable.get(medicion.variable) || []
    lista.push(medicion)
    porVariable.set(medicion.variable, lista)
  }
  const pas = porVariable.get('pa_sistolica') || []
  const pad = porVariable.get('pa_diastolica') || []
  const tomas = [...new Set([...pas, ...pad].map(m => m.toma ?? 0))].sort((a, b) => a - b)
  const presion = tomas.map(toma => ({
    toma,
    sistolica: pas.find(m => (m.toma ?? 0) === toma),
    diastolica: pad.find(m => (m.toma ?? 0) === toma),
  })).filter(fila => fila.sistolica || fila.diastolica)
  const usados = new Set(['pa_sistolica', 'pa_diastolica', ...ocultar])
  const signos = ORDEN_SIGNOS.flatMap(clave => {
    const filas = porVariable.get(clave)
    if (!filas?.length) return []
    usados.add(clave)
    return [{ clave, filas }]
  })
  const resto = mediciones.filter(m => !usados.has(m.variable))

  return (
    <section className="p360-panel p360-visita">
      <header className="p360-visita-head">
        <div>
          <h3>{titulo}</h3>
          <p>
            {fecha ? fechaCorta(fecha) : 'Sin fecha'}
            {basal ? ' · Basal' : ''}
          </p>
        </div>
        {captura ? <span className="p360-badge" data-captura={captura}>{etiquetaCaptura(captura)}</span> : null}
      </header>
      {mediciones.length === 0 ? (
        <p className="p360-muted">Esta visita no tiene mediciones descargadas.</p>
      ) : (
        <div className="p360-signos">
          {presion.length > 0 && (
            <article className="p360-signo">
              <span>Presión arterial</span>
              {presion.map(fila => {
                const detalle = metaToma({
                  toma: fila.sistolica?.toma ?? fila.diastolica?.toma ?? null,
                  hora: fila.sistolica?.hora || fila.diastolica?.hora || null,
                  posicion: fila.sistolica?.posicion || fila.diastolica?.posicion || null,
                }, presion.length > 1)
                return (
                  <div key={fila.toma}>
                    <strong>
                      {fila.sistolica?.valor || '—'}/{fila.diastolica?.valor || '—'}
                      <small>mmHg</small>
                    </strong>
                    {detalle ? <em>{detalle}</em> : null}
                    {fila.sistolica?.medicion_id ? <button type="button" className="p360-link" onClick={() => onVersiones(fila.sistolica?.medicion_id)}>Versiones</button> : null}
                  </div>
                )
              })}
            </article>
          )}
          {signos.map(signo => (
            <article key={signo.clave} className="p360-signo">
              <span>{etiquetaVariable(signo.clave)}</span>
              {signo.filas.map((fila, i) => (
                <div key={`${signo.clave}-${fila.toma ?? i}`}>
                  <strong>
                    {fila.valor}
                    {fila.unidad ? <small>{unidadVisible(fila.unidad)}</small> : null}
                  </strong>
                  {metaToma(fila, signo.filas.length > 1) ? <em>{metaToma(fila, signo.filas.length > 1)}</em> : null}
                  {fila.medicion_id ? <button type="button" className="p360-link" onClick={() => onVersiones(fila.medicion_id)}>Versiones</button> : null}
                </div>
              ))}
            </article>
          ))}
        </div>
      )}
      {resto.length > 0 && (
        <ul className="p360-resto">
          {resto.map((fila, i) => (
            <li key={`${fila.variable}-${fila.toma ?? i}`}>
              <span>{etiquetaVariable(fila.variable)}</span>
              <strong>
                {fila.valor}{fila.unidad ? ` ${unidadVisible(fila.unidad)}` : ''}
                {metaToma(fila) ? <em>{metaToma(fila)}</em> : null}
              </strong>
              {fila.medicion_id ? <button type="button" className="p360-link" onClick={() => onVersiones(fila.medicion_id)}>Versiones</button> : null}
            </li>
          ))}
        </ul>
      )}
      {revisiones && (
        <div className="p360-revisiones">
          <p>Vigente: {revisiones.valor_vigente} · historial (solo lectura)</p>
          <ul>
            {revisiones.revisiones.length === 0 && <li>Sin revisiones previas</li>}
            {revisiones.revisiones.map((r, i) => (
              <li key={i}>{r.valor} · reemplazado {fechaHora(r.reemplazado_en)}</li>
            ))}
          </ul>
          <button type="button" className="p360-link" onClick={onCerrarRevisiones}>Cerrar</button>
        </div>
      )}
    </section>
  )
}

function etiquetaVisitaOpcion(v: { visita: string; fecha: string | null }) {
  const visita = (v.visita || '').trim() || 'Visita'
  const fecha = (v.fecha || '').slice(0, 10)
  const extras: string[] = []
  if (fecha) extras.push(fecha)
  const periodo = visita.match(/\b(?:Semana|Mes|D[ií]a)\s*\d+/i)
  if (periodo && !fecha) extras.push(periodo[0])
  return extras.length ? `${visita} · ${extras.join(' · ')}` : visita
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

function fmtLabDelta(d: LabDelta | null | undefined) {
  if (!d || d.absoluto == null) return '—'
  const pct = d.porcentual == null ? '' : ` (${d.porcentual > 0 ? '+' : ''}${d.porcentual}%)`
  return `${d.absoluto > 0 ? '+' : ''}${d.absoluto}${pct}`
}

function ChartLab({ puntos, etiqueta }: { puntos: LabPunto[]; etiqueta: string }) {
  const nums = puntos.map(p => p.valor_numerico).filter((n): n is number => n != null && !Number.isNaN(n))
  if (!nums.length) return <p className="p360-muted">Sin serie numérica para {etiqueta}.</p>
  const w = 560
  const h = 160
  const pad = 16
  const min = Math.min(...nums)
  const max = Math.max(...nums)
  const span = max - min || 1
  const coords = puntos
    .map((p, i) => {
      if (p.valor_numerico == null) return null
      const x = pad + (i * (w - 2 * pad)) / Math.max(puntos.length - 1, 1)
      const y = h - pad - ((p.valor_numerico - min) / span) * (h - 2 * pad)
      return `${x},${y}`
    })
    .filter(Boolean)
    .join(' ')
  const refMin = puntos.find(p => p.ref_min != null)?.ref_min
  const refMax = puntos.find(p => p.ref_max != null)?.ref_max
  const yRef = (v: number) => h - pad - ((v - min) / span) * (h - 2 * pad)
  return (
    <div className="p360-chart">
      <svg viewBox={`0 0 ${w} ${h}`} className="p360-chart-svg" role="img" aria-label={`Serie ${etiqueta}`}>
        {refMin != null && refMin >= min && refMin <= max && (
          <line x1={pad} x2={w - pad} y1={yRef(refMin)} y2={yRef(refMin)} stroke="#c4d0de" strokeDasharray="4 3" />
        )}
        {refMax != null && refMax >= min && refMax <= max && (
          <line x1={pad} x2={w - pad} y1={yRef(refMax)} y2={yRef(refMax)} stroke="#c4d0de" strokeDasharray="4 3" />
        )}
        <polyline points={coords} fill="none" stroke="#1680e9" strokeWidth="2.5" />
        {puntos.map((p, i) => {
          if (p.valor_numerico == null) return null
          const x = pad + (i * (w - 2 * pad)) / Math.max(puntos.length - 1, 1)
          const y = h - pad - ((p.valor_numerico - min) / span) * (h - 2 * pad)
          return <circle key={p.id} cx={x} cy={y} r={p.es_basal ? 5 : 3.5} fill={p.es_basal ? '#0b5cab' : '#1680e9'} />
        })}
      </svg>
      <ul className="p360-chart-legend">
        {puntos.map(p => (
          <li key={p.id}>
            <strong>{p.visita}</strong> {p.fecha || '—'} · {p.operador || ''}{p.valor}
            {p.unidad_original ? ` ${p.unidad_original}` : ''}
            {p.es_basal ? ' · basal' : ''}
            {p.ref_min != null || p.ref_max != null ? ` · ref ${p.ref_min ?? '—'}–${p.ref_max ?? '—'}` : ''}
          </li>
        ))}
      </ul>
    </div>
  )
}

function LaboratorioSection({
  lab,
  headers,
}: {
  lab: Laboratorio360
  headers: Record<string, string>
}) {
  const conDatos = lab.tarjetas.filter(t => t.ultimo)
  const [param, setParam] = useState(conDatos[0]?.id || lab.parametro_seleccionado || '')
  const [tablaAbierta, setTablaAbierta] = useState(true)
  const [revisiones, setRevisiones] = useState<{
    resultado: { valor: string; parametro_codigo: string }
    revisiones: { snapshot: { valor?: string }; reemplazado_en: string | null }[]
  } | null>(null)

  const serie = lab.series[param]
  const puntos = serie?.puntos || []
  const tarjeta = lab.tarjetas.find(t => t.id === param)
  const disponibles = lab.parametros_disponibles

  async function verRevisiones(resultadoId: number) {
    const r = await fetch(`${API}/api/clinical/laboratorio-historico/resultados/${resultadoId}/revisiones`, { headers })
    if (!r.ok) return
    setRevisiones(await r.json())
  }

  return (
    <section className="p360-panel p360-lab" data-testid="paciente-360-laboratorio">
      <div className="p360-lab-head">
        <h3>Laboratorio</h3>
        <label className="p360-lab-select">
          Parámetro
          <select value={param} onChange={e => setParam(e.target.value)}>
            {disponibles.map(c => {
              const t = lab.tarjetas.find(x => x.id === c)
              const label = t?.etiqueta || c
              const marca = t?.ultimo ? '' : ' (sin datos)'
              return <option key={c} value={c}>{label}{marca}</option>
            })}
          </select>
        </label>
      </div>

      {conDatos.length === 0 ? (
        <p className="p360-muted">Sin resultados de laboratorio para este participante (Etapa 4A · QA sintético).</p>
      ) : (
        <>
          <div className="p360-cards p360-lab-cards">
            {conDatos.map(t => (
              <button
                key={t.id}
                type="button"
                className={`p360-card${t.id === param ? ' is-active' : ''}`}
                onClick={() => setParam(t.id)}
              >
                <div className="p360-card-top">
                  <span className="p360-card-label">{t.etiqueta}</span>
                </div>
                <div className="p360-card-valor">
                  {t.ultimo?.valor ?? '—'}
                  {t.ultimo?.unidad ? <small> {t.ultimo.unidad}</small> : null}
                </div>
                <div className="p360-card-meta">
                  vs basal {fmtLabDelta(t.delta_basal)} · vs ant. {fmtLabDelta(t.delta_anterior)}
                </div>
                <div className="p360-card-fecha">
                  {t.ultimo?.fecha || '—'}
                  {t.ultimo?.ref_min != null || t.ultimo?.ref_max != null
                    ? ` · ref ${t.ultimo?.ref_min ?? '—'}–${t.ultimo?.ref_max ?? '—'}`
                    : ''}
                  {t.ultimo?.anormal_informado ? ' · anormal lab' : ''}
                  {t.ultimo?.cs_ncs ? ` · ${t.ultimo.cs_ncs}` : ''}
                </div>
              </button>
            ))}
          </div>

          <h4>{tarjeta?.etiqueta || param}</h4>
          <ChartLab puntos={puntos} etiqueta={tarjeta?.etiqueta || param} />

          <div className="p360-lab-deltas">
            <p><strong>Basal confirmado:</strong> {tarjeta?.basal?.valor ?? '—'}{tarjeta?.basal?.unidad ? ` ${tarjeta.basal.unidad}` : ''} · Δ {fmtLabDelta(tarjeta?.delta_basal)}</p>
            <p><strong>Anterior comparable:</strong> Δ {fmtLabDelta(tarjeta?.delta_anterior)}</p>
          </div>

          <button type="button" className="p360-toggle" onClick={() => setTablaAbierta(v => !v)}>
            {tablaAbierta ? 'Ocultar tabla histórica de laboratorio' : 'Mostrar tabla histórica de laboratorio'}
          </button>
          {tablaAbierta && (
            <table className="historico-tabla p360-tabla">
              <thead>
                <tr>
                  <th>Visita</th>
                  <th>Fecha</th>
                  <th>Parámetro</th>
                  <th>Valor</th>
                  <th>Ref.</th>
                  <th>Lab</th>
                  <th>Flags</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {lab.historico
                  .filter(r => !param || r.parametro_codigo === param)
                  .map(r => (
                    <tr key={r.id}>
                      <td>{r.visita}{r.es_basal ? ' · basal' : ''}</td>
                      <td>{r.resultado_en || '—'}</td>
                      <td>{r.parametro_original}</td>
                      <td>{r.valor}{r.unidad_original ? ` ${r.unidad_original}` : ''}</td>
                      <td>{r.ref_min != null || r.ref_max != null ? `${r.ref_min ?? '—'}–${r.ref_max ?? '—'}` : '—'}</td>
                      <td>{r.laboratorio_origen || '—'}</td>
                      <td>
                        {r.fuera_de_rango_referencia ? 'fuera ref' : ''}
                        {r.anormal_informado ? ' anormal' : ''}
                        {r.cs_ncs ? ` ${r.cs_ncs}` : ''}
                        {!r.fuera_de_rango_referencia && !r.anormal_informado && !r.cs_ncs ? '—' : ''}
                      </td>
                      <td>
                        <button type="button" className="p360-link" onClick={() => void verRevisiones(r.id)}>Registro / versiones</button>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          )}
          {revisiones && (
            <div className="p360-revisiones">
              <p>Vigente: {revisiones.resultado.valor} ({revisiones.resultado.parametro_codigo}) · historial append-only</p>
              <ul>
                {revisiones.revisiones.length === 0 && <li>Sin revisiones previas</li>}
                {revisiones.revisiones.map((r, i) => (
                  <li key={i}>{r.snapshot?.valor ?? '—'} · reemplazado {r.reemplazado_en?.slice(0, 19)}</li>
                ))}
              </ul>
              <button type="button" className="p360-link" onClick={() => setRevisiones(null)}>Cerrar</button>
            </div>
          )}
        </>
      )}
      <ul className="p360-lab-notas">
        {(lab.limitaciones || []).map((n, i) => <li key={i}>{n}</li>)}
      </ul>
    </section>
  )
}

function Paciente360View({
  ficha,
  catalogo,
  onBack,
  onProtocolo,
  headers,
}: {
  ficha: Ficha360
  catalogo: ProtocoloCatalogo[]
  onBack: () => void
  onProtocolo: (protocolo: string) => void
  headers: Record<string, string>
}) {
  const [varId, setVarId] = useState(ficha.tarjetas[0]?.id || 'peso')
  const [visitaSel, setVisitaSel] = useState<'todas' | string>('todas')
  const [tablaAbierta, setTablaAbierta] = useState(false)
  const [revisiones, setRevisiones] = useState<{ medicion_id: number; valor_vigente: string; revisiones: { valor: string; reemplazado_en: string }[] } | null>(null)

  useEffect(() => {
    setVisitaSel('todas')
    setVarId(ficha.tarjetas[0]?.id || 'peso')
    setTablaAbierta(false)
    setRevisiones(null)
  }, [ficha.protocolo, ficha.participante])

  const puntos = useMemo(() => ficha.series[varId] || [], [ficha, varId])
  const tarjetaActiva = ficha.tarjetas.find(t => t.id === varId)
  const cob = ficha.encabezado.cobertura
  const protocolos = ficha.protocolos_disponibles?.length
    ? ficha.protocolos_disponibles
    : [ficha.protocolo]
  const visitasOpts = useMemo(() => {
    const items = [...(ficha.timeline || [])]
    return items.sort((a, b) => (b.fecha || '').localeCompare(a.fecha || '') || b.visita_id.localeCompare(a.visita_id))
  }, [ficha.timeline])
  const visitaActiva = visitaSel === 'todas'
    ? null
    : (ficha.historico.visitas.find(v => v.visita_id === visitaSel)
      || ficha.timeline.find(v => v.visita_id === visitaSel)
      || null)
  const historicoVisita = visitaSel === 'todas'
    ? null
    : ficha.historico.visitas.find(v => v.visita_id === visitaSel) || null
  const eaVisita = visitaSel === 'todas'
    ? ficha.eventos_adversos.visitas
    : ficha.eventos_adversos.visitas.filter(e => e.visita_id === visitaSel)
  const hallazgosVisita = visitaSel === 'todas'
    ? (ficha.hallazgos || [])
    : (ficha.hallazgos || []).filter(h => h.visita_id === visitaSel || (!h.visita_id && h.visita && historicoVisita && h.visita === historicoVisita.visita))
  const labVisita = visitaSel === 'todas' || !ficha.laboratorio
    ? null
    : {
        ...ficha.laboratorio,
        historico: (ficha.laboratorio.historico || []).filter(h => h.visita === historicoVisita?.visita || h.visita === visitaActiva?.visita),
      }
  const titulo = tituloPaciente(ficha.nombre, ficha.participante)

  async function verRevisiones(medicionId: number | null | undefined) {
    if (!medicionId) return
    const r = await fetch(`${API}/api/clinical/historico/mediciones/${medicionId}/revisiones`, { headers })
    if (!r.ok) return
    setRevisiones(await r.json())
  }

  return (
    <div className="p360">
      <div className="p360-head">
        <button type="button" className="p360-back" onClick={onBack}>← Buscar pacientes</button>
        <div>
          <p className="eyebrow">PACIENTE 360°</p>
          <h2>{titulo}</h2>
          <p className="p360-sub">
            Protocolo: {rotuloProtocolo(ficha.protocolo, catalogo)}
            {titulo !== ficha.participante ? ` · ${titulo}` : ''}
            {' · '}{ficha.participante}
          </p>
        </div>
        <ul className="p360-kpis">
          <li><span>Última visita</span><strong>{ficha.encabezado.ultima_visita || '—'}</strong></li>
          <li><span>Última medición</span><strong>{ficha.encabezado.ultima_medicion || '—'}</strong></li>
          <li><span>Sincronización</span><strong>{fechaHora(ficha.encabezado.ultima_sincronizacion)}</strong></li>
          <li><span>Cobertura</span><strong>{cob.completas}/{cob.visitas_total} completa · {cob.parciales} parcial</strong></li>
        </ul>
      </div>

      <div className="p360-selectores">
        {protocolos.length > 1 && (
          <label className="p360-select">Protocolo
            <select
              value={ficha.protocolo}
              onChange={e => onProtocolo(e.target.value)}
              aria-label="Protocolo del paciente"
            >
              {protocolos.map(p => <option key={p} value={p}>{p}</option>)}
            </select>
          </label>
        )}
        <label className="p360-select">Visitas
          <select
            value={visitaSel}
            onChange={e => setVisitaSel(e.target.value === 'todas' ? 'todas' : e.target.value)}
            aria-label="Visitas del paciente"
          >
            <option value="todas">Todas las visitas</option>
            {visitasOpts.map(v => (
              <option key={v.visita_id} value={v.visita_id}>{etiquetaVisitaOpcion(v)}</option>
            ))}
          </select>
        </label>
      </div>

      {visitaSel === 'todas' ? (
        <>
          <div className="p360-cards">
            {ficha.tarjetas.map(t => (
              <VariableCard key={t.id} tarjeta={t} activa={t.id === varId} onSelect={() => setVarId(t.id)} />
            ))}
          </div>

          <section className="p360-panel">
            <h3>{tarjetaActiva?.etiqueta || varId}</h3>
            <ChartPrincipal puntos={puntos} etiqueta={tarjetaActiva?.etiqueta || varId} />
          </section>

          {ficha.laboratorio && <LaboratorioSection lab={ficha.laboratorio} headers={headers} />}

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
        </>
      ) : (
        <>
          <DetalleVisita
            titulo={historicoVisita?.visita || visitaActiva?.visita || 'Visita'}
            fecha={historicoVisita?.fecha || visitaActiva?.fecha || null}
            captura={historicoVisita?.captura || (visitaActiva && 'captura' in visitaActiva ? visitaActiva.captura : '')}
            basal={Boolean(historicoVisita?.basal)}
            mediciones={historicoVisita?.mediciones || []}
            ocultar={eaVisita.length ? ['eventos_adversos'] : []}
            revisiones={revisiones}
            onVersiones={id => void verRevisiones(id)}
            onCerrarRevisiones={() => setRevisiones(null)}
          />

          <div className="p360-grid">
            <section className="p360-panel">
              <h3>Eventos adversos</h3>
              <ul className="p360-ea">
                {eaVisita.length === 0 && <li>Sin captura en esta visita</li>}
                {eaVisita.map(e => (
                  <li key={e.visita_id} data-ea={e.disponibilidad}>
                    <strong>{e.valor}</strong>
                  </li>
                ))}
              </ul>
            </section>
            <section className="p360-panel">
              <h3>Hallazgos</h3>
              <ul className="p360-hallazgos">
                {hallazgosVisita.length === 0 && <li className="p360-muted">Sin hallazgos en esta visita</li>}
                {hallazgosVisita.map((h, i) => (
                  <li key={`${h.regla || 'regla'}-${h.visita || i}-${i}`} data-tipo={h.tipo || ''}>
                    <strong>{h.regla || '—'}</strong>
                    {h.tipo ? ` · ${h.tipo}` : ''}
                    {h.certeza ? ` · ${h.certeza}` : ''}
                  </li>
                ))}
              </ul>
            </section>
            <section className="p360-panel">
              <h3>Laboratorio</h3>
              {!labVisita || labVisita.historico.length === 0 ? (
                <p className="p360-muted">Sin resultados de laboratorio en esta visita</p>
              ) : (
                <ul className="p360-ea">
                  {labVisita.historico.map(h => (
                    <li key={h.id}>
                      <strong>{(h.parametro_original && h.parametro_original !== h.parametro_codigo ? h.parametro_original : etiquetaVariable(h.parametro_codigo || h.parametro_original))}</strong>
                      {' · '}{h.valor}{h.unidad_original ? ` ${h.unidad_original}` : ''}
                      {h.resultado_en ? ` · ${fechaCorta(h.resultado_en)}` : ''}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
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
  const [protocoloSync, setProtocoloSync] = useState('')
  const [q, setQ] = useState('')
  const [buscado, setBuscado] = useState(false)
  const [catalogo, setCatalogo] = useState<ProtocoloCatalogo[]>([])
  const [pacientes, setPacientes] = useState<PacienteRow[]>([])
  const [ficha, setFicha] = useState<Ficha360 | null>(null)
  const [aviso, setAviso] = useState('')
  const [cargando, setCargando] = useState(false)
  const [sync, setSync] = useState<SyncEstado | null>(null)
  const [syncMsg, setSyncMsg] = useState('')
  const [syncAbierto, setSyncAbierto] = useState(false)
  const deepLinkHecho = useRef(false)

  const headers = { 'X-Usuario-Id': usuario }

  useEffect(() => {
    fetch(`${API}/api/clinical/sincronizacion/catalogo`, { headers })
      .then(r => r.ok ? r.json() : null)
      .then(data => setCatalogo(protocolosVisibles(data?.protocolos || [])))
      .catch(() => setCatalogo([]))
  }, [usuario])

  async function cargarListado(busqueda = q, protocolo = protocoloSync) {
    const texto = busqueda.trim()
    const proto = protocolo.trim()
    if (!texto && !proto) {
      setPacientes([])
      setBuscado(false)
      setAviso('')
      return
    }
    setCargando(true)
    setAviso('')
    setBuscado(true)
    const params = new URLSearchParams()
    if (texto) params.set('q', texto)
    if (proto) params.set('protocolo', proto)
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

  async function abrirPaciente(row: Pick<PacienteRow, 'participante' | 'protocolo'>) {
    setCargando(true)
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

  useEffect(() => {
    if (deepLinkHecho.current) return
    const proto = localStorage.getItem('studyflow-360-protocolo') || ''
    const part = localStorage.getItem('studyflow-360-participante') || ''
    if (!proto && !part) return
    deepLinkHecho.current = true
    setProtocoloSync(proto)
    setQ(part)
    localStorage.removeItem('studyflow-360-protocolo')
    localStorage.removeItem('studyflow-360-participante')
    if (part || proto) void cargarListado(part, proto)
    if (proto && part) void abrirPaciente({ protocolo: proto, participante: part })
  }, [usuario])

  async function refrescarSync() {
    const r = await fetch(`${API}/api/clinical/sincronizacion`, { headers })
    if (r.ok) setSync(await r.json())
  }

  useEffect(() => {
    void refrescarSync()
    const t = window.setInterval(() => { void refrescarSync() }, 5000)
    return () => window.clearInterval(t)
  }, [usuario])

  async function iniciarSync(alcance: 'paciente' | 'protocolo' | 'centro') {
    setSyncMsg('')
    const body: Record<string, string> = { alcance }
    if (alcance !== 'centro') body.protocolo = protocoloSync.trim() || ficha?.protocolo || ''
    if (alcance === 'paciente') body.participante = (ficha?.participante || q).trim()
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

  if (ficha) {
    return (
      <section className="estadisticas">
        <Paciente360View
          ficha={ficha}
          catalogo={catalogo}
          onBack={() => setFicha(null)}
          onProtocolo={proto => void abrirPaciente({ participante: ficha.participante, protocolo: proto })}
          headers={headers}
        />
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
      <p className="eyebrow">PACIENTE 360°</p>
      <h1>Paciente 360°</h1>
      <p className="p360-muted">Buscá un paciente del centro y abrí su ficha. La evolución completa o cada visita quedan en la misma ficha.</p>

      <div className="estadisticas-filtros p360-busqueda">
        <label className="p360-select">Protocolo
          <MenuProtocolos
            valor={protocoloSync}
            opciones={catalogo}
            onElegir={codigo => {
              setProtocoloSync(codigo)
              void cargarListado(q, codigo)
            }}
          />
        </label>
        <label className="p360-busqueda-campo">Buscar por nombre, apellido o ID
          <input
            value={q}
            placeholder="Nombre, apellido o ID"
            onChange={e => {
              setQ(e.target.value)
              if (!e.target.value.trim()) {
                setPacientes([])
                setBuscado(false)
              }
            }}
            onKeyDown={e => { if (e.key === 'Enter') void cargarListado(q) }}
            autoFocus
          />
        </label>
        <button type="button" onClick={() => void cargarListado(q, protocoloSync)} disabled={cargando || (!q.trim() && !protocoloSync.trim())}>
          {cargando ? 'Buscando…' : 'Buscar'}
        </button>
      </div>
      {aviso && <p className="sync-notice">{aviso}</p>}

      {!buscado && !cargando && (
        <p className="p360-muted">Elegí un protocolo descargado o escribí un nombre, apellido o ID.</p>
      )}

      {buscado && (
        <ul className="p360-resultados" aria-label="Resultados de búsqueda">
          {pacientes.length === 0 && !cargando && (
            <li className="p360-muted">
              Sin pacientes{q.trim() ? ` para «${q.trim()}»` : ''}{protocoloSync ? ` en ${rotuloProtocolo(protocoloSync, catalogo)}` : ''}.
            </li>
          )}
          {pacientes.map(p => {
            const titulo = tituloPaciente(p.nombre, p.participante)
            return (
              <li key={p.participante}>
                <button type="button" className="p360-resultado" onClick={() => void abrirPaciente(p)}>
                  <strong>{titulo}</strong>
                  <span>{rotuloProtocolo(p.protocolo, catalogo)} · {p.participante}</span>
                  {p.protocolos && p.protocolos.length > 1 ? (
                    <em>{p.protocolos.length} protocolos</em>
                  ) : null}
                </button>
              </li>
            )
          })}
        </ul>
      )}

      <details className="sync-panel p360-sync" open={syncAbierto} onToggle={e => setSyncAbierto((e.target as HTMLDetailsElement).open)}>
        <summary>
          <strong>Sincronización histórica</strong>
          <span className={`sync-ext ${s?.extension?.conectada ? 'is-on' : 'is-off'}`}>
            Extensión: {s?.extension?.conectada ? 'conectada' : 'sin heartbeat'}
          </span>
        </summary>
        <p className="p360-muted">
          Alpha solo lectura vía extensión. Sin sesión autorizada no se simula éxito.
          Última exitosa: {s?.ultima_exitosa_en?.slice(0, 19) || sync?.ultima_exitosa_en?.slice(0, 19) || '—'}.
        </p>
        <div className="estadisticas-filtros sync-actions">
          <label>Protocolo sync
            <MenuProtocolos
              valor={protocoloSync}
              opciones={catalogo}
              onElegir={codigo => {
                setProtocoloSync(codigo)
                void cargarListado(q, codigo)
              }}
            />
          </label>
          <button type="button" onClick={() => void iniciarSync('paciente')} disabled={syncActiva || !(protocoloSync.trim() && q.trim())}>
            Actualizar paciente
          </button>
          <button type="button" onClick={() => void iniciarSync('protocolo')} disabled={syncActiva || !protocoloSync.trim()}>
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
      </details>
    </section>
  )
}
