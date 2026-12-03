import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { sincronizarScreening } from "../functions/screening.js"

initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" })
const db = getFirestore()
const api = atender(db, getStorage().bucket())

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

test("el cruce de Screening queda en el centro y no entrega datos ambiguos", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  assert.equal((await api(coordA, { operacion: "screening.sincronizar", centroId: "centro-a" })).filas, 4)
  assert.equal((await api(coordB, { operacion: "screening.sincronizar", centroId: "centro-b" })).filas, 1)
  assert.equal((await db.doc("centros/centro-a/conexiones/screening").get()).data().planilla, "Screening ficticio A")
  assert.equal((await db.doc("centros/centro-b/conexiones/screening").get()).data().planilla, "Screening ficticio B")
  const unica = await api(coordA, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })
  const ambigua = await api(coordA, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-003" })
  const ninguna = await api(coordA, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-002" })
  const revision = await api(coordA, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-004" })
  assert.equal(unica.estado, "coincidencia única")
  assert.equal(unica.telefono, "1100000001")
  assert.equal(ambigua.estado, "coincidencia ambigua")
  assert.equal(ambigua.telefono, undefined)
  assert.equal(ninguna.estado, "sin coincidencia")
  assert.equal(revision.estado, "registro pendiente de revisión")
  assert.equal(revision.nacimiento, undefined)
  const consulta = await api(await tokenDe("consulta-a"), { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })
  assert.equal(consulta.estado, "coincidencia única")
  assert.equal(consulta.telefono, undefined)
  assert.equal(consulta.domicilio, undefined)
  assert.equal(consulta.nacimiento, undefined)
  assert.equal((await api(coordA, { operacion: "screening.resolver", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-003", filaId: "a-2" })).motivo, "resuelta")
  const resuelta = await api(coordA, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-003" })
  assert.equal(resuelta.estado, "coincidencia única")
  assert.equal(resuelta.telefono, "1100000003")
  assert.equal((await api(coordB, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })).permitido, false)
  const antes = (await db.collection("centros/centro-a/screening-filas").get()).size
  const fallo = await sincronizarScreening(db, async () => { throw new Error("fuente") })({ uid: "coord-a" }, { centroId: "centro-a" })
  assert.equal(fallo.conservada, true)
  assert.equal((await db.collection("centros/centro-a/screening-filas").get()).size, antes)
  const eventos = await db.collection("centros/centro-a/auditoria").get()
  assert.equal(eventos.docs.some(documento => documento.data().accion === "sincronización de screening"), true)
  assert.equal(eventos.docs.every(documento => documento.data().telefono === undefined && documento.data().nacimiento === undefined && documento.data().domicilio === undefined), true)
})
