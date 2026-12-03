/** Planillas ficticias. Puede haber más de una fila para el mismo identificador. */
const PLANILLAS = {
  "centro-a": {
    planilla: "Screening ficticio A",
    filas: [
      { id: "a-1", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", telefono: "1100000001", domicilio: "Calle ficticia 123", nacimiento: "01/01/1980" },
      { id: "a-2", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-003", telefono: "1100000003", domicilio: "Calle ficticia 3", nacimiento: "03/03/1983" },
      { id: "a-3", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-003", telefono: "1100000099", domicilio: "Otra calle", nacimiento: "04/04/1984" },
      { id: "a-4", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-004", revision: true },
    ],
  },
  "centro-c": {
    planilla: "Screening ficticio C",
    filas: [
      { id: "c-1", protocolo: "PROTOCOLO NORTE", participanteId: "FC-001", telefono: "1100000201", domicilio: "Calle ficticia 201", nacimiento: "02/02/1991" },
    ],
  },
  "centro-b": {
    planilla: "Screening ficticio B",
    filas: [
      { id: "b-1", protocolo: "OTRO FICTICIO", participanteId: "FB-010", telefono: "1100000010", domicilio: "Calle ficticia 10", nacimiento: "10/10/1990" },
    ],
  },
}

export async function leerPlanilla({ centroId }) {
  const planilla = PLANILLAS[centroId]
  if (!planilla) return { ok: false, motivo: "el centro no tiene planilla ficticia de Screening" }
  return { ok: true, origen: "screening-ficticio", ...planilla }
}
