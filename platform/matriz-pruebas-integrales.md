# Matriz de pruebas integrales

Ejecutada el 30/11/2026 en el emulador, proyecto local `studyflow-rules-test`. Resultado: aprobada.

| Paso | Qué se comprobó | Resultado |
|---|---|---|
| Centros | A y B se crean con administradores distintos | Aprobado |
| Agenda | Dos citas ficticias por centro. La segunda sincronización no duplica | Aprobado |
| Coordinación | El remís se guarda aparte. El protocolo de Calendar no cambia. La consulta no ve el teléfono | Aprobado |
| Screening | FA-001 es coincidencia única. La consulta no recibe teléfono, domicilio ni nacimiento | Aprobado |
| Drive | A queda con guía vinculada. B queda pendiente y no se emite | Aprobado |
| Lista | V1 presencial con procedimientos. V2 bajo TELEFÓNICAS. A no lista B | Aprobado |
| Carátula | A se prepara y se emite con el orden de la guía. B no es emitible | Aprobado |
| Hoja | El médico guarda y recupera el borrador, incluida la opción de ECG | Aprobado |
| Alpha | Se importa en solo lectura. B no importa la cola de A | Aprobado |
| Histórico | Se crean mediciones. La consulta no consulta. La auditoría no guarda el valor | Aprobado |
| Aislamiento | Operaciones de A con token de B rechazadas en lista, carátula, Alpha e histórico | Aprobado |

## Versiones de mediciones — 30/11/2026

`versiones`, `historico`, `validacion-final` e `integral`, emuladores separados: 4 pruebas, 0 fallos. La versión 1 queda en `08:10` cuando la vigente pasa a `08:20`. Intentar modificar una versión anterior se rechaza.

## Validación final — 30/11/2026

`test/validacion-final.test.mjs` y `test/integral.test.mjs`, emuladores separados: 2 pruebas, 0 fallos. El detalle está en `informe-validacion-final.md`.

## Consolidación — 30/11/2026

Corrida de nuevo, cada archivo en su propio emulador. Integral, Alpha, histórico, lista y Screening: 5 pruebas, 0 fallos.

| Paso nuevo | Resultado |
|---|---|
| Segunda lista no agrega otra resolución de guía | Aprobado |
| Llegada y pasos por protocolo, centro B no registra en A | Aprobado |
| Impresión conjunta con versiones separadas | Aprobado |
| Histórico con FSH, opción de ECG y sin texto de evolución | Aprobado |
| Cola de Alpha reutilizada y bloqueo de importación | Aprobado |
