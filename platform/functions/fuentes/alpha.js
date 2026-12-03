/** Lecturas ficticias. No hay operación de escritura. */
const LECTURAS = {
  "centro-a": {
    "PROTOCOLO FICTICIO|FA-001|V1": {
      origen: "alpha-ficticio",
      formularios: ["Consentimiento", "Signos vitales", "Antropometría"],
      consentimientoInicio: "08:10",
      consentimientoFin: "08:25",
      ta1Hora: "08:40",
      ta1Sistolica: "120",
      ta3Hora: "08:48",
      altura: "170",
      peso: "70",
      ecgHora: "",
      ecgOpcion: "Normal",
      fsh: "No",
      embarazo: "No",
      laboratorioHora: "09:20",
      evolucionPresente: true,
    },
  },
  "centro-b": {
    "OTRO FICTICIO|FB-010|V3": {
      origen: "alpha-ficticio",
      formularios: ["Consentimiento"],
      consentimientoInicio: "10:00",
      consentimientoFin: "",
      evolucionPresente: false,
    },
  },
}

export function adaptadorFicticio() {
  return {
    soloLectura: true,
    async leer({ centroId, protocolo, participanteId, visita }) {
      const lectura = LECTURAS[centroId]?.[`${protocolo}|${participanteId}|${visita}`]
      if (!lectura) return { ok: true, vinculable: false }
      return { ok: true, vinculable: true, lectura }
    },
  }
}
