import { getAuth } from "firebase-admin/auth"
import { guardarArchivo, leerArchivo } from "./archivos.js"
import { asignarMembresia, crearCentro, resolverSolicitud, solicitarAcceso } from "./centros.js"
import { listarAgenda, sincronizarAgenda } from "./agenda.js"
import { actualizarCoordinacion, listarCoordinacion } from "./coordinacion.js"
import { resolverGuia, sincronizarGuias } from "./guias.js"
import { armarLista } from "./lista.js"
import { emitirCaratula, prepararCaratula } from "./caratulas.js"
import { guardarHoja, leerHoja } from "./hojas.js"
import { cruzarScreening, resolverScreening, sincronizarScreening } from "./screening.js"
import { encolarAlpha, importarAlpha } from "./alpha.js"
import { consultarHistorico, corregirHistorico, importarHistorico, listarVersiones, modificarVersion } from "./historico.js"
import { configurarCircuito, consultarRecepcion, registrarLlegada, registrarPaso } from "./recepcion.js"
import { impresionConjunta, impresionJornada, impresionMedico } from "./impresion.js"
import { consultarHorarios, guardarHorarios } from "./horarios.js"
import { estadoAcceso, modificarAuditoria, registrarAuditoria } from "./index.js"

/** Contrato estable para el frontend. El navegador no lee Firestore clínico. */
export function operaciones(db, bucket) {
  return {
    "centros.crear": crearCentro(db),
    "membresias.asignar": asignarMembresia(db),
    "acceso.solicitar": solicitarAcceso(db),
    "acceso.resolver": resolverSolicitud(db),
    "permisos.validar": estadoAcceso(db),
    "agenda.sincronizar": sincronizarAgenda(db),
    "agenda.listar": listarAgenda(db),
    "coordinacion.listar": listarCoordinacion(db),
    "coordinacion.actualizar": actualizarCoordinacion(db),
    "horarios.consultar": consultarHorarios(db),
    "horarios.guardar": guardarHorarios(db),
    "guias.sincronizar": sincronizarGuias(db),
    "guias.resolver": resolverGuia(db),
    "lista.armar": armarLista(db),
    "caratulas.preparar": prepararCaratula(db),
    "caratulas.emitir": emitirCaratula(db),
    "hojas.guardar": guardarHoja(db),
    "hojas.leer": leerHoja(db),
    "screening.sincronizar": sincronizarScreening(db),
    "screening.cruzar": cruzarScreening(db),
    "screening.resolver": resolverScreening(db),
    "alpha.encolar": encolarAlpha(db),
    "alpha.importar": importarAlpha(db),
    "historico.importar": importarHistorico(db),
    "historico.consultar": consultarHistorico(db),
    "historico.corregir": corregirHistorico(db),
    "historico.versiones": listarVersiones(db),
    "historico.version.modificar": modificarVersion(db),
    "circuito.configurar": configurarCircuito(db),
    "recepcion.registrar": registrarLlegada(db),
    "pasos.registrar": registrarPaso(db),
    "recepcion.consultar": consultarRecepcion(db),
    "impresion.conjunta": impresionConjunta(db),
    "impresion.jornada": impresionJornada(db),
    "impresion.medico": impresionMedico(db),
    "archivos.guardar": guardarArchivo(db, bucket),
    "archivos.leer": leerArchivo(db, bucket),
    "auditoria.registrar": registrarAuditoria(db),
    "auditoria.modificar": modificarAuditoria(),
  }
}

export async function identidad(encabezado) {
  const token = (encabezado || "").replace(/^Bearer\s+/i, "")
  if (!token) return null
  const decodificado = await getAuth().verifyIdToken(token)
  return { uid: decodificado.uid, platformAdmin: decodificado.platformAdmin === true }
}

export function atender(db, bucket) {
  const tabla = operaciones(db, bucket)
  return async (encabezado, cuerpo) => {
    const operacion = tabla[cuerpo?.operacion]
    if (!operacion) return { permitido: false, motivo: "operación desconocida" }
    const auth = await identidad(encabezado)
    return operacion(auth, cuerpo)
  }
}
