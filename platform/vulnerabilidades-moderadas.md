# Vulnerabilidades moderadas restantes

Después de la remediación: 0 críticas, 0 altas, 20 moderadas. No se forzó ninguna actualización.

## Ejecución de la función

Entran con `firebase-admin` 13.10.0. El proceso las usa al hablar con Firestore y Storage desde el emulador o, más adelante, desde Cloud Functions.

- `uuid`: falta un control de límites si se pasa un buffer propio a las versiones 3, 5 o 6. El código de StudyFlow no llama a `uuid` así. La alternativa compatible es esperar el parche dentro de `firebase-admin` 13.
- `@opentelemetry/core`: la propagación de baggage puede reservar memoria sin tope. StudyFlow no arma baggage de trazas. Misma espera.
- `glob` y `minimatch`: un patrón enorme puede tardar o seguir después de cancelar. No hay globs de usuario en la API.
- `@google-cloud/firestore`, `@google-cloud/storage`, `google-gax`, `gaxios`, `gcp-metadata`, `retry-request` y `teeny-request` aparecen porque arrastran los avisos de arriba. No tienen otro fallo propio en este audit.

Subir `firebase-admin` a la versión 14 obligaría a revisar `firebase-functions` 6, que declara compatibilidad hasta la 13. No se hace en este paso.

## Solo herramienta de desarrollo

Entran con `firebase-tools` 15.37.0. No viajan dentro de la función publicada.

- `archiver`, `archiver-utils` y `zip-stream`: empaquetan archivos en la CLI.
- `@google-cloud/pubsub` y `exegesis`: los usa la CLI, no `api`.
- `rimraf`: borrar directorios en la herramienta.
- `firebase-tools` como paquete agrupa esos avisos.

La exposición real de las moderadas de ejecución es baja mientras la API no reciba patrones, buffers de `uuid` ni cabeceras de traza armadas por un cliente. Las de la CLI no llegan a los datos del centro.
