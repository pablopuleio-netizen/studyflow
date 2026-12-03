import { ROLES_DE_CENTRO, rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"

const codigoValido = /^[a-z0-9-]{2,40}$/

async function anotar(db, centroId, actorUid, accion) {
  const ref = db.collection(rutas.auditoria(centroId)).doc()
  await ref.create({ accion, actorUid, centroId, en: new Date().toISOString() })
  return ref.id
}

export function crearCentro(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { permiso: "centro.crear" })
    if (!acceso.permitido) return acceso
    if (!codigoValido.test(data?.centroId || "") || !data?.nombre) {
      return { permitido: false, motivo: "centro no válido" }
    }
    const ref = db.doc(rutas.centro(data.centroId))
    const actual = await ref.get()
    if (actual.exists) return { permitido: false, motivo: "el centro ya existe" }
    await ref.create({ nombre: data.nombre, activo: true, ficticio: true })
    if (data.administradorUid) {
      await db.doc(rutas.miembro(data.centroId, data.administradorUid)).create({
        centroId: data.centroId,
        roles: ["administrador"],
        activo: true,
        hasta: null,
      })
    }
    const auditoriaId = await anotar(db, data.centroId, auth.uid, "alta de centro")
    return { permitido: true, motivo: "creado", centroId: data.centroId, auditoriaId }
  }
}

export function asignarMembresia(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "centro.administrar" })
    if (!acceso.permitido) return acceso
    const rol = data?.rol
    if (!data?.uid || !ROLES_DE_CENTRO.includes(rol)) return { permitido: false, motivo: "rol no válido" }
    await db.doc(rutas.miembro(data.centroId, data.uid)).set({
      centroId: data.centroId,
      roles: [rol],
      activo: true,
      hasta: null,
    })
    const auditoriaId = await anotar(db, data.centroId, auth.uid, `membresía ${rol}`)
    return { permitido: true, motivo: "asignada", auditoriaId }
  }
}

export function solicitarAcceso(db) {
  return async (auth, data) => {
    if (!auth?.uid) return { permitido: false, motivo: "sin identidad" }
    if (!codigoValido.test(data?.centroId || "") || !ROLES_DE_CENTRO.includes(data?.rol)) {
      return { permitido: false, motivo: "solicitud no válida" }
    }
    const centro = await db.doc(rutas.centro(data.centroId)).get()
    if (!centro.exists) return { permitido: false, motivo: "el centro no existe" }
    const ref = db.doc(rutas.solicitud(data.centroId, auth.uid))
    const resultado = await db.runTransaction(async transaccion => {
      const previa = await transaccion.get(ref)
      if (previa.exists && previa.data().estado === "pendiente" && previa.data().centroId === data.centroId) {
        return { motivo: "reutilizada", solicitudId: ref.id }
      }
      if (previa.exists && previa.data().estado === "aprobada") {
        return { motivo: "ya resuelta", solicitudId: ref.id }
      }
      transaccion.set(ref, {
        centroId: data.centroId,
        uid: auth.uid,
        rol: data.rol,
        estado: "pendiente",
        creadaEn: new Date().toISOString(),
        resueltaEn: null,
      })
      return { motivo: "pendiente", solicitudId: ref.id }
    })
    return { permitido: true, ...resultado }
  }
}

export function resolverSolicitud(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "centro.administrar" })
    if (!acceso.permitido) return acceso
    if (data?.estado !== "aprobada" && data?.estado !== "rechazada") {
      return { permitido: false, motivo: "estado no válido" }
    }
    const ref = db.doc(rutas.solicitud(data.centroId, data.solicitudId))
    const solicitud = await ref.get()
    if (!solicitud.exists || solicitud.data().centroId !== data.centroId || solicitud.data().estado !== "pendiente") {
      return { permitido: false, motivo: "la solicitud no está pendiente" }
    }
    await ref.update({ estado: data.estado, resueltaEn: new Date().toISOString(), resueltoPor: auth.uid })
    await anotar(db, data.centroId, auth.uid, data.estado === "aprobada" ? "solicitud aprobada" : "solicitud rechazada")
    if (data.estado === "aprobada") {
      await asignarMembresia(db)(auth, { centroId: data.centroId, uid: solicitud.data().uid, rol: solicitud.data().rol })
    }
    return { permitido: true, motivo: data.estado }
  }
}
