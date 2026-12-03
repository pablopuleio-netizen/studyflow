# Inventario para DEV, TEST y PROD

Nada de esta lista está creado ni facturado. La región prevista es `southamerica-east1`. La cuenta prevista es `studyflow.cloud@gmail.com`. Los identificadores `studyflow-dev`, `studyflow-test` y `studyflow-prod` no están reservados todavía.

## En los tres entornos

- Proyecto de Google Cloud distinto, sin compartir Firestore ni Storage.
- Firebase Authentication.
- Cloud Firestore en modo nativo.
- Cloud Storage para archivos del centro, con las reglas que niegan al navegador.
- Cloud Functions de 2ª generación para `atender`. Al desplegarse habilitan Cloud Build, Artifact Registry y Eventarc.
- Secret Manager para la referencia de cada adaptador. El secreto no se guarda en el documento de conexión.
- Cuenta de servicio de las funciones, distinta de la cuenta de un administrador humano.
- Reglas de Firestore y Storage publicadas desde `platform/`.
- Índices compuestos de `screening-filas` e `historico`.

## Solo DEV

- Datos ficticios. Sin pacientes.
- Facturación en el mínimo necesario para Functions. No es el entorno clínico.
- El frontend sigue desacoplado y no hace falta Firebase Hosting para esta etapa.

## Solo TEST

- Misma forma que DEV, con otro proyecto y otros usuarios de prueba.
- Sirve para la prueba de restauración, nunca encima de PROD.

## Solo PROD

- Sigue con `datosClinicosPermitidos` en falso hasta la validación legal.
- Exportación diaria.
- Bucket de respaldo en un proyecto distinto, con retención bloqueada.
- Ningún rol de superadministrador con lectura de colecciones clínicas.
- La restauración de prueba va a un proyecto vacío, una vez por trimestre.

## Fuera de este inventario

- PostgreSQL de CEMEDIC.
- Calendar, Drive, Screening y Alpha reales.
- Una pasarela de pago. No hay facturación de StudyFlow como producto.
