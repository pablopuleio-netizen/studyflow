import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { adaptadorFicticio } from "./fuentes/alpha.js"

const COMPARABLES = ["consentimientoInicio", "consentimientoFin", "ta1Hora", "ta3Hora", "altura", "peso", "ecgHora", "laboratorioHora"]

function idCola(datos) {
  return encodeURIComponent(`${datos.protocolo}|${datos.participanteId}|${datos.visitaOrigen}`)
}

function discrepancias(lectura, hoja) {
  if (!hoja) return []
  const salida = []
  for (const campo of COMPARABLES) {
    const enAlpha = lectura[campo] || ""
    const enHoja = hoja[campo] || ""
    if (!enAlpha && enHoja) salida.push({ campo, tipo: "faltante" })
    else if (enAlpha && enHoja && enAlpha !== enHoja) salida.push({ campo, tipo: "inconsistente" })
  }
  return salida
}

export function encolarAlpha(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "alpha.encolar" })
    if (!acceso.permitido) return acceso
    if (!data?.protocolo || !data?.participanteId || !data?.visita || !data?.visitaOrigen) {
      return { permitido: false, motivo: "faltan protocolo, participante o visita" }
    }
    const ref = db.doc(`${rutas.centro(data.centroId)}/cola/${idCola(data)}`)
    const previa = await ref.get()
    if (previa.exists && ["pendiente", "en_curso", "lista"].includes(previa.data().estado)) {
      return { permitido: true, motivo: "reutilizada", estado: previa.data().estado }
    }
    await ref.set({
      centroId: data.centroId,
      protocolo: data.protocolo,
      participanteId: data.participanteId,
      visita: data.visita,
      visitaOrigen: data.visitaOrigen,
      estado: "pendiente",
      reintentos: previa.exists ? previa.data().reintentos || 0 : 0,
      ultimoError: "",
      bloqueoHasta: null,
    })
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "encolado de alpha",
      protocolo: data.protocolo,
      visita: data.visita,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "encolada" }
  }
}

export function importarAlpha(db, adaptador = adaptadorFicticio()) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "alpha.importar" })
    if (!acceso.permitido) return acceso
    if (adaptador.soloLectura !== true || typeof adaptador.escribir === "function") {
      return { permitido: false, motivo: "el adaptador no es de solo lectura" }
    }
    const ref = db.doc(`${rutas.centro(data.centroId)}/cola/${idCola(data)}`)
    const ahora = Date.now()
    const tomada = await db.runTransaction(async transaccion => {
      const fila = await transaccion.get(ref)
      if (!fila.exists || fila.data().centroId !== data.centroId) return { ok: false, motivo: "la visita no está en la cola" }
      const datos = fila.data()
      if (datos.estado === "lista") return { ok: false, motivo: "ya importada" }
      if (datos.estado === "en_curso" && datos.bloqueoHasta && Date.parse(datos.bloqueoHasta) > ahora) return { ok: false, motivo: "en curso" }
      transaccion.set(ref, { estado: "en_curso", bloqueoHasta: new Date(ahora + 120000).toISOString(), ultimoError: "" }, { merge: true })
      return { ok: true, reintentos: datos.reintentos || 0 }
    })
    if (!tomada.ok) return { permitido: tomada.motivo === "ya importada", motivo: tomada.motivo }
    let lectura
    try {
      lectura = await adaptador.leer({ centroId: data.centroId, protocolo: data.protocolo, participanteId: data.participanteId, visita: data.visita })
    } catch (error) {
      await ref.set({ estado: "error", reintentos: tomada.reintentos + 1, ultimoError: "conexion", bloqueoHasta: null }, { merge: true })
      return { permitido: false, motivo: "error de conexión", reintentos: tomada.reintentos + 1 }
    }
    if (!lectura?.vinculable) {
      await ref.set({ estado: "no_vinculable", ultimoError: "", bloqueoHasta: null }, { merge: true })
      return { permitido: true, motivo: "no vinculable", discrepancias: [] }
    }
    const hoja = await db.doc(`${rutas.centro(data.centroId)}/hojas/${encodeURIComponent(`${data.protocolo}|${data.participanteId}|${data.visita}`)}`).get()
    const diferencias = discrepancias(lectura.lectura, hoja.exists ? hoja.data() : null)
    const capturaId = `${data.centroId}|${data.visitaOrigen}`
    await db.doc(`${rutas.centro(data.centroId)}/extracciones/${encodeURIComponent(capturaId)}`).set({
      centroId: data.centroId,
      protocolo: data.protocolo,
      participanteId: data.participanteId,
      visita: data.visita,
      origen: lectura.lectura.origen,
      formularios: lectura.lectura.formularios,
      evolucionPresente: lectura.lectura.evolucionPresente === true,
      campos: COMPARABLES.filter(campo => lectura.lectura[campo]),
      discrepancias: diferencias,
      en: new Date().toISOString(),
    })
    await ref.set({ estado: "lista", ultimoError: "", reintentos: tomada.reintentos, bloqueoHasta: null }, { merge: true })
    await db.doc(`${rutas.centro(data.centroId)}/conexiones/alpha`).set({ centroId: data.centroId, origen: "alpha-ficticio", secreto: `centros/${data.centroId}/alpha` }, { merge: true })
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "importación de alpha",
      protocolo: data.protocolo,
      visita: data.visita,
      origen: lectura.lectura.origen,
      discrepancias: diferencias.length,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "importada", discrepancias: diferencias, campos: COMPARABLES.filter(campo => lectura.lectura[campo]) }
  }
}
