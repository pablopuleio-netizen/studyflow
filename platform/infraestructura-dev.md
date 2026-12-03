# Infraestructura prevista para DEV

Solo diseño. No se creó ninguna cuenta, no se cambió IAM y no se desplegó. `.firebaserc` sigue en `studyflow-dev`, no en `studyflow-dev-49e37`.

## Proyectos

DEV, TEST y PROD son tres proyectos. No comparten Firestore, Storage, Authentication, Secret Manager ni la cuenta que ejecuta `api`. El piloto `centros/cemedic` vive en DEV y no se copia a los otros. TEST sirve para restaurar una copia. PROD sigue con datos clínicos deshabilitados.

## Cuenta de servicio

Cada proyecto tendrá una cuenta de ejecución de Cloud Functions, creada por Google al publicar `api`. No se descarga una clave JSON. La función recibe la identidad del entorno. En la laptop solo corre el emulador. Si no está el emulador ni Cloud Run, el proceso no inicia el Admin SDK.

Esa cuenta no es owner ni editor. En su proyecto puede usar Firestore y Storage, verificar tokens y leer los secretos cuyo nombre empiece por el centro. No puede borrar auditoría, ver los otros proyectos ni administrar IAM.

## Secretos

El documento `conexiones/{sistema}` guarda la ruta del secreto, por ejemplo `centros/cemedic/alpha`. El valor queda en Secret Manager de ese proyecto. No entra al repositorio, al frontend ni a la auditoría.

## Copias

DEV, cuando exista, solo tiene datos ficticios. La copia con retención bloqueada es de PROD y vive en un bucket de otro proyecto. Una vez por trimestre se restaura en un proyecto vacío, nunca encima de PROD ni de DEV.

## Despliegue gradual, todavía no autorizado

1. Confirmar el proyecto y la región `southamerica-east1`.
2. Publicar reglas de Firestore, índices y reglas de Storage. Sin pacientes.
3. Recién con Blaze autorizado, publicar la función `api`.
4. Correr `platform/pruebas-post-despliegue.md`.
5. Dejar TEST y PROD para otra autorización.

## Verificación posterior

La ficha del centro se lee con un miembro vigente. Agenda, histórico, auditoría y archivos siguen cerrados al navegador. El superadministrador no consulta el histórico. Un coordinador de otro centro recibe 403. `datosClinicosPermitidos` sigue en falso.
