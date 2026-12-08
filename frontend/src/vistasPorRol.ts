/** Matriz de pestañas visibles por rol (piloto CEMEDIC). */

export type VistaApp =
  | 'agenda'
  | 'coordinacion'
  | 'recepcion'
  | 'laboratorio'
  | 'atencion'
  | 'clinica'
  | 'estadisticas'
  | 'auditoria'
  | 'auditoria_clinica'
  | 'ficticios'
  | 'caratulas'
  | 'usuarios'
  | 'cuenta'

/** Orden de preferencia al elegir la vista inicial / al corregir una vista no permitida. */
export const ORDEN_VISTAS: VistaApp[] = [
  'agenda',
  'coordinacion',
  'atencion',
  'laboratorio',
  'recepcion',
  'caratulas',
  'clinica',
  'estadisticas',
  'auditoria',
  'auditoria_clinica',
  'ficticios',
  'usuarios',
  'cuenta',
]

const BASE_TODOS: VistaApp[] = ['cuenta']

const POR_ROL: Record<string, VistaApp[]> = {
  administrador: [
    'agenda',
    'recepcion',
    'atencion',
    'laboratorio',
    'coordinacion',
    'usuarios',
    'caratulas',
    'clinica',
    'estadisticas',
    'auditoria',
    'ficticios',
    'cuenta',
  ],
  coordinador: [
    'agenda',
    'recepcion',
    'laboratorio',
    'coordinacion',
    'caratulas',
    'estadisticas',
    'auditoria',
    'cuenta',
  ],
  investigador: ['agenda', 'atencion', 'coordinacion', 'estadisticas', 'auditoria', 'cuenta'],
  subinvestigador: ['agenda', 'atencion', 'coordinacion', 'estadisticas', 'cuenta'],
  laboratorio: ['agenda', 'recepcion', 'laboratorio', 'cuenta'],
  farmaceutico: ['agenda', 'atencion', 'cuenta'],
  recepcion: ['recepcion', 'cuenta'],
}

export function vistasPermitidas(roles: string[] | undefined | null): Set<VistaApp> {
  const lista = (roles || []).map(rol => (rol || '').trim()).filter(Boolean)
  if (lista.length === 0) {
    // Sin rol conocido no abrir el tablero completo (evita ver todo como admin).
    return new Set(BASE_TODOS)
  }
  const out = new Set<VistaApp>(BASE_TODOS)
  for (const rol of lista) {
    for (const vista of POR_ROL[rol] || BASE_TODOS) out.add(vista)
  }
  return out
}

export function puedeVerVista(roles: string[] | undefined | null, vista: VistaApp): boolean {
  return vistasPermitidas(roles).has(vista)
}

/** Primera vista permitida según el orden operativo del rol. */
export function vistaInicial(roles: string[] | undefined | null): VistaApp {
  const permitidas = vistasPermitidas(roles)
  const prioridad: VistaApp[] = []
  if (roles?.includes('recepcion') && !roles.some(r => ['administrador', 'coordinador', 'laboratorio'].includes(r))) {
    prioridad.push('recepcion', 'cuenta')
  } else if (roles?.some(r => r === 'subinvestigador' || r === 'investigador') && !roles.includes('administrador') && !roles.includes('coordinador')) {
    prioridad.push('atencion', 'coordinacion', 'agenda', 'cuenta')
  } else if (roles?.includes('laboratorio') && !roles.some(r => ['administrador', 'coordinador'].includes(r))) {
    prioridad.push('laboratorio', 'recepcion', 'agenda', 'cuenta')
  } else if (roles?.includes('farmaceutico') && !roles.some(r => ['administrador', 'coordinador', 'investigador', 'subinvestigador'].includes(r))) {
    prioridad.push('atencion', 'agenda', 'cuenta')
  } else if (roles?.includes('coordinador') && !roles.includes('administrador')) {
    prioridad.push('coordinacion', 'agenda', 'laboratorio', 'recepcion', 'cuenta')
  } else if (roles?.includes('administrador')) {
    prioridad.push('agenda', 'coordinacion', 'usuarios', 'cuenta')
  }
  for (const vista of [...prioridad, ...ORDEN_VISTAS]) {
    if (permitidas.has(vista)) return vista
  }
  return 'cuenta'
}

export function corregirVista(roles: string[] | undefined | null, actual: VistaApp): VistaApp {
  // Etapa 3: una sola entrada Auditoría (Hub Clínica/Operativa).
  if (actual === 'auditoria_clinica') {
    return puedeVerVista(roles, 'auditoria') ? 'auditoria' : vistaInicial(roles)
  }
  if (puedeVerVista(roles, actual)) return actual
  return vistaInicial(roles)
}
