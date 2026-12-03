# Diferencias entre el StudyFlow operativo y la plataforma nueva

Registro vivo. No se borra una función del sistema actual sin aprobación. El sistema de CEMEDIC no se toma como especificación cerrada.

## Se conserva

- Agenda desde Calendar, logística aparte, lista diaria, carátulas y hojas de trabajo.
- Cobertura de Drive con los estados ya definidos: sin vincular, sin guía, pendiente, alias confirmado y guía vinculada.
- Screening por protocolo e identificador, con ambigüedad sin datos personales.
- Alpha solo de lectura, cola por visita e histórico de mediciones verificadas.
- Aislamiento por centro y auditoría de las acciones.

## No se copia como defecto

- La identidad por encabezado `X-Usuario-Id` no pasa a la plataforma nueva.
- Los calendarios, la planilla y los tokens fijos de CEMEDIC no quedan en el código.
- El teléfono no se muestra a quien no tiene permiso de identidad. El domicilio y la fecha de nacimiento quedan en la misma regla.
- La segunda toma de tensión no tiene horario.
- No se guarda el texto libre de la evolución.
- Una guía ambigua no inventa procedimientos.

## Pendiente de decisión

- Llegada, laboratorio, ECG y pasos de la visita todavía no están en el backend nuevo.
- FSH, embarazo y las cuatro opciones de ECG no entran todavía al cruce con Alpha.
- El histórico nuevo no reproduce el filtro por el código de protocolo mal leído en importaciones viejas.
- Una corrección de medición abre una versión nueva. La anterior queda inmutable. El documento vigente solo apunta al número de versión.
- Cada cambio de guía abre una versión. Repetir la misma resolución no abre otra. Una carátula solo se emite si el estado de la guía es vinculada o alias confirmado y la versión vigente tiene procedimientos.
- La sección se asocia por su alias a la visita. `b1-v1` confirma la V1 de ese centro. La V2 de centro-b, FB-002, usa el archivo `archivo-b-v2`. La V2 de centro-a, FA-002, no tiene sección y queda sin guía. Son escenarios distintos. Sincronizar de nuevo no borra un alias confirmado si el archivo, la sección y los procedimientos no cambiaron.
- En la lista, las visitas telefónicas quedan al final del grupo de su médico. El centro ficticio C agrega tres médicos y dos protocolos sin cambiar los centros A y B.
- La impresión de la jornada usa el centro y la fecha elegidos. Omite una cita sin participante. El documento `f-1` del centro A quedó de una prueba de reglas y no forma parte de la jornada.
- La impresión de un médico reutiliza esa jornada y deja solo sus visitas. Las telefónicas siguen al final de su bloque.
- Los horarios de cada procedimiento se guardan por cita y participante. No modifican el calendario ni la guía. El médico los consulta y no los edita.
- El selector de sección muestra solo la resolución de la visita elegida. La carátula guarda su propio número y, aparte, la versión vigente de la guía usada para emitirla. Si esa versión ya no es la vigente, la emisión se rechaza.
- Publicar la hoja de trabajo y la carátula conjunta sigue deshabilitado hasta una decisión explícita.
