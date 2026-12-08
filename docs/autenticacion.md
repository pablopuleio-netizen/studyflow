# Autenticación del piloto

StudyFlow usa login local, aprobación manual del administrador y cookie httponly `studyflow_sesion` cuando `STUDYFLOW_IDENTIDAD=sesion` (y `VITE_IDENTIDAD=sesion` en el frontend).

## Modos

| Variable | Comportamiento |
| --- | --- |
| `STUDYFLOW_IDENTIDAD=local` | Desarrollo: `X-Usuario-Id` / `X-Centro-Id` vía `contexto_centro`. Sin contraseña. |
| `STUDYFLOW_IDENTIDAD=sesion` | Cookie `studyflow_sesion` validada en servidor. El encabezado no reemplaza la sesión. |

`contexto.py` arma un `ContextoCentro` (`usuario_id`, `centro_id`). Los endpoints clínicos reciben ese objeto. `fijar_centro` carga `app.centro_id` para PostgreSQL.

## Cuenta Google (Mi cuenta)

Todos los usuarios activos y aprobados vinculan Google desde **Mi cuenta** (`/api/cuenta/google`). El administrador confirma antes el correo institucional. Al ingresar, si falta el vínculo, la UI abre Mi cuenta.

La API de escritura Calendar (`/api/clinical/calendar/*`) toma el usuario solo de la cookie (`contexto_escritura_calendar`). Agendar/Reprogramar quedan para Study Coordinators de CEMEDIC con escritura habilitada y permiso de edición en ese calendario. Detalle: `docs/calendar-escritura-oauth.md`.

Drive y Screening siguen en solo lectura. La Agenda central del centro usa su propia integración.

## Piezas ya listas

- `usuario`, `rol`, `asignacion`, `sesion_acceso`
- Registro pendiente → aprobación / rechazo del administrador
- Confirmación de correo institucional del SC (requisito OAuth Calendar)
- Políticas de fila / centro

## Google Workspace

El ingreso a StudyFlow sigue siendo cuenta+clave local. La autorización OAuth de Calendar identifica la cuenta Google del SC y debe coincidir con el correo institucional confirmado; no concede por sí sola un centro ni un rol.
