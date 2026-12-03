# Pruebas posteriores al despliegue de DEV

No se ejecutan hasta que el proyecto exista. No usan pacientes ni fuentes reales.

1. Confirmar el proyecto activo: `studyflow-dev`, región `southamerica-east1`.
2. Con un usuario de prueba del centro A, leer la ficha del centro y comprobar que Firestore rechaza `agenda`, `historico`, `auditoria` y `screening-filas`.
3. Con el superadministrador, leer la ficha y comprobar que la colección clínica sigue rechazada.
4. Subir y bajar un archivo desde el cliente. Storage debe rechazar ambos.
5. Crear dos centros ficticios por la función, cuando Functions esté autorizada. El coordinador de A no lista la agenda de B.
6. Importar una medición ficticia, repetir el mismo valor y corregirlo. La versión 1 sigue presente y la auditoría no contiene el valor.
7. Confirmar que `datosClinicosPermitidos` sigue en falso.
8. No apuntar Calendar, Drive ni Alpha a cuentas reales.
