# Lectura de laboratorios ya cargados en Alpha

La plantilla administrativa de un `FileUploadField` no trae `uploaded`, `validated` ni `path`. Esas propiedades están en la visita ejecutada. No se descarga el archivo ni se modifica Alpha.

## Listado observado

En la pestaña Visitas del protocolo, la interfaz pidió:

`GET /api/v1/visitTracking/{protocolo}/visitTracking?pageIndex={n}&pageSize={n}&sortField=numberinprotocol`

La respuesta trae `patients.count`, `patients.pageIndex`, `patients.pageSize` y `patients.data`. Cada fila tiene `numberInProtocol` y `visits[]` con `id` y `crossVersionId`. La primera página devolvió 5 filas y la siguiente otras 5; el total informado fue 14 para el protocolo 28. El protocolo ya corresponde a un centro (`centerNumber` en el mismo protocolo). En pantalla hay búsqueda por participante, estado y etapa; esos filtros no aparecieron en la solicitud observada.

Con `numberInProtocol` y `crossVersionId` responde, en solo lectura:

`GET /api/v1/visitTracking/{protocolo}/visitTracking/{crossVersionId}/patient/{numberInProtocol}/forms`

En una fila se confirmó el formulario Laboratorio, 10 `FileUploadField`, un documento con `path` y `uploaded`, y `validated` distinto de true. No se copió el archivo ni el nombre.

## Qué puede hacer StudyFlow

`referencias_de_listado` se queda con el código de participante, el `crossVersionId` y el id de visita. Descarta el nombre. Esos identificadores alcanzan para pedir `forms` y pasar el resultado a `aplicar_lectura`, que ya distingue un archivo validado de uno pendiente y no duplica la alerta.

## Conectar un segundo centro

Alpha admite el flujo `client_credentials` en `https://identity.alpha-cr.com.ar/connect/token`, con secreto por `client_secret_post` o `client_secret_basic`. El documento público no entrega un `client_id` para StudyFlow ni dice qué `scope` autoriza la lectura de `visitTracking`. Hay que pedir al proveedor un cliente confidencial, de solo lectura, con ese alcance. No sirve el token del navegador ni la concesión `password`.

Para cada institución:

1. Crear el centro en StudyFlow.
2. Guardar fuera del repositorio un archivo JSON con `client_id`, `client_secret`, `protocolos` (los id de protocolo de Alpha de ese centro) y, cuando el proveedor lo indique, `scope`.
3. Crear `conexion_origen` de ese centro, sistema `alpha`, `url_base` `https://alpha-cr.com.ar`, `secreto_ref` el nombre del archivo y `activa` en true.
4. Vincular cada visita local con `referencia_externa`: sistema `alpha`, tipo `visita`, `id_externo` el id de la visita en Alpha.
5. Ejecutar `ciclo` de ese centro. La página queda en `consulta_conector`. Si la lectura se corta, el siguiente ciclo sigue en la misma página. Un archivo ya visto no genera otra alerta. A los siete días sin revisión escala a los SC del mismo centro.

Otro centro no ve esas alertas ni ese secreto.

