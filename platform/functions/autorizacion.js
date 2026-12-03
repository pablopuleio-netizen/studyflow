/** Roles de la plataforma. El superadministrador no es miembro clínico. */
export const ROLES = ["superadministrador", "administrador", "coordinador", "medico", "consulta"]

const PERMISOS = {
  administrador: ["centro.administrar", "agenda.ver", "agenda.sincronizar", "coordinacion.actualizar", "guias.sincronizar", "guias.confirmar", "caratulas.preparar", "caratulas.emitir", "hojas.guardar", "screening.sincronizar", "screening.resolver", "alpha.encolar", "alpha.importar", "historico.ver", "historico.importar", "historico.corregir", "identidad.ver", "lista.ver", "recepcion.registrar", "pasos.registrar", "impresion.conjunta", "impresion.jornada", "impresion.medico", "horarios.ver", "horarios.asignar", "auditoria.registrar", "archivo.leer", "archivo.escribir"],
  coordinador: ["agenda.ver", "agenda.sincronizar", "coordinacion.actualizar", "guias.sincronizar", "guias.confirmar", "caratulas.preparar", "caratulas.emitir", "hojas.guardar", "screening.sincronizar", "screening.resolver", "alpha.encolar", "alpha.importar", "historico.ver", "historico.importar", "historico.corregir", "identidad.ver", "lista.ver", "recepcion.registrar", "pasos.registrar", "impresion.conjunta", "impresion.jornada", "impresion.medico", "horarios.ver", "horarios.asignar", "auditoria.registrar", "archivo.leer", "archivo.escribir"],
  medico: ["agenda.ver", "identidad.ver", "lista.ver", "archivo.leer", "hojas.guardar", "historico.ver", "pasos.registrar", "impresion.conjunta", "impresion.jornada", "impresion.medico", "horarios.ver", "recepcion.ver"],
  consulta: ["agenda.ver", "lista.ver", "recepcion.ver"],
}

export function permisosDe(roles) {
  return [...new Set((roles || []).flatMap(rol => PERMISOS[rol] || []))]
}

/**
 * El centro se elige en la petición y se cruza con la membresía.
 * Un superadministrador no hereda datos del centro.
 */
export function decidirAcceso({ auth, centroPedido, membresia, permiso, datosClinicosPermitidos = false }) {
  if (!auth?.uid) return { permitido: false, motivo: "sin identidad" }
  if (permiso === "centro.crear") {
    return auth.platformAdmin
      ? { permitido: true, motivo: "plataforma" }
      : { permitido: false, motivo: "no es superadministrador" }
  }
  if (!centroPedido) return { permitido: false, motivo: "falta el centro" }
  if (!membresia || membresia.centroId !== centroPedido || membresia.activo !== true || membresia.hasta != null) {
    return { permitido: false, motivo: "sin membresía vigente en el centro" }
  }
  if (permiso.startsWith("clinico.") && !datosClinicosPermitidos) {
    return { permitido: false, motivo: "datos clínicos no habilitados" }
  }
  if (!permisosDe(membresia.roles).includes(permiso)) {
    return { permitido: false, motivo: "el rol no incluye el permiso" }
  }
  return { permitido: true, motivo: "miembro" }
}

/** La auditoría solo se agrega. Ni un administrador ni la plataforma la modifican o borran. */
export function decidirAuditoria(operacion) {
  if (operacion === "create") return { permitido: true, motivo: "alta" }
  return { permitido: false, motivo: "la auditoría no se modifica ni se elimina" }
}
