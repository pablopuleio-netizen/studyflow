/** Rutas del modelo. Los datos clínicos no se escriben en esta etapa. */
export const rutas = {
  centro: (centroId) => `centros/${centroId}`,
  miembro: (centroId, uid) => `centros/${centroId}/miembros/${uid}`,
  solicitud: (centroId, id) => `centros/${centroId}/solicitudes/${id}`,
  auditoria: (centroId) => `centros/${centroId}/auditoria`,
  clinico: (centroId) => `centros/${centroId}/clinico`,
  archivo: (centroId, nombre) => `centros/${centroId}/operacion/${nombre}`,
}

export const ROLES_DE_CENTRO = ["administrador", "coordinador", "medico", "consulta"]
