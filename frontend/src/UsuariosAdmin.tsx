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

export function UsuariosAdmin() {
  const [solicitudes, setSolicitudes] = useState<Solicitud[]>([])
  const [aviso, setAviso] = useState('')
  const [cargando, setCargando] = useState(true)
  const [accion, setAccion] = useState<number | null>(null)

  async function cargar() {
    setCargando(true)
    try {
      const respuesta = await fetch(`${API}/api/sesion/usuarios/pendientes`)
      if (respuesta.status === 403) {
        setAviso('Solo el administrador puede ver las solicitudes.')
        setSolicitudes([])
        return
      }
      if (!respuesta.ok) {
        setAviso('No se pudieron cargar las solicitudes.')
        setSolicitudes([])
        return
      }
      const datos = await respuesta.json()
      setSolicitudes(Array.isArray(datos.solicitudes) ? datos.solicitudes : [])
      setAviso('')
    } catch {
      setAviso('No se pudieron cargar las solicitudes.')
      setSolicitudes([])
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
                  <button
                    type="button"
                    className="primary"
                    disabled={accion === fila.usuario_id}
                    onClick={() => void resolver(fila.usuario_id, 'aprobar')}
                  >
                    Aprobar
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    disabled={accion === fila.usuario_id}
                    onClick={() => void resolver(fila.usuario_id, 'rechazar')}
                  >
                    Rechazar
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
