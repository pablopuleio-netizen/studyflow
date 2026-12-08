import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type Solicitud = {
  usuario_id: number
  cuenta: string
  nombre: string
  rol: string
  rol_nombre: string
  creado_en: string | null
  estado_cuenta: string
}

type UsuarioCorreo = {
  usuario_id: number
  cuenta: string
  nombre: string
  rol: string
  rol_nombre: string
  correo_institucional: string
  correo_institucional_confirmado: boolean
  cuenta_google_calendar: string
  estado_cuenta: string
}

export function UsuariosAdmin() {
  const [solicitudes, setSolicitudes] = useState<Solicitud[]>([])
  const [aprobados, setAprobados] = useState<UsuarioCorreo[]>([])
  const [correos, setCorreos] = useState<Record<number, string>>({})
  const [aviso, setAviso] = useState('')
  const [cargando, setCargando] = useState(true)
  const [accion, setAccion] = useState<number | null>(null)

  async function cargar() {
    setCargando(true)
    try {
      const [pend, lista] = await Promise.all([
        fetch(`${API}/api/sesion/usuarios/pendientes`),
        fetch(`${API}/api/sesion/usuarios/aprobados`),
      ])
      if (pend.status === 403 || lista.status === 403) {
        setAviso('Solo el administrador puede gestionar cuentas y correos institucionales.')
        setSolicitudes([])
        setAprobados([])
        return
      }
      if (!pend.ok || !lista.ok) {
        setAviso('No se pudieron cargar las solicitudes o los usuarios aprobados.')
        setSolicitudes([])
        setAprobados([])
        return
      }
      const datosPend = await pend.json()
      const datosLista = await lista.json()
      const usuarios: UsuarioCorreo[] = Array.isArray(datosLista.usuarios) ? datosLista.usuarios : []
      setSolicitudes(Array.isArray(datosPend.solicitudes) ? datosPend.solicitudes : [])
      setAprobados(usuarios)
      setCorreos(Object.fromEntries(usuarios.map(item => [item.usuario_id, item.correo_institucional || ''])))
      setAviso('')
    } catch {
      setAviso('No se pudieron cargar las solicitudes.')
      setSolicitudes([])
      setAprobados([])
    } finally {
      setCargando(false)
    }
  }

  useEffect(() => { void cargar() }, [])

  async function resolver(usuarioId: number, decision: 'aprobar' | 'rechazar') {
    setAccion(usuarioId)
    setAviso('')
    try {
      const respuesta = await fetch(`${API}/api/sesion/usuarios/${usuarioId}/${decision}`, { method: 'POST' })
      const cuerpo = await respuesta.json().catch(() => null)
      if (!respuesta.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : `No se pudo ${decision} la solicitud.`)
        return
      }
      setAviso(decision === 'aprobar' ? 'Cuenta aprobada. Ya puede ingresar.' : 'Solicitud rechazada.')
      await cargar()
    } finally {
      setAccion(null)
    }
  }

  async function confirmarCorreo(usuarioId: number) {
    setAccion(usuarioId)
    setAviso('')
    try {
      const respuesta = await fetch(`${API}/api/sesion/usuarios/${usuarioId}/correo-institucional`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ correo: (correos[usuarioId] || '').trim() }),
      })
      const cuerpo = await respuesta.json().catch(() => null)
      if (!respuesta.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo confirmar el correo institucional.')
        return
      }
      setAviso('Correo institucional confirmado. La persona ya puede conectar Google desde Mi cuenta.')
      await cargar()
    } finally {
      setAccion(null)
    }
  }

  function fechaVisible(valor: string | null) {
    if (!valor) return '—'
    const fecha = new Date(valor)
    if (Number.isNaN(fecha.getTime())) return valor
    return fecha.toLocaleString('es-AR')
  }

  return (
    <section className="clinical usuarios-admin">
      <p className="eyebrow">ADMINISTRACIÓN</p>
      <h1>Solicitudes de cuenta</h1>
      <p>Las cuentas nuevas quedan pendientes hasta que las apruebes o rechaces. Sin aprobación no pueden ingresar.</p>
      {aviso && <p className="auth-aviso">{aviso}</p>}
      {cargando ? <p>Cargando solicitudes…</p> : null}
      {!cargando && solicitudes.length === 0 ? <p className="empty">No hay solicitudes pendientes.</p> : null}
      {solicitudes.length > 0 && (
        <table className="sc-table">
          <thead>
            <tr>
              <th>Nombre</th>
              <th>Cuenta</th>
              <th>Rol pedido</th>
              <th>Solicitado</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {solicitudes.map(fila => (
              <tr key={fila.usuario_id}>
                <td>{fila.nombre}</td>
                <td>{fila.cuenta}</td>
                <td>{fila.rol_nombre || fila.rol}</td>
                <td>{fechaVisible(fila.creado_en)}</td>
                <td>
                  <button type="button" className="primary" disabled={accion === fila.usuario_id} onClick={() => void resolver(fila.usuario_id, 'aprobar')}>Aprobar</button>
                  <button type="button" className="secondary" disabled={accion === fila.usuario_id} onClick={() => void resolver(fila.usuario_id, 'rechazar')}>Rechazar</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Correo institucional · usuarios aprobados</h2>
      <p>
        Confirmá el correo Google institucional de cada persona activa. Sin esa confirmación no pueden usar
        «Conectar cuenta Google» en Mi cuenta. Drive y Screening siguen en solo lectura.
      </p>
      {!cargando && aprobados.length === 0 ? <p className="empty">No hay usuarios activos en este centro.</p> : null}
      {aprobados.length > 0 && (
        <table className="sc-table">
          <thead>
            <tr>
              <th>Nombre</th>
              <th>Cuenta</th>
              <th>Rol</th>
              <th>Correo institucional</th>
              <th>Estado</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {aprobados.map(fila => (
              <tr key={fila.usuario_id}>
                <td>{fila.nombre}</td>
                <td>{fila.cuenta}</td>
                <td>{fila.rol_nombre || fila.rol}</td>
                <td>
                  <input
                    type="email"
                    aria-label={`Correo institucional de ${fila.nombre}`}
                    value={correos[fila.usuario_id] ?? ''}
                    onChange={evento => setCorreos(actual => ({ ...actual, [fila.usuario_id]: evento.target.value }))}
                    placeholder="nombre@cemedic.example"
                  />
                </td>
                <td>
                  {fila.correo_institucional_confirmado
                    ? `Confirmado${fila.cuenta_google_calendar ? ` · Google ${fila.cuenta_google_calendar}` : ''}`
                    : 'Pendiente'}
                </td>
                <td>
                  <button
                    type="button"
                    className="primary"
                    disabled={accion === fila.usuario_id || !(correos[fila.usuario_id] || '').trim()}
                    onClick={() => void confirmarCorreo(fila.usuario_id)}
                  >
                    Confirmar correo
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
