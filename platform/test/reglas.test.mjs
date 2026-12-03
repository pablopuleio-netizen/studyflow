import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"
import { assertFails, assertSucceeds, initializeTestEnvironment } from "@firebase/rules-unit-testing"
import { deleteDoc, doc, getDoc, setDoc, updateDoc } from "firebase/firestore"
import { getBytes, ref, uploadString } from "firebase/storage"
import { decidirAcceso, decidirAuditoria } from "../functions/autorizacion.js"

const raiz = new URL("..", import.meta.url)
const reglas = readFileSync(new URL("firestore.rules", raiz), "utf8")
const storage = readFileSync(new URL("storage.rules", raiz), "utf8")
const entornos = JSON.parse(readFileSync(new URL("entornos.json", raiz), "utf8"))

let entorno

test.before(async () => {
  entorno = await initializeTestEnvironment({
    projectId: "studyflow-rules-test",
    firestore: { rules: reglas, host: "127.0.0.1", port: 8080 },
    storage: { rules: storage, host: "127.0.0.1", port: 9199 },
  })
  await entorno.withSecurityRulesDisabled(async (contexto) => {
    const db = contexto.firestore()
    await setDoc(doc(db, "centros/centro-a"), { nombre: "Centro ficticio A" })
    await setDoc(doc(db, "centros/centro-b"), { nombre: "Centro ficticio B" })
    await setDoc(doc(db, "centros/centro-a/miembros/user-a"), { activo: true, hasta: null, roles: ["medico"] })
    await setDoc(doc(db, "centros/centro-a/miembros/consulta-a"), { activo: true, hasta: null, roles: ["consulta"] })
    await setDoc(doc(db, "centros/centro-a/miembros/ajeno"), { activo: true, hasta: null, roles: ["visitante"] })
    await setDoc(doc(db, "centros/centro-a/agenda/2099-01-01/citas/f-1"), { centroId: "centro-a" })
    await setDoc(doc(db, "centros/centro-a/historico/m-1"), { centroId: "centro-a" })
    await setDoc(doc(db, "centros/centro-b/miembros/user-b"), { activo: true, hasta: null, roles: ["coordinador"] })
    await setDoc(doc(db, "centros/centro-a/clinico/caso-1"), { ficticio: true })
    await setDoc(doc(db, "centros/centro-b/clinico/caso-1"), { ficticio: true })
    await setDoc(doc(db, "centros/centro-a/auditoria/evento-1"), { accion: "alta" })
    await setDoc(doc(db, "centros/centro-a/conexiones/calendar"), { secreto: "projects/studyflow-dev/secrets/centro-a-calendar" })
  })
})

test.after(async () => {
  await entorno?.cleanup()
})

test("Firestore aísla los dos centros ficticios", async () => {
  const a = entorno.authenticatedContext("user-a").firestore()
  await assertSucceeds(getDoc(doc(a, "centros/centro-a")))
  await assertSucceeds(getDoc(doc(a, "centros/centro-a/miembros/user-a")))
  await assertFails(getDoc(doc(a, "centros/centro-b")))
  await assertFails(getDoc(doc(a, "centros/centro-b/miembros/user-b")))
  await assertFails(getDoc(doc(a, "centros/centro-b/clinico/caso-1")))
  await assertFails(getDoc(doc(entorno.unauthenticatedContext().firestore(), "centros/centro-a")))
})

test("los cuatro roles leen su ficha y un rol desconocido no", async () => {
  const consulta = entorno.authenticatedContext("consulta-a").firestore()
  const ajeno = entorno.authenticatedContext("ajeno").firestore()
  await assertSucceeds(getDoc(doc(consulta, "centros/centro-a")))
  await assertFails(getDoc(doc(consulta, "centros/centro-b")))
  await assertFails(getDoc(doc(ajeno, "centros/centro-a")))
  await assertFails(getDoc(doc(consulta, "centros/centro-a/agenda/2099-01-01/citas/f-1")))
  await assertFails(getDoc(doc(consulta, "centros/centro-a/historico/m-1")))
  await assertFails(getDoc(doc(consulta, "centros/centro-a/miembros/user-a")))
})

test("el cliente no lee ni escribe datos clínicos ni la conexión", async () => {
  const a = entorno.authenticatedContext("user-a").firestore()
  await assertFails(getDoc(doc(a, "centros/centro-a/clinico/caso-1")))
  await assertFails(setDoc(doc(a, "centros/centro-a/clinico/caso-2"), { ficticio: true }))
  await assertFails(getDoc(doc(a, "centros/centro-a/conexiones/calendar")))
  await assertFails(setDoc(doc(a, "centros/centro-a"), { nombre: "otro" }))
})

test("la auditoría no se lee, no se modifica y no se elimina", async () => {
  const plataforma = entorno.authenticatedContext("raiz", { platformAdmin: true }).firestore()
  const medico = entorno.authenticatedContext("user-a").firestore()
  for (const db of [plataforma, medico]) {
    await assertFails(getDoc(doc(db, "centros/centro-a/auditoria/evento-1")))
    await assertFails(updateDoc(doc(db, "centros/centro-a/auditoria/evento-1"), { accion: "cambio" }))
    await assertFails(deleteDoc(doc(db, "centros/centro-a/auditoria/evento-1")))
    await assertFails(setDoc(doc(db, "centros/centro-a/auditoria/evento-2"), { accion: "alta directa" }))
  }
  assert.equal(decidirAuditoria("update").permitido, false)
  assert.equal(decidirAuditoria("delete").permitido, false)
})

test("el superadministrador ve la ficha del centro y no la clínica", async () => {
  const raiz = entorno.authenticatedContext("raiz", { platformAdmin: true }).firestore()
  await assertSucceeds(getDoc(doc(raiz, "centros/centro-a")))
  await assertSucceeds(getDoc(doc(raiz, "centros/centro-b")))
  await assertFails(getDoc(doc(raiz, "centros/centro-a/clinico/caso-1")))
  await assertFails(getDoc(doc(raiz, "centros/centro-b/clinico/caso-1")))
  assert.equal(decidirAcceso({ auth: { uid: "raiz", platformAdmin: true }, centroPedido: "centro-a", membresia: null, permiso: "agenda.ver" }).permitido, false)
  assert.equal(decidirAcceso({ auth: { uid: "raiz", platformAdmin: true }, centroPedido: null, membresia: null, permiso: "centro.crear" }).permitido, true)
})

test("Storage niega los archivos de ambos centros", async () => {
  const a = entorno.authenticatedContext("user-a").storage()
  const raiz = entorno.authenticatedContext("raiz", { platformAdmin: true }).storage()
  await assertFails(uploadString(ref(a, "centros/centro-a/notas.txt"), "ficticio"))
  await assertFails(getBytes(ref(a, "centros/centro-b/notas.txt")))
  await assertFails(getBytes(ref(raiz, "centros/centro-a/notas.txt")))
})

test("DEV, TEST y PROD no comparten proyecto ni habilitan clínica", () => {
  const ids = Object.values(entornos.proyectos)
  assert.equal(new Set(ids).size, 3)
  assert.deepEqual(ids, ["studyflow-dev", "studyflow-test", "studyflow-prod"])
  assert.equal(entornos.prod.datosClinicosPermitidos, false)
  assert.equal(entornos.frontend.acopladoAlBackend, false)
  const rc = JSON.parse(readFileSync(new URL(".firebaserc", raiz), "utf8"))
  assert.deepEqual(rc.projects, entornos.proyectos)
})
