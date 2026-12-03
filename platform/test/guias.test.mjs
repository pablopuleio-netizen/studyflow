import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { sincronizarGuias } from "../functions/guias.js"

initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" })
const db = getFirestore()
const api = atender(db, getStorage().bucket())
const fecha = "2099-01-01"

async function tokenDe(uid, claims = {}) {
  try { await getAuth().createUser({ uid, email: `${uid}@ejemplo.local` }) } catch { /* ya existe */ }
  if (claims.platformAdmin) await getAuth().setCustomUserClaims(uid, { platformAdmin: true })
  const custom = await getAuth().createCustomToken(uid)
  const respuesta = await fetch(`http://${process.env.FIREBASE_AUTH_EMULATOR_HOST}/identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key=demo`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: custom, returnSecureToken: true }),
  })
  return `Bearer ${(await respuesta.json()).idToken}`
}

test("cada centro vincula sus guías ficticias sin mezclarlas ni inventar procedimientos", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  assert.equal((await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })).guias, 1)
  assert.equal((await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })).guias, 1)
  assert.equal((await db.collection("centros/centro-a/guias").get()).size, 1)
  assert.equal((await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })).guias, 3)
  const vinculada = await api(coordA, { operacion: "guias.resolver", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  const sinGuia = await api(coordA, { operacion: "guias.resolver", centroId: "centro-a", fecha, citaId: "ficticio-A-2" })
  assert.deepEqual(vinculada.procedimientos, ["Signos vitales ficticios", "Extracción ficticia"])
  assert.equal(vinculada.estado, "Guía vinculada")
  assert.equal(sinGuia.estado, "Visita sin guía en Drive")
  assert.deepEqual(sinGuia.procedimientos, [])
  const ambigua = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(ambigua.estado, "Guía pendiente de validación")
  assert.deepEqual(ambigua.procedimientos, [])
  const confirmada = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.equal(confirmada.estado, "Alias confirmado")
  assert.deepEqual(confirmada.procedimientos, ["ECG ficticio"])
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })).permitido, false)
  await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-otro").set({ centroId: "centro-a", protocolo: "OTRO FICTICIO", visita: "V1", participante: "Participante ficticio" })
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-a", fecha, citaId: "ficticio-otro" })).estado, "Protocolo sin vincular")
  const antes = (await db.doc("centros/centro-a/guias/archivo-a").get()).data().codigo
  const fallo = await sincronizarGuias(db, async () => { throw new Error("drive") })({ uid: "coord-a" }, { centroId: "centro-a" })
  assert.equal(fallo.conservada, true)
  assert.equal((await db.doc("centros/centro-a/guias/archivo-a").get()).data().codigo, antes)
})
