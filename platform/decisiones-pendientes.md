# Decisiones de consolidación — 30/11/2026

Aprobadas e implementadas en local:

1. La lista reutiliza el vínculo ya guardado y solo resuelve la guía la primera vez.
2. Screening y el histórico consultan por protocolo e identificador. El índice compuesto quedó en `firestore.indexes.json`.
3. Alpha no duplica la cola. La importación toma un bloqueo de dos minutos, pasa a `en_curso` y, si falla, queda en `error` para reintentar. Si ya está `lista`, no se vuelve a importar.
4. Llegada y pasos viven en recepción, con una lista de pasos por centro y por protocolo. La configura el administrador.
5. La impresión conjunta devuelve carátula y hoja con su propia versión. No fusiona los documentos.
6. El histórico guarda FSH, embarazo y la opción de ECG solo si el valor está verificado. El texto de la evolución sigue afuera.

Sigue pendiente, sin implementar: fuentes reales, DEV, respaldo con retención y el texto de evolución.

# Decisiones pendientes

Ninguna de estas se implementa hasta que se apruebe.

1. **Llegada y pasos.** Pasarlos al backend nuevo como circuito del centro, o dejarlos solo en CEMEDIC durante el piloto.
2. **FSH, embarazo y las cuatro opciones de ECG.** Cruzarlos con Alpha solo cuando exista una correspondencia verificada por protocolo. Hasta entonces viven en la hoja.
3. **Formularios extra de Alpha.** Definir la lista cerrada por protocolo. Lo que no esté en la lista no se importa.
4. **Publicación conjunta.** Carátula y hoja se imprimen juntas solo cuando ambas estén aprobadas, o siguen separadas.
5. **La lista no debería escribir.** Confirmar que armar la lista sea solo lectura y que la resolución de la guía quede en su propia operación.
6. **Histórico de importaciones viejas.** No migrar filas cuyo protocolo quedó mal codificado, o revisarlas una por una.
7. **Texto de evolución.** Se mantiene fuera del histórico, salvo una decisión contraria.
8. **DEV real.** Crear solo el proyecto DEV, sin datos clínicos, después de la cuenta de facturación y de la validación legal para PROD.
