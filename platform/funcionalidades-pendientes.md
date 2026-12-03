# Funcionalidades pendientes

No se elimina nada del StudyFlow de CEMEDIC. Esto es lo que la plataforma nueva todavía no cubre.

## Del circuito operativo de CEMEDIC

- Llegada del participante y deshacer llegada.
- Pasos: laboratorio, ECG, consulta, regreso, IWRS, medicación aplicada y dispensada.
- Horarios de procedimientos de la visita, distintos de la hoja de trabajo.
- Recepción como pantalla.

## Clínicos, a propósito incompletos

- FSH y embarazo sérico están en la hoja y no se cruzan con Alpha.
- Las cuatro opciones de ECG están en la hoja. El histórico solo guarda la hora de ECG.
- Formularios de Alpha que no tienen correspondencia verificada no se importan.
- El texto de la evolución no se guarda. Es una decisión, no un olvido.
- El histórico no trae las importaciones viejas hechas con un código de protocolo incorrecto.

## Impresión

- La carátula y la hoja no se publican juntas.
- La hoja sigue en borrador de prueba. No hay estado aprobado.

## Plataforma

- Alta real de DEV, TEST y PROD.
- Autenticación institucional fuera del emulador.
- Secretos por centro en Secret Manager.
- Respaldo con copia independiente y prueba de restauración.
- El frontend de CEMEDIC no llama a `atender`.
