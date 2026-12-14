/** Fuente local. No llama a Google y no copia eventos reales. */
export async function leerCalendario({ centroId, fecha }) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha || "")) return { ok: false, motivo: "fecha no válida" }
  if (centroId === "centro-c") {
    return {
      ok: true,
      origen: "calendar-ficticio",
      eventos: [
        { id: "ficticio-C-1", protocolo: "PROTOCOLO NORTE", visita: "V1", medico: "Médico Alfa", modalidad: "Presencial", participante: "Participante ficticio C1", participanteId: "FC-001", hora: "08:00" },
        { id: "ficticio-C-2", protocolo: "PROTOCOLO NORTE", visita: "V1", medico: "Médico Alfa", modalidad: "Presencial", participante: "Participante ficticio C2", participanteId: "FC-002", hora: "08:30" },
        { id: "ficticio-C-4", protocolo: "PROTOCOLO SUR", visita: "V1", medico: "Médico Alfa", modalidad: "Presencial", participante: "Participante ficticio C4", participanteId: "FC-004", hora: "10:00" },
        { id: "ficticio-C-3", protocolo: "PROTOCOLO NORTE", visita: "V2", medico: "Médico Alfa", modalidad: "Telefónica", participante: "Participante ficticio C3", participanteId: "FC-003", hora: "09:00" },
        { id: "ficticio-C-5", protocolo: "PROTOCOLO SUR", visita: "V1", medico: "Médico Beta", modalidad: "Presencial", participante: "Participante ficticio C5", participanteId: "FC-005", hora: "08:15" },
        { id: "ficticio-C-6", protocolo: "PROTOCOLO NORTE", visita: "V1", medico: "Médico Beta", modalidad: "Telefónica", participante: "Participante ficticio C6", participanteId: "FC-006", hora: "11:00" },
        { id: "ficticio-C-8", protocolo: "PROTOCOLO SUR", visita: "V2", medico: "Médico Gamma", modalidad: "Presencial", participante: "Participante ficticio C8", participanteId: "FC-008", hora: "12:00" },
      ],
    }
  }
  const sello = centroId === "centro-a" ? "A" : centroId === "centro-b" ? "B" : centroId === "demo-hosting" ? "D" : null
  if (!sello) return { ok: false, motivo: "el centro ficticio no tiene calendario local" }
  return {
    ok: true,
    origen: "calendar-ficticio",
    eventos: [
      { id: `ficticio-${sello}-1`, protocolo: "PROTOCOLO FICTICIO", visita: "V1", medico: "Médico ficticio", modalidad: "Presencial", participante: `Participante ficticio ${sello}1`, participanteId: `F${sello}-001` },
      { id: `ficticio-${sello}-2`, protocolo: "PROTOCOLO FICTICIO", visita: "V2", medico: "Médico ficticio", modalidad: "Telefónica", participante: `Participante ficticio ${sello}2`, participanteId: `F${sello}-002` },
    ],
  }
}
