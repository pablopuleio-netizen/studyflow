# Importar una estructura de Alpha

El operador elige el centro de destino y entrega una exportación JSON. StudyFlow reconoce cada objeto por su contenido. No hace falta que el archivo tenga un nombre determinado. No se conecta a Alpha.

## Qué se acepta

Un objeto con `documentos`, o un solo documento, que puede mezclar:

- El protocolo, con `id`, `protocolNumber` (o `code` o `codigo`) y `title`.
- Las hojas, con `crossVersionId`, `version`, `id`, `stateName` (`Activa`, `Historial` o `Borrador`), `stageName`, `offset` y `offsetUnit` (`dia`, `semana` o `mes`).
- Los formularios, con `visitId` y `forms`. Cada campo usa `id`, `_t`, `label`, `order`, `required`, `options`, `conditional`, `syncTo`, `placeholder` y `note`. La plantilla de un `ArrayField` va en `template`.
- Los catálogos, con las claves `RoutesOfAdministration`, `Units`, `Frequencies`, `Intensity`, `Actions` y `RelationWithDrugs`. Cada ítem trae `code` y `title`.

`POST /api/clinical/import/alpha/estructura` importa en una sola transacción. `?dry_run=true` analiza y no deja filas. Si la versión ya existe, se omite y no se modifica. El informe trae `omitidos` y `faltantes`.

## Qué se rechaza

Participantes, visitas ejecutadas, respuestas, evoluciones, adjuntos, correos, teléfonos, nombres de pacientes y credenciales. Una captura de la pantalla (formularios con `campos` y tipos `text` o `select`) no es la definición administrativa.

Un estado numérico, una unidad numérica o una etapa numérica no se traducen. Si faltan, la importación se rechaza y no queda una parte cargada.

## Caso piloto

La definición administrativa de J2A-MC-GZVA, centro 82687, hoja 1526, versión 5 (id 1578) quedó guardada en `evidencia/alpha/j2a-mc-gzva-v1.json`, sin personas ni respuestas. El dry-run y la importación posterior cargaron 15 formularios, 465 campos de primer nivel con UUID distinto (la definición trae 466 porque un UUID se repite), 23 campos de plantilla de los tres `ArrayField`, 7 condiciones cuyo destino no es un campo del formulario, y las versiones de cabecera de V2 y V3. Las versiones 1 a 4 de V1 no traen formularios: el historial de Alpha no los devuelve. El tipo numérico de visita quedó como `sin_etiqueta`.
