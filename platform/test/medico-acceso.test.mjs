import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"

initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" })
const db = getFirestore()
const api = atender(db, getStorage().bucket())

test("medico-a entra como user-a y solo consulta agenda y horarios", { concurrency: false }, async () => {
  await db.doc("centros/centro-a").set({ nombre: "Centro ficticio A", activo: true, ficticio: true })
  await db.doc("centros/centro-a/miembros/user-a").set({ centroId: "centro-a", roles: ["medico"], activo: true, hasta: null })
  try {
    await getAuth().createUser({ uid: "user-a", email: "medico-a@ejemplo.local", password: "ficticio-local" })
  } catch (error) {
    if (error.code !== "auth/uid-already-exists" && error.code !== "auth/email-already-exists") throw error
  }
  const ingreso = await fetch(`http://${process.env.FIREBASE_AUTH_EMULATOR_HOST}/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=demo`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email: "medico-a@ejemplo.local", password: "ficticio-local", returnSecureToken: true }),
  })
  const sesion = await ingreso.json()
  assert.equal(sesion.localId, "user-a")
  const token = `Bearer ${sesion.idToken}`
  assert.equal((await api(token, { operacion: "permisos.validar", centroId: "centro-a", permiso: "agenda.ver" })).permitido, true)
  assert.equal((await api(token, { operacion: "permisos.validar", centroId: "centro-a", permiso: "horarios.ver" })).permitido, true)
  assert.equal((await api(token, { operacion: "agenda.listar", centroId: "centro-a", fecha: "2099-01-01" })).permitido, true)
  assert.equal((await api(token, { operacion: "horarios.consultar", centroId: "centro-a", fecha: "2099-01-01", citaId: "ficticio-A-1" })).motivo, "la cita no está en la agenda")
  assert.equal((await api(token, { operacion: "permisos.validar", centroId: "centro-a", permiso: "horarios.asignar" })).permitido, false)
  assert.equal((await api(token, { operacion: "horarios.guardar", centroId: "centro-a", fecha: "2099-01-01", citaId: "ficticio-A-1", horarios: [] })).motivo, "el rol no incluye el permiso")
  assert.equal((await api(token, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha: "2099-01-01" })).permitido, false)
  assert.equal((await db.collection("centros/centro-a/miembros").where("roles", "array-contains", "medico").get()).size, 1)
})
