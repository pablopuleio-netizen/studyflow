import { rutas } from "./modelo.js"
import { estadoAcceso } from "./index.js"
import { leerCalendario } from "./fuentes/calendar.js"
import { horariosDeCita } from "./horarios.js"

function citas(db, centroId, fecha) {
  return db.collection(`${rutas.centro(centroId)}/agenda/${fecha}/citas`)
}

export function sincronizarAgenda(db, fuente = leerCalendario) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "agenda.sincronizar" })
    if (!acceso.permitido) return acceso
    let lectura
    try {
      lectura = await fuente({ centroId: data.centroId, fecha: data.fecha })
    } catch {
      return { permitido: false, motivo: "la fuente falló y se conserva la agenda", conservada: true }
    }
    if (!lectura?.ok) return { permitido: false, motivo: lectura?.motivo || "fuente no disponible", conservada: true }
    const vistos = new Set()
    for (const evento of lectura.eventos) {
      if (!evento.id || vistos.has(evento.id)) continue
      vistos.add(evento.id)
      await citas(db, data.centroId, data.fecha).doc(evento.id).set({
        centroId: data.centroId,
        fecha: data.fecha,
        origen: lectura.origen,
        protocolo: evento.protocolo,
        visita: evento.visita,
        medico: evento.medico,
        modalidad: evento.modalidad,
        participante: evento.participante,
        participanteId: evento.participanteId || "",
        hora: evento.hora || "",
      })
    }
    const ref = db.collection(`${rutas.centro(data.centroId)}/auditoria`).doc()
    await ref.create({ accion: "sincronización de agenda", citas: vistos.size, fecha: data.fecha, actorUid: auth.uid, centroId: data.centroId, en: new Date().toISOString() })
    return { permitido: true, motivo: "sincronizada", citas: vistos.size }
  }
}

export function listarAgenda(db) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "agenda.ver" })
    if (!acceso.permitido) return acceso
    const lista = await citas(db, data.centroId, data.fecha).get()
    const visibles = lista.docs.map(documento => ({ id: documento.id, ...documento.data() })).filter(cita => cita.centroId === data.centroId && String(cita.participanteId || "").trim())
    const citasConHorario = []
    for (const cita of visibles) {
      const horarios = await horariosDeCita(db, data.centroId, data.fecha, cita)
      citasConHorario.push({
        ...cita,
        horarios: horarios.map(item => ({ procedimiento: item.procedimiento, hora: item.hora, estado: item.estado })),
      })
    }
    return { permitido: true, motivo: "agenda", citas: citasConHorario }
  }
}
