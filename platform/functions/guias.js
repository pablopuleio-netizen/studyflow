import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { leerGuias } from "./fuentes/drive.js"

function coleccion(db, centroId) {
  return db.collection(`${rutas.centro(centroId)}/guias`)
}

function numero(visita) {
  return (visita || "").match(/\bV\d+\b/i)?.[0]?.toUpperCase() || ""
}

export function sincronizarGuias(db, fuente = leerGuias) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "guias.sincronizar" })
    if (!acceso.permitido) return acceso
    let lectura
    try {
      lectura = await fuente({ centroId: data.centroId })
    } catch {
      return { permitido: false, motivo: "Drive no está disponible y se conserva la última guía", conservada: true }
    }
    if (!lectura?.ok) return { permitido: false, motivo: lectura?.motivo || "Drive no disponible", conservada: true }
    const vistos = new Set()
    for (const documento of lectura.documentos) {
      if (!documento.archivoId || vistos.has(documento.archivoId)) continue
      vistos.add(documento.archivoId)
      await coleccion(db, data.centroId).doc(documento.archivoId).set({
        centroId: data.centroId,
        archivoId: documento.archivoId,
        codigo: documento.codigo,
        origen: lectura.origen,
        secciones: (documento.secciones || []).map(seccion => ({
          id: seccion.id,
          alias: seccion.alias,
          procedimientos: seccion.procedimientos || [],
        })),
      })
    }
    const auditoria = db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc()
    await auditoria.create({ accion: "sincronización de guías", guias: vistos.size, actorUid: auth.uid, centroId: data.centroId, en: new Date().toISOString() })
    return { permitido: true, motivo: "guías sincronizadas", guias: vistos.size }
  }
}

export function claveGuia(protocolo, visita) {
  const numero = String(visita || "").match(/\bV\d+\b/i)?.[0]?.toUpperCase() || visita || ""
  return encodeURIComponent(`${protocolo}|${numero}`)
}

export async function leerVinculoVigente(db, centroId, protocolo, visita) {
  const ref = db.doc(`${rutas.centro(centroId)}/vinculos/${claveGuia(protocolo, visita)}`)
  const documento = await ref.get()
  if (!documento.exists) return null
  const vigente = documento.data()
  if (!vigente.version) return vigente
  const version = await ref.collection("versiones").doc(String(vigente.version)).get()
  if (!version.exists) return vigente
  return {
    ...vigente,
    estado: version.data().estado,
    procedimientos: version.data().procedimientos || [],
    archivoId: version.data().archivoId || "",
    seccionId: version.data().seccionId || "",
    alias: version.data().alias || vigente.alias || "",
    version: version.data().version,
  }
}

export function resolverGuia(db) {
  return async (auth, data) => {
    const confirmar = Boolean(data?.seccionId)
    const permiso = confirmar ? "guias.confirmar" : "agenda.ver"
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso })
    if (!acceso.permitido) return acceso
    const cita = await db.doc(`${rutas.centro(data.centroId)}/agenda/${data.fecha}/citas/${data.citaId}`).get()
    if (!cita.exists || cita.data().centroId !== data.centroId) return { permitido: false, motivo: "la cita no está en la agenda" }
    const protocolo = cita.data().protocolo
    const visita = numero(cita.data().visita)
    const guias = await coleccion(db, data.centroId).get()
    const propias = guias.docs.map(documento => documento.data()).filter(guia => guia.centroId === data.centroId && guia.codigo === protocolo)
    const secciones = propias.flatMap(guia => (guia.secciones || []).filter(seccion => seccion.alias.toUpperCase() === visita).map(seccion => ({ ...seccion, archivoId: guia.archivoId })))
    const candidatos = secciones.map(seccion => ({ id: seccion.id, alias: seccion.alias, archivoId: seccion.archivoId, procedimientos: seccion.procedimientos || [] }))
    const clave = `${protocolo}|${visita}`
    const vinculo = db.doc(`${rutas.centro(data.centroId)}/vinculos/${encodeURIComponent(clave)}`)
    const previa = await vinculo.get()
    if (!confirmar && previa.exists) {
      const actual = previa.data()
      const validada = (actual.estado === "Alias confirmado" || actual.estado === "Guía vinculada") && (actual.procedimientos || []).length > 0
      const misma = secciones.find(seccion => seccion.id === actual.seccionId && seccion.archivoId === actual.archivoId && JSON.stringify(seccion.procedimientos || []) === JSON.stringify(actual.procedimientos || []))
      if (validada && misma) {
        return { permitido: true, motivo: actual.estado, estado: actual.estado, procedimientos: actual.procedimientos, candidatos, version: actual.version, participanteId: cita.data().participanteId, visita: cita.data().visita, archivoId: actual.archivoId, seccionId: actual.seccionId, alias: misma.alias }
      }
    }
    const contexto = { ...data, participanteId: cita.data().participanteId, visita: cita.data().visita }
    if (confirmar) {
      const elegida = secciones.find(seccion => seccion.id === data.seccionId && seccion.alias.toUpperCase() === visita)
      if (!elegida) return { permitido: false, motivo: "la sección no corresponde a la visita", participanteId: cita.data().participanteId, visita: cita.data().visita }
      return guardar(db, vinculo, contexto, auth, "Alias confirmado", elegida.procedimientos || [], candidatos, elegida)
    }
    if (propias.length === 0) return guardar(db, vinculo, contexto, auth, "Protocolo sin vincular", [])
    if (secciones.length === 0) return guardar(db, vinculo, contexto, auth, "Visita sin guía en Drive", [])
    if (secciones.length > 1) {
      return guardar(db, vinculo, contexto, auth, "Guía pendiente de validación", [], candidatos)
    }
    return guardar(db, vinculo, contexto, auth, "Guía vinculada", secciones[0].procedimientos || [], candidatos, secciones[0])
  }
}

async function guardar(db, ref, data, auth, estado, procedimientos, candidatos = [], elegida = null) {
  const previa = await ref.get()
  const igual = previa.exists && previa.data().estado === estado && previa.data().seccionId === (elegida?.id || "") && JSON.stringify(previa.data().procedimientos || []) === JSON.stringify(procedimientos)
  if (igual && previa.data().version) return { permitido: true, motivo: estado, estado, procedimientos, candidatos, version: previa.data().version, participanteId: data.participanteId || "", visita: data.visita || "", archivoId: elegida?.archivoId || previa.data().archivoId || "", seccionId: elegida?.id || previa.data().seccionId || "" }
  const version = (previa.exists ? previa.data().version || 0 : 0) + 1
  await ref.collection("versiones").doc(String(version)).create({
    version,
    estado,
    procedimientos,
    archivoId: elegida?.archivoId || "",
    seccionId: elegida?.id || "",
    alias: elegida?.alias || "",
    anterior: previa.exists ? previa.data().version || null : null,
    actorUid: auth.uid,
    en: new Date().toISOString(),
  })
  await ref.set({
    centroId: data.centroId,
    citaId: data.citaId,
    estado,
    procedimientos,
    candidatos,
    archivoId: elegida?.archivoId || "",
    seccionId: elegida?.id || "",
    alias: elegida?.alias || "",
    version,
  })
  const auditoria = db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc()
  await auditoria.create({ accion: "resolución de guía", estado, version, citaId: data.citaId, actorUid: auth.uid, centroId: data.centroId, en: new Date().toISOString() })
  return { permitido: true, motivo: estado, estado, procedimientos, candidatos, version, participanteId: data.participanteId || "", visita: data.visita || "", archivoId: elegida?.archivoId || "", seccionId: elegida?.id || "" }
}
