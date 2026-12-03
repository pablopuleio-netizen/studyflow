# Auditoría integral de seguridad

Fecha: 01/12/2026. Solo emulador. No se reescribieron módulos, no se tocó `.firebaserc` y no se desplegó.

## Resultado

Los controles revisados se sostienen entre sí. La API exige identidad, centro, membresía y rol. Las reglas niegan el clínico al navegador y al superadministrador. Las solicitudes quedan una por usuario y centro. El histórico no pisa versiones. La matriz completa pasó: 20 archivos, 38 pruebas, 0 fallos. Incluye reglas, roles, solicitudes, cruce entre centros, versiones, concurrencia, HTTP y el circuito de dos centros.

## Vulnerabilidades

| Gravedad | Hallazgo |
|---|---|
| Alta | El Admin SDK no obedece las reglas. Quien use esa credencial fuera de `api` puede leer otro centro, cambiar una versión o borrar auditoría. Hoy no existe la cuenta de servicio que lo impida. |
| Alta | `npm audit` marca 1 crítica y 11 altas. La crítica es `tar`, arrastrada por `firebase-tools`. La alta de ejecución es `@grpc/grpc-js`, usada por Firestore, por certificados mal autorizados en ciertas configuraciones. No se forzó una actualización. |
| Media | Una solicitud rechazada puede volver a pendiente. No hay tope de reintentos después del rechazo. |
| Media | Un acceso denegado no deja evento de auditoría. La decisión de una solicitud sí queda registrada. |
| Baja | El resto del audit (21 moderadas) está en la CLI y en herramientas de prueba, no en el circuito clínico. |

No apareció un fallo que deje a un coordinador leer el otro centro a través de la API. Las 14 operaciones cruzadas siguen denegadas.

## Correcciones imprescindibles

No se aplican en esta auditoría.

1. Antes de cualquier proyecto real, una cuenta de servicio por entorno, sin rol de owner y sin permiso de borrar auditoría. El detalle está en `platform/cuentas-servicio.md`.
2. Actualizar `@grpc/grpc-js` solo cuando Firebase publique una versión compatible, sin `npm audit fix --force`.
3. Mantener `datosClinicosPermitidos` en falso hasta el dictamen legal.

## Pendiente antes de datos reales

- No hay pacientes ni fuentes reales conectadas.
- No hay copia con retención ni prueba de restauración en otro proyecto.
- Las reglas y la función `api` no están publicadas.
- PROD sigue cerrado a datos clínicos.
- El texto de evolución sigue fuera del histórico.

No hay autorización de despliegue en este informe.
