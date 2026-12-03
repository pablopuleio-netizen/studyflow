# Autenticación, más adelante

StudyFlow todavía no autentica personas. No hay pantallas de ingreso, ni contraseñas, ni usuarios de producción. El aislamiento por centro y las políticas de fila de PostgreSQL siguen activos.

## Qué usa el desarrollo local

`STUDYFLOW_IDENTIDAD=local` habilita `backend/app/clinical/identidad_local.py`. Ese módulo lee `X-Usuario-Id` y, si hace falta, `X-Centro-Id`. No comprueba una contraseña. Con cualquier otro valor de la variable, esos encabezados dejan de aceptarse.

`contexto.py` toma esa identidad, busca las asignaciones vigentes y arma un `ContextoCentro` (`usuario_id`, `centro_id`). Los endpoints clínicos solo reciben ese objeto. `fijar_centro` sigue cargando `app.centro_id` para PostgreSQL.

## Qué se reemplaza al poner en marcha la autenticación

| Pieza actual | Reemplazo |
| --- | --- |
| `identidad_local.py` y `STUDYFLOW_IDENTIDAD` | Sesión firmada o token, después de comprobar la contraseña o el proveedor externo |
| Encabezados `X-Usuario-Id` y `X-Centro-Id` | La sesión elige la cuenta; el centro se elige entre los que esa cuenta tiene asignados |
| Ausencia de secreto en `usuario` | Hash de contraseña, fuera de los módulos clínicos |
| `contexto_centro` como dependencia de FastAPI | La misma dependencia, alimentada por la sesión nueva |

No hace falta cambiar el importador, las matrices, los formularios ni las consultas que filtran por `ContextoCentro`.

## Qué ya queda para esa etapa

- `usuario`, `rol`, `permiso`, `rol_permiso` y `asignacion` (un centro o un protocolo de un centro, con vigencia).
- La selección de centro cuando la cuenta tiene más de uno: si no indica un centro permitido, se rechaza.
- `evento_auditoria`, que ya no se reescribe. La auditoría de ingresos y cierres de sesión será otra serie de eventos, no un cambio de las tablas clínicas.
- Las políticas de fila. La sesión nueva tiene que seguir fijando `app.centro_id` con el centro elegido.

Los permisos de rol todavía no se exigen en cada operación. Cuando se exijan, el control se agrega al construir `ContextoCentro`, no dentro de cada consulta clínica.

## Google Workspace, más adelante

El ingreso con la cuenta institucional de Google no reemplaza el centro ni los roles. Compartir el dominio no da acceso a un centro ni a un protocolo.

| Pieza | Qué identifica | Qué no concede |
| --- | --- | --- |
| Identidad | La cuenta de Google de la persona | Un centro, un rol o un protocolo |
| Centro | La asignación vigente en StudyFlow, vía `ContextoCentro` | El resto de los centros del dominio |
| Roles | `asignacion` y `rol` ya existentes | Permiso sobre Calendar, Drive o Alpha |
| Calendar | Su propio token de solo lectura | Leer Drive o entrar a StudyFlow |
| Drive | Un token aparte, de solo lectura, incluido el alcance para descargar un archivo indicado | Modificar archivos o crear copias |
| Alpha Bridge | La sesión del navegador de esa persona | La sesión de StudyFlow |

Hoy se mantiene `STUDYFLOW_IDENTIDAD=local` y `ContextoCentro`. No hay usuarios de producción. El token de Drive no se envía al navegador.
