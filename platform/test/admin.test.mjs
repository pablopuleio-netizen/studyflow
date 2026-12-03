import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { modificarAuditoria, registrarAuditoria } from "../functions/index.js"
import { guardarArchivo, leerArchivo } from "../functions/archivos.js"

const app = initializeApp({
  projectId: process.env.GCLOUD_PROJECT || "studyflow-rules-test",
  storageBucket: "studyflow-rules-test.appspot.com",
})
const db = getFirestore(app)
const bucket = getStorage(app).bucket()

test.before(async () => {
  await db.doc("centros/centro-a/miembros/user-a").set({ centroId: "centro-a", roles: ["coordinador"], activo: true, hasta: null })
  await db.doc("centros/centro-b/miembros/user-b").set({ centroId: "centro-b", roles: ["medico"], activo: true, hasta: null })
})

test("Admin SDK solo agrega auditoría y no la modifica", async () => {
  const alta = await registrarAuditoria(db)({ uid: "user-a" }, { centroId: "centro-a", accion: "archivo ficticio", operacion: "create" })
  assert.equal(alta.permitido, true)
  const antes = (await db.doc(`centros/centro-a/auditoria/${alta.id}`).get()).data().accion
  const cambio = await modificarAuditoria()({ uid: "raiz", platformAdmin: true }, { operacion: "delete" })
  assert.equal(cambio.permitido, false)
  const despues = (await db.doc(`centros/centro-a/auditoria/${alta.id}`).get()).data().accion
  assert.equal(despues, antes)
  const ajena = await registrarAuditoria(db)({ uid: "user-a" }, { centroId: "centro-b", accion: "cruce", operacion: "create" })
  assert.equal(ajena.permitido, false)
})

test("la función guarda y lee un archivo del centro propio", async () => {
  const guardar = guardarArchivo(db, bucket)
  const leer = leerArchivo(db, bucket)
  const escrito = await guardar({ uid: "user-a" }, { centroId: "centro-a", nombre: "nota.txt", contenido: "texto ficticio" })
  assert.equal(escrito.permitido, true)
  assert.equal(escrito.ruta, "centros/centro-a/operacion/nota.txt")
  const leido = await leer({ uid: "user-a" }, { centroId: "centro-a", nombre: "nota.txt" })
  assert.equal(leido.contenido, "texto ficticio")
})

test("nadie escribe archivos de otro centro ni el superadministrador", async () => {
  const guardar = guardarArchivo(db, bucket)
  const leer = leerArchivo(db, bucket)
  assert.equal((await guardar({ uid: "user-a" }, { centroId: "centro-b", nombre: "nota.txt", contenido: "no" })).permitido, false)
  assert.equal((await leer({ uid: "user-b" }, { centroId: "centro-a", nombre: "nota.txt" })).permitido, false)
  assert.equal((await leer({ uid: "raiz", platformAdmin: true }, { centroId: "centro-a", nombre: "nota.txt" })).permitido, false)
  assert.equal((await guardar({ uid: "user-b" }, { centroId: "centro-b", nombre: "nota.txt", contenido: "medico" })).motivo, "el rol no incluye el permiso")
})
