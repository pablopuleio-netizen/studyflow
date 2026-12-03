import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { leerVinculoVigente } from "./guias.js"

const HORA = /^([01]\d|2[0-3]):[0-5]\d$/
const VALIDADAS = new Set(["Guía vinculada", "Alias confirmado"])

function refHorario(db, centroId, fecha, citaId) {
  return db.doc(`${rutas.centro(centroId)}/operacion/${fecha}/horarios/${citaId}`)
}

async function citaDe(db, centroId, fecha, citaId) {
  const cita = await db.doc(`${rutas.centro(centroId)}/agenda/${fecha}/citas/${citaId}`).get()
  if (!cita.exists || cita.data().centroId !== centroId || !String(cita.data().participanteId || "").trim()) return null
  return { id: cita.id, ...cita.data() }
}

function procedimientosVigentes(guia) {
  if (!guia || !VALIDADAS.has(guia.estado) || !Array.isArray(guia.procedimientos)) return []
  return guia.procedimientos.filter(item => String(item || "").trim())
}

export function proyectarHorarios(cita, vigentes, guardados) {
  const previos = new Map((guardados || []).filter(item => item.participanteId === cita.participanteId && item.citaId === cita.id).map(item => [item.procedimiento, item]))
  return vigentes.map(procedimiento => {
    const previo = previos.get(procedimiento) || {}
    return {
      procedimiento,
      hora: previo.hora || "",
      estado: previo.hora ? "Asignado" : "Pendiente",
      asignadoPor: previo.asignadoPor || "",
      asignadoEn: previo.asignadoEn || "",
      modificadoPor: previo.modificadoPor || "",
      modificadoEn: previo.modificadoEn || "",
    }
  })
}

export async function horariosDeCita(db, centroId, fecha, cita) {
  const guia = await leerVinculoVigente(db, centroId, cita.protocolo, cita.visita)
  const guardado = await refHorario(db, centroId, fecha, cita.id).get()
  if (guardado.exists && guardado.data().centroId !== centroId) return []
  return proyectarHorarios(cita, procedimientosVigentes(guia), guardado.data()?.procedimientos || [])
}

export function consultarHorarios(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "horarios.ver" })
    if (!acceso.permitido) return acceso
    const cita = await citaDe(db, data.centroId, data.fecha, data.citaId)
    if (!cita) return { permitido: false, motivo: "la cita no está en la agenda" }
    const soloLectura = !(await estadoAcceso(db)(auth, { centroId: data.centroId, permiso: "horarios.asignar" })).permitido
    return {
      permitido: true,
      motivo: "horarios",
      soloLectura,
      centroId: data.centroId,
      fecha: data.fecha,
      citaId: cita.id,
      participanteId: cita.participanteId,
      protocolo: cita.protocolo,
      visita: cita.visita,
      medico: cita.medico || "",
      procedimientos: await horariosDeCita(db, data.centroId, data.fecha, cita),
    }
  }
}

export function guardarHorarios(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "horarios.asignar" })
    if (!acceso.permitido) return acceso
    const actual = await consultarHorarios(db)(auth, data)
    if (!actual.permitido) return actual
    const pedidos = new Map((Array.isArray(data?.horarios) ? data.horarios : []).map(item => [item.procedimiento, item.hora ?? ""]))
    if ([...pedidos.keys()].some(procedimiento => !actual.procedimientos.some(item => item.procedimiento === procedimiento))) {
      return { permitido: false, motivo: "el procedimiento no corresponde a la visita" }
    }
    const ahora = new Date().toISOString()
    const procedimientos = []
    for (const item of actual.procedimientos) {
      if (!pedidos.has(item.procedimiento)) continue
      const hora = String(pedidos.get(item.procedimiento) || "")
      if (hora && !HORA.test(hora)) return { permitido: false, motivo: "la hora no tiene formato HH:mm" }
      const cambio = hora !== (item.hora || "")
      const registro = {
        procedimiento: item.procedimiento,
        hora,
        citaId: actual.citaId,
        participanteId: actual.participanteId,
        protocolo: actual.protocolo,
        visita: actual.visita,
        centroId: data.centroId,
        asignadoPor: item.asignadoPor || (hora ? auth.uid : ""),
        asignadoEn: item.asignadoEn || (hora ? ahora : ""),
        modificadoPor: item.hora && cambio ? auth.uid : item.modificadoPor || "",
        modificadoEn: item.hora && cambio ? ahora : item.modificadoEn || "",
      }
      procedimientos.push(registro)
      if (!cambio) continue
      await db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc().create({
        accion: item.hora ? "modificación de horario" : "asignación de horario",
        procedimiento: item.procedimiento,
        horaAnterior: item.hora || "",
        hora,
        citaId: actual.citaId,
        participanteId: actual.participanteId,
        protocolo: actual.protocolo,
        visita: actual.visita,
        fecha: data.fecha,
        actorUid: auth.uid,
        centroId: data.centroId,
        en: ahora,
      })
    }
    const conservados = (await refHorario(db, data.centroId, data.fecha, actual.citaId).get()).data()?.procedimientos || []
    const porNombre = new Map(conservados.filter(item => item.citaId === actual.citaId).map(item => [item.procedimiento, item]))
    for (const registro of procedimientos) porNombre.set(registro.procedimiento, registro)
    const lista = [...porNombre.values()].filter(item => actual.procedimientos.some(vigente => vigente.procedimiento === item.procedimiento))
    await refHorario(db, data.centroId, data.fecha, actual.citaId).set({
      centroId: data.centroId,
      fecha: data.fecha,
      citaId: actual.citaId,
      participanteId: actual.participanteId,
      protocolo: actual.protocolo,
      visita: actual.visita,
      medico: actual.medico,
      procedimientos: lista,
    })
    return { permitido: true, motivo: "horarios guardados", procedimientos: lista.map(item => ({ procedimiento: item.procedimiento, hora: item.hora, estado: item.hora ? "Asignado" : "Pendiente" })) }
  }
}
