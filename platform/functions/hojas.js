import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"

const HORA = /^\d{2}:\d{2}$/
const ECG = ["Normal", "Anormal NO clínicamente significativo", "No evaluable", "Anormal clínicamente significativo"]
const SINO = ["Sí", "No", ""]

function idHoja(datos) {
  return encodeURIComponent(`${datos.protocolo}|${datos.participanteId}|${datos.visita}`)
}

function horaValida(valor, etiqueta) {
  if (valor === undefined || valor === "") return ""
  if (!HORA.test(valor)) return `${etiqueta} debe ser HH:MM`
  return ""
}

export function guardarHoja(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "hojas.guardar" })
    if (!acceso.permitido) return acceso
    if (!data?.protocolo || !data?.participanteId || !data?.visita) return { permitido: false, motivo: "faltan protocolo, participante o visita" }
    const errores = [
      horaValida(data.consentimientoInicio, "inicio del consentimiento"),
      horaValida(data.consentimientoFin, "fin del consentimiento"),
      horaValida(data.ta1Hora, "primera toma"),
      horaValida(data.ta3Hora, "tercera toma"),
      horaValida(data.ecgHora, "ECG"),
      horaValida(data.laboratorioHora, "recolección"),
    ].filter(Boolean)
    if (data.ta2Hora) errores.push("la segunda toma no lleva horario")
    if (data.ecgOpcion && !ECG.includes(data.ecgOpcion)) errores.push("opción de ECG no válida")
    if (data.fsh !== undefined && !SINO.includes(data.fsh)) errores.push("FSH no válida")
    if (data.embarazo !== undefined && !SINO.includes(data.embarazo)) errores.push("embarazo sérico no válido")
    if (errores.length) return { permitido: false, motivo: errores[0] }
    const centro = await db.doc(rutas.centro(data.centroId)).get()
    const ref = db.doc(`${rutas.centro(data.centroId)}/hojas/${idHoja(data)}`)
    const previa = await ref.get()
    if (previa.exists && previa.data().centroId !== data.centroId) return { permitido: false, motivo: "la hoja no pertenece al centro" }
    const version = (previa.exists ? previa.data().version || 0 : 0) + 1
    const hoja = {
      centroId: data.centroId,
      centroNombre: data.configuracion?.encabezado || centro.data()?.nombre || data.centroId,
      protocolo: data.protocolo,
      participanteId: data.participanteId,
      visita: data.visita,
      fecha: data.fecha || "",
      medico: data.medico || "",
      estado: "Borrador de prueba",
      consentimientoInicio: data.consentimientoInicio || "",
      consentimientoFin: data.consentimientoFin || "",
      ta1Hora: data.ta1Hora || "",
      ta1Sistolica: data.ta1Sistolica || "",
      ta1Diastolica: data.ta1Diastolica || "",
      ta1Fc: data.ta1Fc || "",
      ta2Sistolica: data.ta2Sistolica || "",
      ta2Diastolica: data.ta2Diastolica || "",
      ta2Fc: data.ta2Fc || "",
      ta3Hora: data.ta3Hora || "",
      ta3Sistolica: data.ta3Sistolica || "",
      ta3Diastolica: data.ta3Diastolica || "",
      ta3Fc: data.ta3Fc || "",
      altura: data.altura || "",
      peso: data.peso || "",
      imc: data.imc || "",
      cintura1: data.cintura1 || "",
      cintura2: data.cintura2 || "",
      ecgHora: data.ecgHora || "",
      ecgOpcion: data.ecgOpcion || "",
      laboratorioHora: data.laboratorioHora || "",
      fsh: data.fsh || "",
      embarazo: data.embarazo || "",
      observaciones: data.observaciones || "",
      version,
      autorUid: auth.uid,
    }
    await ref.set(hoja)
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "guardado de hoja de trabajo",
      protocolo: data.protocolo,
      visita: data.visita,
      participanteId: data.participanteId,
      version,
      autorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "borrador", hoja }
  }
}

export function leerHoja(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "hojas.guardar" })
    if (!acceso.permitido) return acceso
    const hoja = await db.doc(`${rutas.centro(data.centroId)}/hojas/${idHoja(data)}`).get()
    if (!hoja.exists || hoja.data().centroId !== data.centroId) return { permitido: false, motivo: "no hay borrador" }
    return { permitido: true, motivo: "borrador", hoja: hoja.data() }
  }
}
