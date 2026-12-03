import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"

const REMIS = new Set(["si", "no", "no_informado"])
const CAMPOS = ["telefono", "domicilio", "remis", "modalidad", "observaciones", "contacto", "tipo", "screening", "nacimiento", "preparacion"]

function logistica(db, centroId, fecha) {
  return db.collection(`${rutas.centro(centroId)}/operacion/${fecha}/logistica`)
}

function citaAgenda(db, centroId, fecha, citaId) {
  return db.doc(`${rutas.centro(centroId)}/agenda/${fecha}/citas/${citaId}`)
}

/** Teléfono, domicilio y nacimiento solo salen con identidad.ver. El remís es operativo. */
function visible(cita, logística, identidad) {
  return {
    citaId: cita.id,
    centroId: cita.centroId,
    protocolo: cita.protocolo,
    visita: cita.visita,
    medico: cita.medico,
    modalidadCalendario: cita.modalidad,
    participante: cita.participante,
    remis: logística.remis || "no_informado",
    modalidad: logística.modalidad || "",
    observaciones: logística.observaciones || "",
    contacto: logística.contacto || "No informado",
    tipo: logística.tipo || "",
    screening: logística.screening || "",
    ...(identidad ? { telefono: logística.telefono || "", domicilio: logística.domicilio || "", nacimiento: logística.nacimiento || "" } : {}),
  }
}

export function listarCoordinacion(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "agenda.ver" })
    if (!acceso.permitido) return acceso
    const identidad = (await estadoAcceso(db)(auth, { centroId: data.centroId, permiso: "identidad.ver" })).permitido
    const citas = await db.collection(`${rutas.centro(data.centroId)}/agenda/${data.fecha}/citas`).get()
    const guardadas = await logistica(db, data.centroId, data.fecha).get()
    const porCita = new Map(guardadas.docs.map(documento => [documento.id, documento.data()]))
    return {
      permitido: true,
      motivo: "coordinación",
      filas: citas.docs.map(documento => visible({ id: documento.id, ...documento.data() }, porCita.get(documento.id) || {}, identidad)),
    }
  }
}

export function actualizarCoordinacion(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "coordinacion.actualizar" })
    if (!acceso.permitido) return acceso
    const cita = await citaAgenda(db, data.centroId, data.fecha, data.citaId).get()
    if (!cita.exists || cita.data().centroId !== data.centroId) return { permitido: false, motivo: "la cita no está en la agenda" }
    const cambios = {}
    for (const campo of CAMPOS) {
      if (data[campo] === undefined) continue
      if (campo === "remis" && !REMIS.has(data.remis)) return { permitido: false, motivo: "remís no válido" }
      cambios[campo] = String(data[campo])
    }
    if (Object.keys(cambios).length === 0) return { permitido: false, motivo: "no hay cambios de logística" }
    const ref = logistica(db, data.centroId, data.fecha).doc(data.citaId)
    await ref.set({ centroId: data.centroId, citaId: data.citaId, ...cambios }, { merge: true })
    const antes = cita.data()
    await cita.ref.set(antes)
    const auditoria = db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc()
    await auditoria.create({
      accion: "actualización de logística",
      campos: Object.keys(cambios),
      citaId: data.citaId,
      fecha: data.fecha,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "actualizada", campos: Object.keys(cambios) }
  }
}
