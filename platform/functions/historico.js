import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { adaptadorFicticio } from "./fuentes/alpha.js"

const MEDIBLES = [
  ["consentimientoInicio", "consentimiento_inicio", "HH:MM"],
  ["consentimientoFin", "consentimiento_fin", "HH:MM"],
  ["ta1Hora", "ta1_hora", "HH:MM"],
  ["ta1Sistolica", "pa_sistolica", "mmHg"],
  ["ta3Hora", "ta3_hora", "HH:MM"],
  ["altura", "altura", "cm"],
  ["peso", "peso", "kg"],
  ["laboratorioHora", "laboratorio_hora", "HH:MM"],
  ["ecgHora", "ecg_hora", "HH:MM"],
  ["ecgOpcion", "ecg_opcion", "opcion"],
  ["fsh", "fsh", "si_no"],
  ["embarazo", "embarazo", "si_no"],
]

const ECG = new Set(["Normal", "Anormal NO clínicamente significativo", "No evaluable", "Anormal clínicamente significativo"])
const SINO = new Set(["Sí", "No"])

function idMedicion(data, variable) {
  return encodeURIComponent(`${data.protocolo}|${data.participanteId}|${data.visita}|${variable}`)
}

function aceptado(variable, valor) {
  if (!valor) return false
  if (variable === "ecg_opcion" && !ECG.has(valor)) return false
  if ((variable === "fsh" || variable === "embarazo") && !SINO.has(valor)) return false
  return true
}

async function abrirVersion(db, centroId, data, variable, unidad, valor, meta) {
  const ref = db.doc(`${rutas.centro(centroId)}/historico/${idMedicion(data, variable)}`)
  return db.runTransaction(async transaccion => {
    const previa = await transaccion.get(ref)
    const vigente = previa.exists ? previa.data().vigente || 0 : 0
    if (vigente > 0) {
      const actual = await transaccion.get(ref.collection("versiones").doc(String(vigente)))
      if (actual.exists && actual.data().valor === String(valor)) return { creada: false, version: vigente }
    }
    const version = vigente + 1
    const versionRef = ref.collection("versiones").doc(String(version))
    transaccion.set(versionRef, {
      centroId,
      version,
      valor: String(valor),
      unidad,
      en: new Date().toISOString(),
      origen: meta.origen,
      importacionId: meta.importacionId,
      actorUid: meta.actorUid,
      anterior: vigente || null,
      motivo: meta.motivo || "",
    })
    transaccion.set(ref, {
      centroId,
      protocolo: data.protocolo,
      participanteId: data.participanteId,
      visita: data.visita,
      variable,
      unidad,
      vigente: version,
    })
    return { creada: true, version }
  })
}

export function importarHistorico(db, adaptador = adaptadorFicticio()) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "historico.importar" })
    if (!acceso.permitido) return acceso
    if (adaptador.soloLectura !== true) return { permitido: false, motivo: "el adaptador no es de solo lectura" }
    const lectura = await adaptador.leer({ centroId: data.centroId, protocolo: data.protocolo, participanteId: data.participanteId, visita: data.visita })
    if (!lectura?.vinculable) return { permitido: true, motivo: "no vinculable", creados: 0 }
    const importacionId = `imp-${Date.now()}`
    let creados = 0
    let omitidos = 0
    const versiones = []
    for (const [origen, variable, unidad] of MEDIBLES) {
      const valor = lectura.lectura[origen]
      if (!aceptado(variable, valor)) continue
      const resultado = await abrirVersion(db, data.centroId, data, variable, unidad, valor, {
        origen: lectura.lectura.origen,
        importacionId,
        actorUid: auth.uid,
        motivo: "",
      })
      if (resultado.creada) {
        creados += 1
        versiones.push({ variable, version: resultado.version })
      } else omitidos += 1
    }
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "importación de histórico",
      protocolo: data.protocolo,
      visita: data.visita,
      importacionId,
      mediciones: creados,
      versiones,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "importado", creados, omitidos, importacionId }
  }
}

export function corregirHistorico(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "historico.corregir" })
    if (!acceso.permitido) return acceso
    if (!data?.motivo) return { permitido: false, motivo: "falta el motivo de la corrección" }
    if (!aceptado(data.variable, data.valor)) return { permitido: false, motivo: "el valor no está verificado" }
    const unidad = MEDIBLES.find(fila => fila[1] === data.variable)?.[2]
    if (!unidad) return { permitido: false, motivo: "la variable no forma parte del histórico" }
    const importacionId = `cor-${Date.now()}`
    const resultado = await abrirVersion(db, data.centroId, data, data.variable, unidad, data.valor, {
      origen: data.origen || "correccion",
      importacionId,
      actorUid: auth.uid,
      motivo: data.motivo,
    })
    if (!resultado.creada) return { permitido: true, motivo: "el valor vigente ya es ese", version: resultado.version }
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "corrección de histórico",
      variable: data.variable,
      version: resultado.version,
      importacionId,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return { permitido: true, motivo: "versión nueva", version: resultado.version, importacionId }
  }
}

export function modificarVersion(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "historico.corregir" })
    if (!acceso.permitido) return acceso
    return { permitido: false, motivo: "las versiones anteriores son inmutables" }
  }
}

export function consultarHistorico(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "historico.ver" })
    if (!acceso.permitido) return acceso
    const filas = await db.collection(`${rutas.centro(data.centroId)}/historico`).where("protocolo", "==", data.protocolo).where("participanteId", "==", data.participanteId).get()
    const mediciones = []
    for (const documento of filas.docs) {
      const fila = documento.data()
      if (fila.centroId !== data.centroId || !fila.vigente) continue
      const version = await documento.ref.collection("versiones").doc(String(fila.vigente)).get()
      if (!version.exists) continue
      mediciones.push({
        visita: fila.visita,
        variable: fila.variable,
        valor: version.data().valor,
        unidad: version.data().unidad,
        origen: version.data().origen,
        version: fila.vigente,
        importacionId: version.data().importacionId,
      })
    }
    return { permitido: true, motivo: "histórico", mediciones }
  }
}

export function listarVersiones(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "historico.ver" })
    if (!acceso.permitido) return acceso
    const ref = db.doc(`${rutas.centro(data.centroId)}/historico/${idMedicion(data, data.variable)}`)
    const medicion = await ref.get()
    if (!medicion.exists || medicion.data().centroId !== data.centroId) return { permitido: true, motivo: "sin medición", versiones: [] }
    const versiones = await ref.collection("versiones").get()
    return {
      permitido: true,
      motivo: "versiones",
      vigente: medicion.data().vigente,
      versiones: versiones.docs.map(documento => documento.data()).sort((a, b) => a.version - b.version),
    }
  }
}
