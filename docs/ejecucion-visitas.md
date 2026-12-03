# Ejecución de visitas

La sección Clínica es independiente de la agenda. El operador de desarrollo indica el usuario local (`X-Usuario-Id`). No hay pantalla de contraseña.

Abrir una visita copia los formularios y campos de la versión elegida. Esa copia no se actualiza si después cambia la matriz. Las respuestas se guardan sobre la copia. Cerrar la visita exige los obligatorios que siguen visibles. Un campo oculto porque su condición es NO conserva la respuesta y no se exige. Una visita completa rechaza cambios nuevos.

Los siete destinos de condición que no eran campos no están en la base: la importación no los inventó. La pantalla los muestra solo si la copia de la visita los trae en `pendientes`.

Cada ArrayField se muestra como una sección con Agregar registro, los subcampos de la plantilla y Eliminar registro. Guardar vuelve a leer la visita, así que las filas se recuperan. Una visita completa no acepta cambios.
