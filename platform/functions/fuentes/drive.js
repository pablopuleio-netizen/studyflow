/** Catálogo ficticio por centro. No descarga el documento. */
const CATALOGOS = {
  "centro-a": [
    { archivoId: "archivo-a", codigo: "PROTOCOLO FICTICIO", secciones: [{ id: "a-v1", alias: "V1", procedimientos: ["Signos vitales ficticios", "Extracción ficticia"] }] },
  ],
  "centro-b": [
    { archivoId: "archivo-b1", codigo: "PROTOCOLO FICTICIO", secciones: [{ id: "b1-v1", alias: "V1", procedimientos: ["ECG ficticio"] }] },
    { archivoId: "archivo-b2", codigo: "PROTOCOLO FICTICIO", secciones: [{ id: "b2-v1", alias: "V1", procedimientos: ["Laboratorio ficticio"] }] },
    { archivoId: "archivo-b-v2", codigo: "PROTOCOLO FICTICIO", secciones: [{ id: "b-v2", alias: "V2", procedimientos: ["Llamada ficticia de seguimiento"] }] },
  ],
  "centro-c": [
    { archivoId: "archivo-norte", codigo: "PROTOCOLO NORTE", secciones: [{ id: "norte-v1", alias: "V1", procedimientos: ["Signos norte ficticios"] }] },
    { archivoId: "archivo-sur-1", codigo: "PROTOCOLO SUR", secciones: [{ id: "sur-1-v1", alias: "V1", procedimientos: ["Laboratorio sur ficticio"] }] },
    { archivoId: "archivo-sur-2", codigo: "PROTOCOLO SUR", secciones: [{ id: "sur-2-v1", alias: "V1", procedimientos: ["ECG sur ficticio"] }] },
  ],
}

export async function leerGuias({ centroId }) {
  const documentos = CATALOGOS[centroId]
  if (!documentos) return { ok: false, motivo: "el centro no tiene una carpeta ficticia de Drive" }
  return { ok: true, origen: "drive-ficticio", documentos }
}
