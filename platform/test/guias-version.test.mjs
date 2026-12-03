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
const fecha = "2099-01-01"
const clave = encodeURIComponent("PROTOCOLO FICTICIO|V1")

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

function versionDe(centroId, numero) {
  return db.doc(`centros/${centroId}/vinculos/${clave}/versiones/${numero}`)
}

test("validación de guías, versiones y emisión quedan aisladas por centro", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-guia", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-guia-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-guia-b" })
  await api(await tokenDe("admin-guia-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-guia-a", rol: "coordinador" })
  await api(await tokenDe("admin-guia-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-guia-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-guia-a")
  const coordB = await tokenDe("coord-guia-b")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })

  const pendiente = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(pendiente.estado, "Guía pendiente de validación")
  assert.equal(pendiente.version, 1)
  assert.deepEqual(pendiente.procedimientos, [])
  const preparadaAmbigua = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(preparadaAmbigua.caratula.emitible, false)
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).permitido, false)

  const confirmada = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.equal(confirmada.estado, "Alias confirmado")
  assert.equal(confirmada.version, 2)
  const vigente = (await versionDe("centro-b", 2).get()).data()
  assert.equal(vigente.actorUid, "coord-guia-b")
  assert.equal(vigente.seccionId, "b1-v1")
  assert.equal(vigente.archivoId, "archivo-b1")
  assert.match(vigente.en, /^\d{4}-\d{2}-\d{2}T/)
  const preparada = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(preparada.caratula.emitible, true)
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).motivo, "emitida")

  const antes = (await versionDe("centro-b", 2).get()).data()
  await db.doc("centros/centro-b/guias/archivo-b1").update({
    secciones: [{ id: "b1-v1", alias: "V1", procedimientos: ["ECG ficticio revisado"] }],
  })
  const porProcedimiento = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.equal(porProcedimiento.version, 3)
  assert.deepEqual((await versionDe("centro-b", 2).get()).data(), antes)

  await db.doc("centros/centro-b/guias/archivo-b1").update({
    secciones: [{ id: "b1-v1-nueva", alias: "V1", procedimientos: ["ECG ficticio revisado"] }],
  })
  assert.equal((await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })).motivo, "la sección no corresponde a la visita")
  const porSeccion = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1-nueva" })
  assert.equal(porSeccion.version, 4)
  assert.deepEqual((await versionDe("centro-b", 2).get()).data(), antes)

  await db.doc("centros/centro-b/guias/archivo-b1").delete()
  await db.doc("centros/centro-b/guias/archivo-b3").set({
    centroId: "centro-b",
    archivoId: "archivo-b3",
    codigo: "PROTOCOLO FICTICIO",
    secciones: [{ id: "b3-v1", alias: "V1", procedimientos: ["ECG ficticio de otro archivo"] }],
  })
  const porArchivo = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(porArchivo.estado, "Guía pendiente de validación")
  assert.equal(porArchivo.version, 5)
  assert.equal((await versionDe("centro-b", 2).get()).data().archivoId, "archivo-b1")
  assert.equal((await versionDe("centro-b", 4).get()).data().estado, "Alias confirmado")

  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b3-v1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })).estado, "Guía vinculada")
})
