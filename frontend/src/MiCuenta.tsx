import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

type EscrituraCalendar = {
  estado?: string
  habilitada?: boolean
  mensaje?: string | null
  cuenta_google?: string
}

type EstadoGoogle = {
  estado?: string
  conectado?: boolean
  cuenta_google?: string
  correo_institucional?: string
  correo_confirmado?: boolean
  puede_conectar?: boolean
  mensaje?: string | null
  mensaje_bloqueo?: string | null
  scopes_lectura?: string[]
  es_sc?: boolean
  roles?: string[]
  escritura_calendar?: EscrituraCalendar | null
  drive_readonly?: boolean
  screening_readonly?: boolean
}

function etiqueta(estado?: string) {
  if (estado === 'conectado') return 'Conectado'
  if (estado === 'requiere_reconexion') return 'Requiere reconexión'
  return 'Sin conectar'
}

export function MiCuenta({ forzar = false }: { forzar?: boolean }) {
  const [estado, setEstado] = useState<EstadoGoogle | null>(null)
  const [aviso, setAviso] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function cargar() {
    try {
      const respuesta = await fetch(`${API}/api/cuenta/google`)
      const cuerpo = await respuesta.json().catch(() => ({}))
      if (!respuesta.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo cargar Mi cuenta')
        setEstado(null)
        return
      }
      setEstado(cuerpo as EstadoGoogle)
      if (cuerpo.mensaje_bloqueo) setAviso(cuerpo.mensaje_bloqueo)
      else if (cuerpo.mensaje) setAviso(cuerpo.mensaje)
      else setAviso('')
    } catch {
      setAviso('No se pudo cargar Mi cuenta')
      setEstado(null)
    }
  }

  useEffect(() => {
    void cargar()
    function alVolver(evento: MessageEvent) {
      if (evento?.data?.type === 'studyflow-google-oauth') void cargar()
    }
    function alFoco() { void cargar() }
    window.addEventListener('message', alVolver)
    window.addEventListener('focus', alFoco)
    return () => {
      window.removeEventListener('message', alVolver)
      window.removeEventListener('focus', alFoco)
    }
  }, [])

  async function conectar() {
    setOcupado(true)
    setAviso('Abriendo Google…')
    try {
      const respuesta = await fetch(`${API}/api/cuenta/google/conectar`, { method: 'POST' })
      const cuerpo = await respuesta.json().catch(() => ({}))
      if (!respuesta.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo iniciar la conexión')
        return
      }
      if (typeof cuerpo.url === 'string' && cuerpo.url) {
        window.open(cuerpo.url, '_blank', 'noopener,noreferrer')
        setAviso(
          cuerpo.mensaje
            || (cuerpo.correo_institucional
              ? `Se abrió Google para ${cuerpo.correo_institucional}. Si aparece tu Gmail personal, cambiá a esa cuenta institucional.`
              : 'Se abrió Google. Completá el ingreso con tu cuenta institucional confirmada.'),
        )
      }
    } catch {
      setAviso('No se pudo iniciar la conexión')
    } finally {
      setOcupado(false)
    }
  }

  async function desconectar() {
    if (!window.confirm('¿Desconectar tu cuenta Google? Se borra el token en el servidor.')) return
    setOcupado(true)
    try {
      const respuesta = await fetch(`${API}/api/cuenta/google/desconectar`, { method: 'POST' })
      const cuerpo = await respuesta.json().catch(() => ({}))
      if (!respuesta.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo desconectar')
        return
      }
      setAviso(cuerpo.mensaje || 'Desconectado')
      await cargar()
    } catch {
      setAviso('No se pudo desconectar')
    } finally {
      setOcupado(false)
    }
  }

  async function habilitarEscritura() {
    setOcupado(true)
    setAviso('Abriendo Google para Agendar/Reprogramar…')
    try {
      const respuesta = await fetch(`${API}/api/cuenta/google/habilitar-escritura-calendar`, { method: 'POST' })
      const cuerpo = await respuesta.json().catch(() => ({}))
      if (!respuesta.ok) {
        setAviso(typeof cuerpo?.detail === 'string' ? cuerpo.detail : 'No se pudo habilitar la escritura')
        return
      }
      if (typeof cuerpo.url === 'string' && cuerpo.url) {
        window.open(cuerpo.url, '_blank', 'noopener,noreferrer')
        setAviso(cuerpo.mensaje || 'Se abrió Google para conceder escritura de Calendar.')
      }
    } catch {
      setAviso('No se pudo habilitar la escritura')
    } finally {
      setOcupado(false)
    }
  }

  const correo = estado?.cuenta_google || estado?.correo_institucional || ''
  const escritura = estado?.escritura_calendar

  return (
    <section className="clinical mi-cuenta">
      <p className="eyebrow">MI CUENTA</p>
      <h1>Conectar cuenta Google</h1>
      {forzar && !estado?.conectado ? (
        <p className="auth-aviso">Antes de continuar, vinculá tu cuenta Google institucional.</p>
      ) : null}
      <p>
        StudyFlow mantiene el ingreso local y la aprobación del administrador. La autenticación en Google usa el método
        que tenga configurado tu cuenta. El vínculo y el token quedan en el servidor, por usuario.
      </p>
      <p>Drive y Screening se piden en solo lectura. La importación central de Agenda del centro es una integración aparte.</p>

      {!estado?.correo_confirmado && (
        <p className="auth-aviso">El administrador debe confirmar tu correo institucional antes de conectar Google.</p>
      )}

      {estado && (
        <>
          <p className={`calendar-oauth-estado estado-${estado.estado || 'sin_conectar'}`}>
            <strong>{etiqueta(estado.estado)}</strong>
            {correo ? <> · {correo}</> : null}
          </p>
          {estado.roles?.length ? <p>Roles: {estado.roles.join(', ')}</p> : null}
          <p className="calendar-oauth-acciones">
            {estado.estado === 'conectado' ? (
              <>
                <button type="button" className="secondary" disabled={ocupado} onClick={() => void conectar()}>Reconectar</button>
                <button type="button" className="secondary" disabled={ocupado} onClick={() => void desconectar()}>Desconectar</button>
              </>
            ) : (
              <button
                type="button"
                className="primary"
                disabled={ocupado || !estado.puede_conectar}
                onClick={() => void conectar()}
              >
                {estado.estado === 'requiere_reconexion' ? 'Reconectar cuenta Google' : 'Conectar cuenta Google'}
              </button>
            )}
          </p>
        </>
      )}

      {estado?.es_sc && estado.conectado && (
        <section className="audit-sheet calendar-oauth-panel">
          <h2>Agendar y Reprogramar</h2>
          <p>
            Solo Study Coordinators. Se pide escritura de Calendar con tu token. Si en ese calendario solo tenés lectura,
            al intentar agendar vas a recibir un aviso claro.
          </p>
          <p className={`calendar-oauth-estado estado-${escritura?.habilitada ? 'conectado' : 'sin_conectar'}`}>
            <strong>{escritura?.habilitada ? 'Escritura habilitada' : 'Escritura no habilitada'}</strong>
          </p>
          <p className="calendar-oauth-acciones">
            <button type="button" className="primary" disabled={ocupado} onClick={() => void habilitarEscritura()}>
              {escritura?.habilitada ? 'Reautorizar escritura Calendar' : 'Habilitar Agendar y Reprogramar'}
            </button>
          </p>
        </section>
      )}

      {aviso && <p className="auth-aviso">{aviso}</p>}
    </section>
  )
}
