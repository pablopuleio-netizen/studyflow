import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"

const PASOS_BASE = ["laboratorio", "ecg", "consulta", "regreso", "iwrs", "aplicada", "dispensada"]

function visita(db, centroId, fecha, citaId) {
  return db.doc(`${rutas.centro(centroId)}/recepcion/${fecha}/visitas/${citaId}`)
}

async function pasosDe(db, centroId, protocolo) {
  const config = await db.doc(`${rutas.centro(centroId)}/configuracion/circuito`).get()
  const datos = config.exists ? config.data() : {}
  return datos.porProtocolo?.[protocolo] || datos.pasos || PASOS_BASE
}

function avance(datos, pasos) {
  if (!datos?.llegada) return "sin llegada"
  const hechos = datos.pasos || {}
  return pasos.every(paso => hechos[paso] === "hecho") ? "completada" : "en curso"
}

export function configurarCircuito(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "centro.administrar" })
    if (!acceso.permitido) return acceso
    const ref = db.doc(`${rutas.centro(data.centroId)}/configuracion/circuito`)
    const previa = await ref.get()
    const porProtocolo = { ...(previa.exists ? previa.data().porProtocolo : {}) }
    if (data.protocolo) porProtocolo[data.protocolo] = data.pasos
    await ref.set({ centroId: data.centroId, pasos: data.pasos || PASOS_BASE, porProtocolo })
    return { permitido: true, motivo: "circuito configurado" }
  }
}

export function registrarLlegada(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "recepcion.registrar" })
    if (!acceso.permitido) return acceso
    const cita = await db.doc(`${rutas.centro(data.centroId)}/agenda/${data.fecha}/citas/${data.citaId}`).get()
    if (!cita.exists || cita.data().centroId !== data.centroId) return { permitido: false, motivo: "la cita no está en la agenda" }
    const ref = visita(db, data.centroId, data.fecha, data.citaId)
    const previa = await ref.get()
    if (previa.exists && previa.data().llegada) return { permitido: true, motivo: "reutilizada", estado: previa.data().estado }
    const pasos = await pasosDe(db, data.centroId, cita.data().protocolo)
    const registro = {
      centroId: data.centroId,
      citaId: data.citaId,
      protocolo: cita.data().protocolo,
      participanteId: cita.data().participanteId,
      visita: cita.data().visita,
      llegada: true,
      llegadaEn: new Date().toISOString(),
      pasos: previa.exists ? previa.data().pasos || {} : {},
    }
    registro.estado = avance(registro, pasos)
    await ref.set(registro)
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "llegada", citaId: data.citaId, actorUid: auth.uid, centroId: data.centroId, en: registro.llegadaEn,
    })
    return { permitido: true, motivo: "llegada registrada", estado: registro.estado }
  }
}

export function registrarPaso(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "pasos.registrar" })
    if (!acceso.permitido) return acceso
    const cita = await db.doc(`${rutas.centro(data.centroId)}/agenda/${data.fecha}/citas/${data.citaId}`).get()
    if (!cita.exists) return { permitido: false, motivo: "la cita no está en la agenda" }
    const habilitados = await pasosDe(db, data.centroId, cita.data().protocolo)
    if (!habilitados.includes(data.paso) || !["hecho", "pendiente"].includes(data.estadoPaso)) {
      return { permitido: false, motivo: "el paso no está configurado para este protocolo" }
    }
    const ref = visita(db, data.centroId, data.fecha, data.citaId)
    const previa = await ref.get()
    const pasos = { ...(previa.exists ? previa.data().pasos : {}) }
    if (pasos[data.paso] === data.estadoPaso) return { permitido: true, motivo: "reutilizada" }
    pasos[data.paso] = data.estadoPaso
    const registro = {
      centroId: data.centroId,
      citaId: data.citaId,
      protocolo: cita.data().protocolo,
      participanteId: cita.data().participanteId,
      visita: cita.data().visita,
      llegada: previa.exists ? previa.data().llegada === true : false,
      pasos,
      estado: avance({ llegada: previa.exists ? previa.data().llegada : false, pasos }, habilitados),
    }
    await ref.set(registro, { merge: true })
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "paso", paso: data.paso, estadoPaso: data.estadoPaso, citaId: data.citaId, actorUid: auth.uid, centroId: data.centroId, en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "paso registrado", estado: registro.estado }
  }
}

export function consultarRecepcion(db) {
  return async (auth, data) => {
    const ver = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "recepcion.ver" })
    const operar = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "recepcion.registrar" })
    if (!ver.permitido && !operar.permitido) return ver
    const filas = await db.collection(`${rutas.centro(data.centroId)}/recepcion/${data.fecha}/visitas`).get()
    return {
      permitido: true,
      motivo: "recepción",
      visitas: filas.docs.map(documento => documento.data()).filter(fila => fila.centroId === data.centroId).map(fila => ({
        citaId: fila.citaId, estado: fila.estado, llegada: fila.llegada === true, pasos: fila.pasos || {},
      })),
    }
  }
}
