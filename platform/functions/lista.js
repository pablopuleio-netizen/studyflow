import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { cruzarScreening } from "./screening.js"
import { leerVinculoVigente, resolverGuia } from "./guias.js"
import { horariosDeCita } from "./horarios.js"

const VALIDADAS = new Set(["Guía vinculada", "Alias confirmado"])

function telefonica(cita) {
  return /telef/i.test(`${cita.modalidad || ""} ${cita.visita || ""}`)
}

function ordenVisita(visita) {
  const numero = String(visita || "").match(/\bV(\d+)\b/i)
  return numero ? Number(numero[1]) : 1e9
}

function comparar(a, b) {
  const medicoA = a.medico || "Médico sin definir"
  const medicoB = b.medico || "Médico sin definir"
  return Number(medicoA === "Médico sin definir") - Number(medicoB === "Médico sin definir")
    || medicoA.localeCompare(medicoB, "es")
    || a.protocolo.localeCompare(b.protocolo, "es")
    || ordenVisita(a.visita) - ordenVisita(b.visita)
    || String(a.participanteId).localeCompare(String(b.participanteId), "es")
}

export function modalidadVisible(valor) {
  const texto = String(valor || "")
  if (/telef/i.test(texto)) return "Telefónica"
  if (/presencial/i.test(texto)) return "Presencial"
  return "Sin definir"
}

export function ordenarLista(citas) {
  const medicos = [...new Set(citas.map(cita => cita.medico || "Médico sin definir"))]
  medicos.sort((a, b) => Number(a === "Médico sin definir") - Number(b === "Médico sin definir") || a.localeCompare(b, "es"))
  const ordenadas = []
  for (const medico of medicos) {
    const propias = citas.filter(cita => (cita.medico || "Médico sin definir") === medico)
    ordenadas.push(...propias.filter(cita => !telefonica(cita)).sort(comparar))
  }
  for (const medico of medicos) {
    const propias = citas.filter(cita => (cita.medico || "Médico sin definir") === medico)
    ordenadas.push(...propias.filter(telefonica).sort(comparar))
  }
  return ordenadas
}

function remis(valor) {
  if (valor === "si") return "Sí"
  if (valor === "no") return "No"
  return "No informado"
}

export function construirLista(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "lista.ver" })
    if (!acceso.permitido) return acceso
    const identidad = (await estadoAcceso(db)(auth, { centroId: data.centroId, permiso: "identidad.ver" })).permitido
    const citas = await db.collection(`${rutas.centro(data.centroId)}/agenda/${data.fecha}/citas`).get()
    const logistica = await db.collection(`${rutas.centro(data.centroId)}/operacion/${data.fecha}/logistica`).get()
    const porCita = new Map(logistica.docs.map(documento => [documento.id, documento.data()]))
    const filas = []
    for (const documento of citas.docs) {
      const cita = { id: documento.id, ...documento.data() }
      if (cita.centroId !== data.centroId) continue
      if (!String(cita.participanteId || "").trim()) continue
      const propia = porCita.get(documento.id) || {}
      const numero = String(cita.visita || "").match(/\bV\d+\b/i)?.[0]?.toUpperCase() || ""
      const previa = await db.doc(`${rutas.centro(data.centroId)}/vinculos/${encodeURIComponent(`${cita.protocolo}|${numero}`)}`).get()
      if (!previa.exists && data?.sinResolver !== true) await resolverGuia(db)(auth, { centroId: data.centroId, fecha: data.fecha, citaId: documento.id })
      const guia = await leerVinculoVigente(db, data.centroId, cita.protocolo, cita.visita) || { estado: "Procedimientos de Drive sin cargar", procedimientos: [] }
      const procedimientos = Array.isArray(guia.procedimientos) ? guia.procedimientos : []
      const validada = VALIDADAS.has(guia.estado) && procedimientos.length > 0
      const horarios = validada ? await horariosDeCita(db, data.centroId, data.fecha, { ...cita, id: documento.id }) : []
      let screening = { estado: "sin coincidencia" }
      try { screening = await cruzarScreening(db)(auth, { centroId: data.centroId, protocolo: cita.protocolo, participanteId: cita.participanteId }) } catch { screening = { estado: "no disponible" } }
      const identificatorios = identidad && screening.estado === "coincidencia única"
        ? { telefono: screening.telefono || propia.telefono || "No informado", domicilio: screening.domicilio || propia.domicilio || "No informado", nacimiento: screening.nacimiento || propia.nacimiento || "No informado" }
        : identidad ? { telefono: "No informado", domicilio: "No informado", nacimiento: "No informado" } : {}
      const alertas = []
      if (cita.fueraDeVentana) alertas.push("Fuera de ventana")
      if (propia.preparacion) alertas.push(propia.preparacion)
      if (!validada) alertas.push(guia.estado || "Procedimientos de Drive sin cargar")
      filas.push({
        citaId: documento.id,
        centroId: data.centroId,
        participanteId: cita.participanteId || "ID sin informar",
        participante: cita.participante,
        protocolo: cita.protocolo,
        visita: cita.visita,
        medico: cita.medico || "",
        modalidad: modalidadVisible(cita.modalidad),
        hora: cita.hora || "",
        procedimientos: validada ? procedimientos : [],
        horarios,
        procedimientosTexto: validada ? horarios.map(item => `${item.procedimiento} · ${item.hora || "Pendiente"}`).join(" · ") : "Procedimientos de Drive sin cargar",
        estadoGuia: guia.estado || "",
        guiaVersion: guia.version || "",
        remis: remis(propia.remis),
        observaciones: propia.observaciones || "",
        alertas,
        notas: "",
        telefonica: telefonica(cita),
        ...identificatorios,
      })
    }
    const ordenadas = ordenarLista(filas)
    return { permitido: true, motivo: "lista", fecha: data.fecha, centroId: data.centroId, filas: ordenadas }
  }
}

export function armarLista(db) {
  const construir = construirLista(db)
  return async (auth, data) => {
    const lista = await construir(auth, data)
    if (!lista.permitido) return lista
    await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
      accion: "armado de lista",
      citas: lista.filas.length,
      fecha: data.fecha,
      actorUid: auth.uid,
      centroId: data.centroId,
      en: new Date().toISOString(),
    })
    return lista
  }
}
