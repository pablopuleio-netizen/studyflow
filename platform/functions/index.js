import { decidirAcceso, decidirAuditoria } from "./autorizacion.js"

export { api } from "./http.js"

async function miembro(db, centroId, uid) {
  const ficha = await db.doc(`centros/${centroId}/miembros/${uid}`).get()
  if (!ficha.exists) return null
  return { centroId, ...ficha.data() }
}

export function estadoAcceso(db, datosClinicosPermitidos = false) {
  return async (auth, data) => {
    const membresia = auth?.uid && data?.centroId ? await miembro(db, data.centroId, auth.uid) : null
    return decidirAcceso({
      auth,
      centroPedido: data?.centroId,
      membresia,
      permiso: data?.permiso,
      datosClinicosPermitidos,
    })
  }
}

export function registrarAuditoria(db) {
  return async (auth, data) => {
    const decision = decidirAuditoria(data?.operacionAuditoria || "create")
    if (!decision.permitido) return decision
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "auditoria.registrar" })
    if (!acceso.permitido) return acceso
    const ref = db.collection(`centros/${data.centroId}/auditoria`).doc()
    await ref.create({
      accion: data.accion,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "alta", id: ref.id }
  }
}

export function modificarAuditoria() {
  return async (_auth, data) => decidirAuditoria(data?.operacionAuditoria || data?.operacion || "update")
}
