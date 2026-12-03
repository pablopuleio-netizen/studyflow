import { decidirAcceso } from "./autorizacion.js"
import { estadoAcceso } from "./index.js"

function rutaOperativa(centroId, nombre) {
  if (!/^[a-z0-9._-]{1,80}$/.test(nombre || "")) return null
  return `centros/${centroId}/operacion/${nombre}`
}

export function guardarArchivo(db, bucket) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "archivo.escribir" })
    if (!acceso.permitido) return acceso
    const ruta = rutaOperativa(data.centroId, data.nombre)
    if (!ruta) return { permitido: false, motivo: "nombre de archivo no válido" }
    await bucket.file(ruta).save(String(data.contenido ?? ""), { contentType: "text/plain" })
    return { permitido: true, motivo: "guardado", ruta }
  }
}

export function leerArchivo(db, bucket) {
  return async (auth, data) => {
    const acceso = await estadoAcceso(db)(auth, { centroId: data?.centroId, permiso: "archivo.leer" })
    if (!acceso.permitido) return acceso
    const ruta = rutaOperativa(data.centroId, data.nombre)
    if (!ruta) return { permitido: false, motivo: "nombre de archivo no válido" }
    const [contenido] = await bucket.file(ruta).download()
    return { permitido: true, motivo: "lectura", contenido: contenido.toString("utf8") }
  }
}

export { decidirAcceso }
