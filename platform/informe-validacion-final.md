# Informe de validación final

Fecha: 30/11/2026. Emulador local. Sin proyectos de Google Cloud, sin facturación y sin cambios en CEMEDIC.

## Resultado

La validación específica pasó y la matriz integral de dos centros pasó de nuevo. Cada una corrió en su propio emulador.

## Lo que quedó comprobado

1. Dos importaciones de Alpha al mismo tiempo: una termina `importada` y la otra recibe `en curso`. Queda una sola extracción.
2. Con el bloqueo vigente, un tercer intento sigue en `en curso`. Cuando el bloqueo está vencido, la importación se recupera. El intento siguiente responde `ya importada`.
3. Un corte de conexión deja la cola en `error` y sube el reintento. El reintento posterior no crea una segunda extracción.
4. La corrección de un paso deja los dos eventos de auditoría (`hecho` y `pendiente`). El estado visible de la visita es el último. Borrar o modificar la auditoría sigue rechazado.
5. El histórico ficticio se borró, se restauró desde `platform/prueba/respaldo-historico.json` y el valor volvió a quedar en `08:20`.

## Versiones de mediciones

Cada corrección abre `historico/{medicion}/versiones/{n}` y no modifica la anterior. El documento de la medición solo guarda el número vigente. La auditoría anota la versión y el identificador de importación, sin el valor. Repetir el mismo valor no abre otra versión. Lo corrigen el administrador y el coordinador del centro. El médico consulta. El centro B no corrige al centro A.

El respaldo de esta prueba es un archivo local de datos ficticios. No reemplaza el bucket con retención de otro proyecto.

## Inventario

Está en `platform/inventario-entornos.md`. No se creó ningún proyecto.
