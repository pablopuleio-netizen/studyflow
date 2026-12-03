export function opcionesDe(cuerpo, visitaForzada) {
  const visita = String(visitaForzada || cuerpo?.visita || "").match(/\bV\d+\b/i)?.[0]?.toUpperCase() || ""
  const lista = Array.isArray(cuerpo?.candidatos) ? cuerpo.candidatos : []
  return lista.filter(seccion => visita && String(seccion.alias || "").toUpperCase() === visita)
}

export function aplicarResolucion(estado, evento) {
  if (evento.marca !== estado.solicitud || evento.citaActual !== evento.id || !evento.cuerpo?.estado) return { ...estado, aplicadas: estado.aplicadas, visibles: estado.secciones.get(estado.citaActual) || [] }
  const secciones = new Map(estado.secciones)
  secciones.set(evento.id, opcionesDe(evento.cuerpo, evento.visita || evento.cuerpo.visita))
  return { solicitud: estado.solicitud, citaActual: estado.citaActual, secciones, visibles: secciones.get(estado.citaActual) || [] }
}
