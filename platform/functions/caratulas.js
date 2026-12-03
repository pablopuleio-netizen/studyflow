import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { leerVinculoVigente, resolverGuia } from "./guias.js"

const EMITIBLES = new Set(["Guía vinculada", "Alias confirmado"])

function clave(protocolo, visita) {
  const numero = String(visita || "").match(/\bV\d+\b/i)?.[0]?.toUpperCase() || visita
  return encodeURIComponent(`${protocolo}|${numero}`)
}

export function prepararCaratula(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "caratulas.preparar" })
    if (!acceso.permitido) return acceso
    const citaRef = db.doc(`${rutas.centro(data.centroId)}/agenda/${data.fecha}/citas/${data.citaId}`)
    const cita = await citaRef.get()
    if (!cita.exists || cita.data().centroId !== data.centroId) return { permitido: false, motivo: "la cita no está en la agenda" }
    const vinculoRef = db.doc(`${rutas.centro(data.centroId)}/vinculos/${clave(cita.data().protocolo, cita.data().visita)}`)
    let vinculo = await vinculoRef.get()
    if (!vinculo.exists || vinculo.data().estado !== "Alias confirmado") {
      const resuelto = await resolverGuia(db)(auth, { centroId: data.centroId, fecha: data.fecha, citaId: data.citaId })
      if (!resuelto.permitido) return resuelto
      vinculo = await vinculoRef.get()
    }
    const guia = await leerVinculoVigente(db, data.centroId, cita.data().protocolo, cita.data().visita) || {}
    const procedimientos = Array.isArray(guia.procedimientos) ? guia.procedimientos : []
    const alias = String(guia.alias || cita.data().visita || "")
    const visitaDeGuia = alias.match(/\bV\d+\b/i)?.[0]?.toUpperCase() || ""
    const visitaDeCita = String(cita.data().visita || "").match(/\bV\d+\b/i)?.[0]?.toUpperCase() || ""
    const emitible = EMITIBLES.has(guia.estado) && procedimientos.length > 0 && (!guia.alias || visitaDeGuia === visitaDeCita)
    const previa = await db.doc(`${rutas.centro(data.centroId)}/caratulas/${data.citaId}`).get()
    const version = (previa.exists ? previa.data().version || 0 : 0) + 1
    const caratula = {
      centroId: data.centroId,
      citaId: data.citaId,
      fecha: data.fecha,
      participanteId: cita.data().participanteId || "ID sin informar",
      protocolo: cita.data().protocolo,
      visita: cita.data().visita,
      medico: cita.data().medico || "Médico sin definir",
      estadoGuia: guia.estado || "Protocolo sin vincular",
      archivoId: guia.archivoId || "",
      seccionId: guia.seccionId || "",
      procedimientos: emitible ? procedimientos : [],
      emitible,
      estado: "borrador",
      version,
      versionGuia: guia.version || null,
    }
    await db.doc(`${rutas.centro(data.centroId)}/caratulas/${data.citaId}`).set(caratula)
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "preparación de carátula",
      citaId: data.citaId,
      estadoGuia: caratula.estadoGuia,
      version,
      versionGuia: caratula.versionGuia,
      archivoId: caratula.archivoId,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: emitible ? "preparada" : caratula.estadoGuia, caratula }
  }
}

export function emitirCaratula(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "caratulas.emitir" })
    if (!acceso.permitido) return acceso
    const ref = db.doc(`${rutas.centro(data.centroId)}/caratulas/${data.citaId}`)
    const actual = await ref.get()
    if (!actual.exists || actual.data().centroId !== data.centroId) return { permitido: false, motivo: "no hay carátula preparada" }
    if (!actual.data().emitible || !EMITIBLES.has(actual.data().estadoGuia) || !(actual.data().procedimientos || []).length) return { permitido: false, motivo: (actual.data().procedimientos || []).length ? actual.data().estadoGuia : "la guía no tiene procedimientos" }
    const guia = await leerVinculoVigente(db, data.centroId, actual.data().protocolo, actual.data().visita)
    const vinculo = clave(actual.data().protocolo, actual.data().visita)
    if (!guia || guia.version !== actual.data().versionGuia) return { permitido: false, motivo: "la carátula no usa la versión vigente de la guía" }
    await ref.set({ estado: "emitida", vinculo, versionGuia: guia.version }, { merge: true })
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "emisión de carátula",
      citaId: data.citaId,
      vinculo,
      version: actual.data().version,
      versionGuia: guia.version,
      archivoId: guia.archivoId,
      seccionId: guia.seccionId,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "emitida", caratula: { ...actual.data(), estado: "emitida" } }
  }
}
