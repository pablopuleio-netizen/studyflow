# Integración controlada de StudyFlow con CEMEDIC

Diseño. No está implementado. No autoriza escrituras, no activa datos clínicos y no conecta el panel a Calendar ni a Drive.

La única correspondencia confirmada es esta:

| Centro | Alias | Identificador de Calendar |
|---|---|---|
| CEMEDIC | MARITIME HF 0227 | `c_0974c811915b09710a0f594b85e7d18aeb392f87dab5f5ae35e9a76ebd8ac91e@group.calendar.google.com` |

Los otros 39 calendarios habilitados no pertenecen a este centro mientras no exista una fila explícita para cada uno.

## Centro

El centro real es `cemedic`. Es independiente de `centro-a`, `centro-b` y `centro-c`.

`platform/functions/inicializar.js` ya describe su ficha: nombre CEMEDIC, código `cemedic`, entorno piloto y `datosClinicosPermitidos: false`. Esa función escribe Firestore. No se ejecuta en esta etapa.

Los centros ficticios siguen leyendo `fuentes/calendar.js` y `fuentes/drive.js`. El panel no cambia de fuente.

## Registro centro-calendario

La correspondencia vive en una configuración explícita, separada del código de normalización. Una fila contiene el centro, el alias, el identificador de Calendar y si está activa. La lectura de una jornada solo acepta un calendario presente en esa tabla para ese centro.

No se asigna un calendario porque su nombre parezca un protocolo, ni porque el texto de un evento mencione un estudio. Si el calendario no está en la tabla, la operación se rechaza y no se infiere otro.

MARITIME HF 0227 es la primera fuente real de prueba. El resto queda sin centro.

## Identificadores

El identificador de participante no se usa como identificador de documento.

| Concepto | Identificador | Relación con el paciente |
|---|---|---|
| Centro | `cemedic` | Ninguna |
| Calendario interno | Clave estable de la fila de configuración | Ninguna |
| Cita | `cit_` más un hash de centro, calendario y evento de Google | No incluye el identificador de participante |
| Clave de origen | Centro, identificador de Calendar e identificador del evento | Sirve para reconocer la misma cita en otra lectura |
| Guía | Identificador de archivo de Drive, alias de visita y número de versión | No es un identificador de paciente |

El identificador de participante, el nombre y el teléfono quedan como campos de la cita. Con `datosClinicosPermitidos` en falso, el dry-run no los muestra y ninguna etapa de este diseño los escribe.

## Sincronización idempotente

Una lectura correcta del mismo evento vuelve a resolver la misma cita. No crea otra.

La clave de origen es única. La segunda lectura actualiza esa cita si cambió la hora, la visita, la modalidad o el médico, y conserva el identificador interno. Una visita repetida en el mismo resultado se cuenta una sola vez.

El fallo de Calendar o de Drive no borra ni modifica lo ya guardado. Ese comportamiento ya existe en `sincronizarAgenda` y `sincronizarGuias`: si la fuente falla, se conserva la copia anterior.

## Canceladas, modificadas y eliminadas

| Situación | Tratamiento |
|---|---|
| Google informa la cita como cancelada | Estado `cancelada`. No entra en la lista diaria ni aporta procedimientos. El documento se conserva. |
| Cambian la hora, la visita, la modalidad o el médico | Se actualiza la misma cita. Se agrega una entrada de trazabilidad con la fecha de cambio. No se abre otra cita. |
| La cita ya no aparece en una lectura completa y correcta del día | Estado `eliminada`. No se borra el documento ni su historial. |
| La lectura del día falla | No se marca ninguna cita como eliminada. |

Una cancelación no transfiere sus procedimientos a otra visita. Una visita sin sección queda en `Visita sin guía en Drive` y con la lista vacía.

## Calendar, Drive y Alpha

Calendar se consulta con el alcance de solo lectura ya concedido. Drive se consulta con los alcances de lectura ya concedidos. StudyFlow no crea, no modifica y no borra eventos ni archivos.

Las credenciales siguen en el backend operativo. No se copian a `platform/`.

