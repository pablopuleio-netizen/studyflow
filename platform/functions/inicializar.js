import { rutas } from "./modelo.js"

const CENTRO = "cemedic"
const CONSERVADOS = ["nombre", "codigo", "estado", "entorno"]
const FICHA = {
  nombre: "CEMEDIC",
  codigo: "cemedic",
  estado: "activo",
  entorno: "piloto",
  datosClinicosPermitidos: false,
}

export async function inicializarCemedic(db) {
  const ref = db.doc(rutas.centro(CENTRO))
  const actual = await ref.get()
  if (!actual.exists) {
    await ref.set(FICHA)
    await db.collection(rutas.auditoria(CENTRO)).doc().create({
      accion: "inicialización de centro",
      centroId: CENTRO,
      actorUid: "inicializacion",
      en: new Date().toISOString(),
    })
    return { motivo: "creado", centroId: CENTRO }
  }
  const previo = actual.data()
  const faltantes = {}
  if (previo.datosClinicosPermitidos === undefined) faltantes.datosClinicosPermitidos = false
  if (Object.keys(faltantes).length > 0) await ref.set(faltantes, { merge: true })
  const despues = (await ref.get()).data()
  for (const campo of CONSERVADOS) {
    if (previo[campo] !== despues[campo]) {
      return { motivo: "los campos existentes cambiaron", centroId: CENTRO }
    }
  }
  return { motivo: Object.keys(faltantes).length > 0 ? "completado" : "ya presente", centroId: CENTRO }
}
