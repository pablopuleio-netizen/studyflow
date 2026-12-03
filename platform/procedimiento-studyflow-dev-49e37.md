# Procedimiento para studyflow-dev-49e37

No ejecutar este archivo hasta una autorización expresa. No cambia `.firebaserc`. El proyecto ya existe, con Firestore en `southamerica-east1` y el documento `centros/cemedic`. Authentication con correo y contraseña ya está habilitado.

Cada comando lleva `--project studyflow-dev-49e37`. No se usa el alias `dev` del repositorio, que sigue apuntando a `studyflow-dev`.

La cuenta que opera es `studyflow.cloud@gmail.com`, en una terminal interactiva. JDK 21 tiene que estar en `JAVA_HOME` si más adelante se publica la función. Este paso no lo hace.

## 0. Comprobar, sin crear

```
gcloud auth login studyflow.cloud@gmail.com
gcloud projects describe studyflow-dev-49e37
gcloud firestore databases describe --project studyflow-dev-49e37 --database "(default)"
```

Tiene que verse la región `southamerica-east1` y el documento `centros/cemedic` intacto. Si el describe falla, se detiene.

## 1. Identidad de ejecución

No se crea una clave JSON. Al publicar `api` más adelante, Cloud Functions asocia una cuenta de servicio del mismo proyecto. Hasta esa publicación no se crea la cuenta a mano.

Nombre previsto, solo cuando se autorice el alta: `studyflow-api@studyflow-dev-49e37.iam.gserviceaccount.com`.

## 2. Roles mínimos

Se otorgan sobre `studyflow-dev-49e37`, no sobre la organización y no sobre TEST ni PROD.

| Rol | Para qué |
|---|---|
| `roles/datastore.user` | Leer y escribir Firestore del proyecto. No administra la base ni las reglas. |
| `roles/storage.objectUser` | Leer y escribir objetos del bucket del proyecto. No borra el bucket ni cambia IAM. |
| `roles/secretmanager.secretAccessor` | Leer un secreto concreto. Se ata a cada secreto, no al proyecto entero. |
| `roles/logging.logWriter` | Escribir el registro de la función. No lee otros proyectos. |

No se otorga `owner`, `editor`, `iam.serviceAccountKeyAdmin` ni acceso a facturación. No se otorga nada que borre auditoría: las reglas y el código ya rechazan ese borrado, y esta cuenta no recibe un rol de administrador de Firestore.

## 3. Secret Manager

Recién cuando Blaze esté autorizado. Un secreto por conector y por centro, sin valor real en este paso.

```
gcloud secrets create cemedic-alpha --project studyflow-dev-49e37 --replication-policy=user-managed --locations=southamerica-east1
```

El documento `centros/cemedic/conexiones/alpha` guarda `secreto: centros/cemedic/alpha`. El valor no se escribe en Firestore ni en el repositorio. El accessor se concede solo sobre `cemedic-alpha`.

## 4. Reglas e índices

Esto puede vivir sin Blaze. Publica lo que ya está en el repositorio. No toca el documento `cemedic`.

```
firebase deploy --only firestore:rules,firestore:indexes,storage --project studyflow-dev-49e37
```

El directorio de trabajo es `platform/`. Antes, confirmar que `firestore.rules`, `storage.rules` y `firestore.indexes.json` son los del emulador que ya pasaron las 38 pruebas.

## 5. Verificar Firestore y Storage

Con un usuario de prueba, no con un paciente:

- Un miembro vigente de `cemedic` lee la ficha.
- Ese usuario no lee `centros/otro`.
- Nadie lee `historico`, `agenda`, `auditoria` ni `conexiones` desde el cliente.
- El superadministrador lee la ficha y no el histórico.
- Subir un archivo desde el cliente a `centros/cemedic/` falla.

## 6. Aislamiento en la nube

Después de que la función exista. Dos centros ficticios, `cemedic` y otro de prueba. El coordinador de uno llama agenda, histórico y archivos del otro. Todas tienen que responder 403. El script `inicializar-cemedic` no se corre contra la nube: el documento ya existe y el script solo admite el emulador.

## 7. Functions, después y con Blaze

No forma parte de la primera autorización.

```
gcloud services enable cloudfunctions.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com eventarc.googleapis.com run.googleapis.com --project studyflow-dev-49e37
firebase deploy --only functions:api --project studyflow-dev-49e37
```

La función se llama `api`, región `southamerica-east1`. Sin clave descargada. `datosClinicosPermitidos` sigue en falso.

## 8. Rollback

Si las reglas nuevas rechazan de más, se vuelve a publicar el archivo de reglas anterior guardado en git:

```
firebase deploy --only firestore:rules,storage --project studyflow-dev-49e37
```

usando el commit previo. No se borra `centros/cemedic`. Si la función falla, se deja la revisión anterior de Cloud Functions y no se redirige el cliente. No hay rollback que restaure encima de PROD: PROD no entra en este procedimiento.

## 9. Dependencias moderadas

Siguen 20 moderadas, 0 críticas y 0 altas.

En la función, vía `firebase-admin` 13.10.0: `uuid` 9.0.1, por Firestore y Storage. StudyFlow no llama a `uuid` con un buffer propio. `glob` y `minimatch` no cuelgan de `firebase-admin`.

En la CLI, vía `firebase-tools` 15.37.0: `archiver`, `glob`, `minimatch`, `rimraf` y `@opentelemetry/core` 1.30.1. No se empaquetan con `api`.

En el SDK de cliente, vía `firebase` 13.4.0: otra copia de OpenTelemetry, solo en el navegador. La API no la carga.

No se sube `firebase-admin` a la versión 14: `firebase-functions` 6 no la declara como compatible.
