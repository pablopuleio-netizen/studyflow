# Cuentas de servicio previstas

No se crea ninguna cuenta en esta etapa y no se cambia IAM.

Cuando se autorice cada proyecto, la función `api` correrá con una cuenta de servicio propia de ese proyecto. DEV, TEST y PROD no comparten la cuenta. Esa cuenta no será owner ni editor del proyecto. Podrá leer y escribir Firestore y Storage solo de su proyecto, verificar tokens de Authentication y leer los secretos de su propio Secret Manager. No podrá borrar la colección de auditoría ni ver los proyectos vecinos. Las credenciales no se copian al frontend ni al repositorio. El proceso local sigue usando el emulador y no esas cuentas.
