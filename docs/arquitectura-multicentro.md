# Arquitectura multi-centro

StudyFlow se prepara para varios centros de investigación que usan Alpha. CEMEDIC es el primer centro, no el límite del producto. La agenda y Google Calendar siguen como están.

## Decisiones

El centro es el límite de aislamiento. Un protocolo pertenece a un solo centro. El mismo código de estudio puede existir en otro centro como otra fila. `protocolo_centro` solo registra el número de centro del mismo dueño. PostgreSQL rechaza vincular un protocolo con un centro distinto.

Los identificadores de Alpha se guardan en `referencia_externa` (`centro`, sistema, tipo, id externo). No son claves primarias.

`conexion_origen` reserva la configuración del conector por centro: sistema, URL base y el nombre del secreto. No guarda la credencial y no llama a Alpha.

`importacion` registra cada carga aceptada, con centro, sistema, estado y un resumen de conteos. Los cambios de definiciones publicadas siguen bloqueados. `evento_auditoria` sigue siendo el historial que no se reescribe.

El importador es genérico: recibe un centro y una estructura. No tiene un protocolo fijo. Las plantillas reutilizables siguen separadas de los formularios de una hoja.

Una instalación centralizada usa la misma base y filtra por centro. Una instalación por institución usa el mismo esquema con los centros de esa institución. El aislamiento por políticas de fila de PostgreSQL queda para cuando la API fije el centro de la sesión. Hoy la frontera está en las claves y en el importador.

El conector que lea Alpha será un módulo aparte. Esta etapa no abre endpoints de Alpha ni sincroniza solo.

Cada operación clínica recibe un `ContextoCentro`. La identificación temporal de desarrollo y lo que habrá que reemplazar están en `docs/autenticacion.md`. PostgreSQL aplica políticas de fila con `app.centro_id` para el rol `studyflow_app`, que no es superusuario. El rol dueño queda solo para las migraciones. CEMEDIC no tiene un permiso distinto al de cualquier otro centro.
