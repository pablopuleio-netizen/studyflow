import React, { Component, useEffect, useState, type ErrorInfo, type ReactNode } from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './styles.css'

const piloto = import.meta.env.VITE_IDENTIDAD === 'sesion'

if (piloto) {
  const original = window.fetch.bind(window)
  window.fetch = (input, init) => {
    const headers = new Headers(init?.headers)
    headers.delete('X-Usuario-Id')
    headers.delete('X-Centro-Id')
    return original(input, { ...init, headers, credentials: 'include' })
  }
}

type RolOpcion = { codigo: string; nombre: string }

class BarreraError extends Component<{ children: ReactNode }, { fallo: string | null }> {
  state = { fallo: null as string | null }

  static getDerivedStateFromError(error: Error) {
    return { fallo: error?.message || 'Error de interfaz' }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('StudyFlow UI', error, info.componentStack)
  }

  render() {
    if (this.state.fallo) {
      return (
        <div className="auth-sheet clinical">
          <p className="eyebrow">STUDYFLOW · CEMEDIC</p>
          <h1>La pantalla se reinició</h1>
          <p className="auth-copy">Hubo un error al mostrar la agenda. Podés recargar sin perder la sesión.</p>
          <p className="auth-aviso">{this.state.fallo}</p>
          <button className="primary" type="button" onClick={() => window.location.assign('/')}>Recargar</button>
        </div>
      )
    }
    return this.props.children
  }
}

function rutaActual() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  if (path === '/login' || path === '/register') return path
  return '/'
}

function ir(path: string) {
  window.history.pushState({}, '', path)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

function Acceso({ modo }: { modo: 'login' | 'register' }) {
  const [cuenta, setCuenta] = useState('')
  const [clave, setClave] = useState('')
  const [nombre, setNombre] = useState('')
  const [rol, setRol] = useState('')
  const [roles, setRoles] = useState<RolOpcion[]>([])
  const [aviso, setAviso] = useState('')
  const [pendiente, setPendiente] = useState(false)
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    let cancelado = false
    fetch('/api/sesion/roles')
      .then(respuesta => respuesta.ok ? respuesta.json() : { roles: [] })
      .then(datos => {
        if (cancelado) return
        const lista: RolOpcion[] = Array.isArray(datos.roles) ? datos.roles : []
        setRoles(lista)
        if (lista.length && !rol) setRol(lista[0].codigo)
      })
      .catch(() => { if (!cancelado) setRoles([]) })
    return () => { cancelado = true }
  }, [])

  async function enviar(evento: React.FormEvent) {
    evento.preventDefault()
    setAviso('')
    if (!rol) {
      setAviso('Elegí un rol')
      return
    }
    setEnviando(true)
    try {
      const cuerpo = modo === 'register'
        ? { cuenta, clave, nombre, rol }
        : { cuenta, clave, rol }
      const url = modo === 'register' ? '/api/sesion/registro' : '/api/sesion'
      const respuesta = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cuerpo),
      })
      if (!respuesta.ok) {
        const detalle = await respuesta.json().catch(() => null)
        setAviso(typeof detalle?.detail === 'string' ? detalle.detail : modo === 'register' ? 'No se pudo crear la cuenta' : 'Cuenta, clave o rol incorrectos')
        return
      }
      if (modo === 'register') {
        const datos = await respuesta.json().catch(() => null)
        if (datos?.pendiente) {
          setPendiente(true)
          setAviso('Tu solicitud quedó pendiente. Un administrador debe aprobarla antes de que puedas ingresar.')
          return
        }
      }
      window.location.assign('/')
    } finally {
      setEnviando(false)
    }
  }

  if (pendiente) {
    return (
      <div className="auth-sheet clinical">
        <p className="eyebrow">STUDYFLOW · CEMEDIC</p>
        <h1>Solicitud enviada</h1>
        <p className="auth-copy">Tu cuenta todavía no está activa. Cuando el administrador la apruebe vas a poder ingresar con la misma cuenta y clave.</p>
        {aviso && <p className="auth-aviso">{aviso}</p>}
        <button className="primary" type="button" onClick={() => ir('/login')}>Ir al ingreso</button>
      </div>
    )
  }

  return (
    <form className="auth-sheet clinical" onSubmit={enviar}>
      <p className="eyebrow">STUDYFLOW · CEMEDIC</p>
      <h1>{modo === 'register' ? 'Crear cuenta' : 'Ingreso'}</h1>
      <p className="auth-copy">{modo === 'register' ? 'La clave se guarda cifrada. Un administrador debe aprobar la cuenta antes del primer ingreso.' : 'Ingresá con tu cuenta y el rol asignado.'}</p>
      {modo === 'register' && (
        <label>Nombre para mostrar
          <input aria-label="Nombre para mostrar" value={nombre} onChange={evento => setNombre(evento.target.value)} autoComplete="name" required />
        </label>
      )}
      <label>Cuenta
        <input aria-label="Cuenta" value={cuenta} onChange={evento => setCuenta(evento.target.value)} autoComplete="username" required />
      </label>
      <label>Clave
        <input aria-label="Clave" type="password" value={clave} onChange={evento => setClave(evento.target.value)} autoComplete={modo === 'register' ? 'new-password' : 'current-password'} required minLength={modo === 'register' ? 8 : 1} />
      </label>
      <label>Rol
        <select aria-label="Rol" value={rol} onChange={evento => setRol(evento.target.value)} required>
          {roles.length === 0 && <option value="">Sin roles cargados</option>}
          {roles.map(opcion => <option key={opcion.codigo} value={opcion.codigo}>{opcion.nombre}</option>)}
        </select>
      </label>
      {aviso && <p className="auth-aviso">{aviso}</p>}
      <button className="primary" type="submit" disabled={enviando || roles.length === 0}>{modo === 'register' ? 'Crear cuenta' : 'Entrar'}</button>
      {modo === 'login'
        ? <p className="auth-switch">¿No tenés cuenta? <button type="button" className="linkish" onClick={() => ir('/register')}>Registrate</button></p>
        : <p className="auth-switch">¿Ya tenés cuenta? <button type="button" className="linkish" onClick={() => ir('/login')}>Ingresá</button></p>}
    </form>
  )
}

