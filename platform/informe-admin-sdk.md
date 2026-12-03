# Informe Admin SDK e IAM

Fecha: 30/11/2026. No se crearon cuentas de servicio, no se cambió IAM y no se desplegó.

## Qué hace el código

Todas las operaciones de `api` pasan por `estadoAcceso` antes de usar el Admin SDK. Esa función exige identidad, centro, membresía vigente y rol. La excepción es `centros.crear`, reservada al claim `platformAdmin`, y `acceso.solicitar`, que solo deja una solicitud pendiente. El superadministrador no consulta histórico ni archivos.

El secreto de Alpha, cuando existe, es una ruta (`centros/{centro}/alpha`), no un token. No se devuelve al cliente. No hay credenciales de DEV, TEST ni PROD en el repositorio. La función HTTP no arranca si no está el emulador ni el entorno de Cloud Run (`K_SERVICE`). Así un proceso local con credenciales de aplicación no usa el Admin SDK contra un proyecto real.

## IAM previsto, sin aplicar

Cada entorno tendrá su proyecto y su cuenta de servicio de ejecución. Esa cuenta no será owner, no verá los otros proyectos y no tendrá permiso de borrar auditoría. Nadie la crea en esta etapa.

## Prueba

`test/cruce-funciones.test.mjs`: el coordinador de A llama catorce operaciones sobre el centro B. Todas responden denegado. El superadministrador no consulta el histórico.

## Riesgos que siguen

El Admin SDK sigue pudiendo leer todo si alguien lo usa fuera de `api`. Una solicitud de acceso puede crearse en un centro existente sin ser miembro. La copia con retención y la separación real de cuentas quedan para cuando se autorice el proyecto.
