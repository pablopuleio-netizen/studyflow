# Checklist de seguridad antes de producción

No autoriza crear PROD. Cada ítem queda abierto hasta una revisión posterior.

- Proyecto PROD distinto de DEV y de TEST. Región `southamerica-east1`.
- `datosClinicosPermitidos` en falso hasta el dictamen legal y de privacidad.
- Reglas de Firestore y Storage iguales a las locales: el cliente no lee clínico ni archivos.
- El superadministrador no tiene una función que liste agenda, histórico, screening ni archivos.
- Auditoría solo de alta. Una cuenta humana de administración no borra esos documentos. La copia con retención vive en otro proyecto.
- Secretos en Secret Manager. El documento de conexión guarda la ruta, no el secreto.
- Adaptadores de Calendar, Drive y Alpha en solo lectura, con una prueba de que no existe operación de escritura.
- Versiones de mediciones inmutables. La consulta muestra solo la vigente. La auditoría no copia el valor.
- Identificatorios solo con `identidad.ver`.
- Restauración de prueba hecha sobre un proyecto vacío, no sobre PROD.
- Ningún volumen, puerto ni base de CEMEDIC entra en este proyecto.