function Puerta() {
  const [ruta, setRuta] = useState(rutaActual)
  const [lista, setLista] = useState<boolean | null>(null)

  useEffect(() => {
    const refrescar = () => setRuta(rutaActual())
    window.addEventListener('popstate', refrescar)
    return () => window.removeEventListener('popstate', refrescar)
  }, [])

  useEffect(() => {
    let cancelado = false
    const ac = new AbortController()
    const limite = window.setTimeout(() => ac.abort(), 8000)
    fetch('/api/sesion', { signal: ac.signal })
      .then(respuesta => respuesta.ok ? respuesta.json() : { autenticado: false })
      .then(datos => {
        if (cancelado) return
        const ok = Boolean(datos.autenticado)
        setLista(ok)
        if (ok && (ruta === '/login' || ruta === '/register')) {
          // App abre Mi cuenta si falta vincular Google (requiere_mi_cuenta_google).
          window.location.replace('/')
          return
        }
        if (!ok && ruta === '/') ir('/login')
      })
      .catch(() => {
        if (!cancelado) {
          setLista(false)
          if (ruta === '/') ir('/login')
        }
      })
      .finally(() => window.clearTimeout(limite))
    return () => { cancelado = true; ac.abort(); window.clearTimeout(limite) }
  }, [ruta])

  if (ruta === '/login') return <Acceso modo="login" />
  if (ruta === '/register') return <Acceso modo="register" />
  if (lista === null) return <p className="auth-sheet clinical">Comprobando sesión…</p>
  if (!lista) return <Acceso modo="login" />
  return <BarreraError><App /></BarreraError>
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>{piloto ? <Puerta /> : <BarreraError><App /></BarreraError>}</React.StrictMode>,
)