Alpha no participa. No se llama a `alpha.encolar` ni a `alpha.importar` para `cemedic`. Screening real tampoco entra en esta etapa.

La lectura no usa la sincronización operativa que escribe auditorías con texto clínico. Usa el lector independiente, que no guarda el contenido de los eventos.

## Guías

Se reutiliza la resolución actual:

| Situación | Estado | Procedimientos |
|---|---|---|
| No hay documento del protocolo | Protocolo sin vincular | Ninguno |
| Hay documento y no hay sección de esa visita | Visita sin guía en Drive | Ninguno |
| Hay más de una sección para la misma visita | Guía pendiente de validación | Ninguno |
| Hay una sola sección con procedimientos | Guía vinculada | Solo los de esa sección |

La trazabilidad de cada versión guarda el identificador del archivo, la fecha de modificación en Drive, el alias de la sección, la versión anterior y el actor. Una sección y una lista iguales no abren otra versión. El texto de los procedimientos no se imprime en el dry-run.

Las pruebas ya leídas quedan así: el 1 de diciembre de 2026, las cinco visitas de MARITIME HF 0227 tenían sección única. El 3 de diciembre, V1 quedó vinculada con 16 procedimientos y V16 quedó sin guía, con cero procedimientos y sin heredar la lista de V1.

## Dry-run

La operación futura `integracion.previsualizar` recibe el centro, el alias configurado y la fecha. Comprueba que la fila de configuración exista. Lee Calendar y Drive. Devuelve cantidades y el estado de cada visita.

No llama a `set`, `create` ni `update`. No escribe Firestore, Calendar, Drive ni Alpha. No activa `datosClinicosPermitidos`. No cambia `centro-a`, `centro-b` ni `centro-c`. El panel sigue usando las fuentes ficticias.

El resultado muestra, por visita, el número de orden, el protocolo configurado, la visita, el estado de guía, la cantidad de procedimientos y la acción que se ejecutaría más adelante: incorporar, actualizar, cancelar o marcar eliminada. No muestra nombres, teléfonos, identificadores de participantes ni listas de procedimientos.

## Riesgos

| Riesgo | Control |
|---|---|
| Asignar los otros 39 calendarios por el nombre | Solo entra un calendario con fila explícita. La ausencia de fila rechaza la lectura. |
| Mezclar la jornada real con los centros ficticios | El centro de destino es `cemedic`. Las fuentes ficticias siguen atadas a `centro-a`, `centro-b` y `centro-c`. |
| Duplicar citas en lecturas repetidas | La clave de origen determina un único identificador interno. |
| Borrar la jornada si Google no responde | Una lectura fallida conserva el estado anterior y no marca eliminaciones. |
| Completar una visita sin guía con procedimientos de otra | El estado `Visita sin guía en Drive` guarda una lista vacía. |
| Guardar identificadores de pacientes | `datosClinicosPermitidos` permanece en falso. El dry-run no los muestra ni los escribe. |
| Copiar tokens al repositorio de la plataforma | Las credenciales no salen de su ubicación actual. |
| Escribir auditorías clínicas del backend operativo | La integración no usa la sincronización que persiste el texto de los eventos. |
| Conectar el botón Sincronizar del panel | El panel no apunta a la fuente real en esta etapa. |

## Implementación posterior

Estos pasos quedan esperando autorización. Ninguno se ejecuta con este diseño.

1. Agregar la configuración con la única fila CEMEDIC y MARITIME HF 0227.
2. Adaptar la lectura real a las firmas de `leerCalendario` y `leerGuias`, solo para `cemedic`.
3. Publicar `integracion.previsualizar` en dry-run, sin escritura.
4. Probar el 1 de diciembre y el 3 de diciembre de 2026 contra lo ya conciliado.
5. Mantener el panel, Alpha, Screening y los centros ficticios como están.
6. Recién con otra autorización, crear la ficha `cemedic` sin datos clínicos.
7. Recién con otra autorización, escribir citas idempotentes en ese centro.
