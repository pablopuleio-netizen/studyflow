import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { leerPlanilla } from "./fuentes/screening.js"

function filas(db, centroId) {
  return db.collection(`${rutas.centro(centroId)}/screening-filas`)
}

function resolucion(db, centroId, protocolo, participanteId) {
  return db.doc(`${rutas.centro(centroId)}/screening-resoluciones/${encodeURIComponent(`${protocolo}|${participanteId}`)}`)
}

function personales(fila) {
  return { telefono: fila.telefono || "", domicilio: fila.domicilio || "", nacimiento: fila.nacimiento || "" }
}

export function sincronizarScreening(db, fuente = leerPlanilla) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "screening.sincronizar" })
    if (!acceso.permitido) return acceso
    let lectura
    try { lectura = await fuente({ centroId: data.centroId }) } catch {
      return { permitido: false, motivo: "Screening no está disponible y se conserva la última copia", conservada: true }
    }
    if (!lectura?.ok) return { permitido: false, motivo: lectura?.motivo || "Screening no disponible", conservada: true }
    const vigentes = new Set()
    for (const fila of lectura.filas) {
      vigentes.add(fila.id)
      await filas(db, data.centroId).doc(fila.id).set({ centroId: data.centroId, ...fila })
    }
    const anteriores = await filas(db, data.centroId).get()
    for (const documento of anteriores.docs) {
      if (!vigentes.has(documento.id)) await documento.ref.delete()
    }
    await db.doc(`${rutas.centro(data.centroId)}/conexiones/screening`).set({
      centroId: data.centroId,
      planilla: lectura.planilla,
      origen: lectura.origen,
    })
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "sincronización de screening",
      filas: vigentes.size,
      planilla: lectura.planilla,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "screening sincronizado", filas: vigentes.size }
  }
}

export function cruzarScreening(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "lista.ver" })
    if (!acceso.permitido) return acceso
    const identidad = (await estadoAcceso(db)(auth, { centroId: data.centroId, permiso: "identidad.ver" })).permitido
    const todas = await filas(db, data.centroId).where("protocolo", "==", data.protocolo).where("participanteId", "==", data.participanteId).get()
    const coinciden = todas.docs.map(documento => documento.data()).filter(fila => fila.centroId === data.centroId)
    const manual = await resolucion(db, data.centroId, data.protocolo, data.participanteId).get()
    if (manual.exists && manual.data().centroId === data.centroId) {
      const elegida = coinciden.find(fila => fila.id === manual.data().filaId)
      if (elegida && !elegida.revision) {
        return { permitido: true, motivo: "coincidencia única", estado: "coincidencia única", ...(identidad ? personales(elegida) : {}) }
      }
    }
    if (coinciden.length === 0) return { permitido: true, motivo: "sin coincidencia", estado: "sin coincidencia" }
    if (coinciden.length > 1) return { permitido: true, motivo: "coincidencia ambigua", estado: "coincidencia ambigua" }
    if (coinciden[0].revision) return { permitido: true, motivo: "registro pendiente de revisión", estado: "registro pendiente de revisión" }
    return { permitido: true, motivo: "coincidencia única", estado: "coincidencia única", ...(identidad ? personales(coinciden[0]) : {}) }
  }
}

export function resolverScreening(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "screening.resolver" })
    if (!acceso.permitido) return acceso
    const fila = await filas(db, data.centroId).doc(data.filaId).get()
    if (!fila.exists || fila.data().centroId !== data.centroId || fila.data().protocolo !== data.protocolo || fila.data().participanteId !== data.participanteId) {
      return { permitido: false, motivo: "la fila no pertenece a este cruce" }
    }
    await resolucion(db, data.centroId, data.protocolo, data.participanteId).set({
      centroId: data.centroId,
      protocolo: data.protocolo,
      participanteId: data.participanteId,
      filaId: data.filaId,
    })
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "resolución de screening",
      protocolo: data.protocolo,
      participanteId: data.participanteId,
      filaId: data.filaId,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "resuelta" }
  }
}
