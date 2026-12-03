import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { construirLista } from "./lista.js"
import { htmlJornada } from "./lista-html.js"

export function impresionConjunta(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "impresion.conjunta" })
    if (!acceso.permitido) return acceso
    const caratula = await db.doc(`${rutas.centro(data.centroId)}/caratulas/${data.citaId}`).get()
    const hojaId = encodeURIComponent(`${data.protocolo}|${data.participanteId}|${data.visita}`)
    const hoja = await db.doc(`${rutas.centro(data.centroId)}/hojas/${hojaId}`).get()
    if (!caratula.exists || caratula.data().centroId !== data.centroId) return { permitido: false, motivo: "no hay carátula de este centro" }
    if (!hoja.exists || hoja.data().centroId !== data.centroId) return { permitido: false, motivo: "no hay hoja de este centro" }
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "impresión conjunta",
      citaId: data.citaId,
      versionCaratula: caratula.data().version,
      versionHoja: hoja.data().version,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return {
      permitido: true,
      motivo: "documentos independientes",
      caratula: { version: caratula.data().version, estado: caratula.data().estado },
      hoja: { version: hoja.data().version, estado: hoja.data().estado },
    }
  }
}

function prepararJornada(db) {
  const construir = construirLista(db)
  return async (auth, data) => {
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(data?.centroId || "") || !/^\d{4}-\d{2}-\d{2}$/.test(data?.fecha || "")) {
      return { permitido: false, motivo: "faltan el centro o la fecha seleccionados" }
    }
    const lista = await construir(auth, { centroId: data.centroId, fecha: data.fecha, sinResolver: true })
    if (!lista.permitido) return lista
    if (lista.centroId !== data.centroId || lista.fecha !== data.fecha) return { permitido: false, motivo: "la jornada no corresponde al centro y la fecha seleccionados" }
    const ficha = await db.doc(rutas.centro(data.centroId)).get()
    return {
      permitido: true,
      ...lista,
      nombreCentro: ficha.data()?.nombre || data.centroId,
      filas: lista.filas.filter(fila => fila.centroId === data.centroId && fila.participanteId && fila.participanteId !== "ID sin informar"),
    }
  }
}

export function impresionJornada(db) {
  const preparar = prepararJornada(db)
  return async (auth, data) => {
    const lista = await preparar(auth, data)
    if (!lista.permitido) return lista
    return { permitido: true, motivo: "jornada", centroId: data.centroId, fecha: data.fecha, html: htmlJornada(lista) }
  }
}

export function impresionMedico(db) {
  const preparar = prepararJornada(db)
  return async (auth, data) => {
    const lista = await preparar(auth, data)
    if (!lista.permitido) return lista
    const medico = String(data?.medico || "").trim()
    if (!medico) return { permitido: false, motivo: "falta el médico seleccionado" }
    const filas = lista.filas.filter(fila => fila.medico === medico)
    if (!filas.length) return { permitido: false, motivo: "el médico no tiene visitas en el centro y la fecha seleccionados" }
    return {
      permitido: true,
      motivo: "jornada del médico",
      centroId: data.centroId,
      fecha: data.fecha,
      medico,
      html: htmlJornada({ ...lista, medico, filas }),
    }
  }
}
