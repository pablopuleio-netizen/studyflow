# Informe de preparación DEV

Fecha: 30/11/2026. No se creó ningún proyecto, no se vinculó facturación y no se desplegó nada.

## Qué está listo en el repositorio

- Alias `dev` → `studyflow-dev` en `platform/.firebaserc`. TEST y PROD figuran aparte y no entran en este paso.
- Región prevista: `southamerica-east1` (São Paulo). Firestore en modo nativo, una sola región, no el multirregión `nam5`.
- Reglas de Firestore: el navegador no lee ni escribe clínico, auditoría, archivos ni el resto del centro. Un miembro vigente puede leer la ficha del centro. El superadministrador puede leer esa ficha y no las colecciones clínicas.
- Reglas de Storage: toda lectura y escritura del cliente queda en falso. Los archivos pasan por Functions.
- Índices compuestos: `screening-filas` e `historico`, por protocolo y participante.
- `datosClinicosPermitidos` sigue en falso. DEV no carga pacientes.

## Qué frena el despliegue, sin facturar

1. Cloud Functions, Cloud Build, Artifact Registry y Eventarc piden el plan Blaze. No se habilitan.
2. Los identificadores `studyflow-dev`, `studyflow-test` y `studyflow-prod` no se comprobaron: la sesión de gcloud no es `studyflow.cloud@gmail.com` y no se inició un login.

`functions/package.json` declara `firebase-admin` 13.4.0 y `firebase-functions` 6.4.0. La función HTTP se llama `api`, región `southamerica-east1`. Acepta POST con Bearer. Un origen de navegador que no esté en la lista local recibe 403. Sin token, 401. La operación desconocida, 404. El acceso a otro centro, 403. Los controles de membresía y rol siguen dentro de cada operación, con datos clínicos deshabilitados.

El despliegue futuro, todavía no autorizado, sería `firebase deploy --only functions:api --project studyflow-dev` después de Blaze. En local se prueba con el emulador, sin desplegar.

## Costos potenciales

No hay cargo por este informe. Crear el proyecto vacío no pide tarjeta. Auth, Firestore y Storage de un DEV sin pacientes entran en el nivel gratuito mientras el uso sea el de prueba.

El primer costo aparece al habilitar Functions. El cargo habitual es el de Cloud Build en cada despliegue, no un mínimo mensual. No se contrata ahora y no se ingresa una tarjeta. El número exacto se pide cuando exista la cuenta de facturación.

## Dependencias antes de crear el proyecto

- Login interactivo de `studyflow.cloud@gmail.com` en gcloud y en Firebase.
- Rol `roles/resourcemanager.projectCreator`.
- Comprobar que `studyflow-dev` responde `NOT_FOUND`. Si está ocupado, se elige otro identificador y se cambia el alias.
- Confirmación de que este paso no vincula facturación.

## Pasos que siguen pendientes

1. Autorización expresa para crear solo el proyecto `studyflow-dev`.
2. Firestore nativo en `southamerica-east1`.
3. Publicar reglas e índices. No cargar datos reales.
4. Dejar Functions, Blaze y las fuentes reales para otra autorización.
5. Recién ahí, las pruebas de humo de `platform/pruebas-post-despliegue.md`.

## Respaldo

DEV, cuando exista, guarda solo datos ficticios. La copia con retención bloqueada y la restauración trimestral a un proyecto vacío siguen siendo de PROD y no se crean ahora. El respaldo local de prueba sigue siendo `platform/prueba/respaldo-historico.json`.

## Checklist previo a producción

Está en `platform/checklist-seguridad-prod.md`. PROD no se prepara en este paso.
