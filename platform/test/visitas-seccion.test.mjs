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

function opcionesDe(cuerpo) {
  if (cuerpo?.candidatos?.length) return cuerpo.candidatos
  if (cuerpo?.seccionId) return [{ id: cuerpo.seccionId, archivoId: cuerpo.archivoId }]
  return []
}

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

test("cada visita ofrece solo sus secciones y la carátula registra la versión de la guía", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-visita", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-visita-b" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-visita-a" })
  await api(await tokenDe("admin-visita-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-visita-b", rol: "coordinador" })
  await api(await tokenDe("admin-visita-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-visita-a", rol: "coordinador" })
  const coordB = await tokenDe("coord-visita-b")
  const coordA = await tokenDe("coord-visita-a")
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })

  const porVisita = new Map()
  const primera = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  const segunda = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2" })
  porVisita.set("ficticio-B-1", opcionesDe(primera))
  porVisita.set("ficticio-B-2", opcionesDe(segunda))
  assert.deepEqual(porVisita.get("ficticio-B-1").map(seccion => seccion.id).sort(), ["b1-v1", "b2-v1"])
  assert.deepEqual(porVisita.get("ficticio-B-2").map(seccion => seccion.archivoId), ["archivo-b-v2"])
  assert.equal(porVisita.get("ficticio-B-1").some(seccion => seccion.id === "b-v2"), false)
  const otraVez = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  porVisita.set("ficticio-B-1", opcionesDe(otraVez))
  assert.equal(porVisita.get("ficticio-B-1").some(seccion => seccion.id === "b-v2"), false)

  assert.equal((await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b-v2" })).permitido, false)
  const confirmada = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.equal(confirmada.archivoId, "archivo-b1")
  assert.deepEqual(confirmada.candidatos.map(seccion => seccion.id).sort(), ["b1-v1", "b2-v1"])
  const seccionesDos = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2" })
  assert.deepEqual(seccionesDos.candidatos.map(seccion => seccion.id), ["b-v2"])
  const clave = encodeURIComponent("PROTOCOLO FICTICIO|V1")
  const historica = (await db.doc(`centros/centro-b/vinculos/${clave}/versiones/1`).get()).data()
  const preparada = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(preparada.caratula.versionGuia, confirmada.version)
  assert.deepEqual(preparada.caratula.procedimientos, ["ECG ficticio"])
  const emitida = await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })
  assert.equal(emitida.caratula.versionGuia, confirmada.version)
  assert.notEqual(emitida.caratula.version, emitida.caratula.versionGuia)
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  assert.deepEqual((await db.doc(`centros/centro-b/vinculos/${clave}/versiones/1`).get()).data(), historica)
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b-v2" })).permitido, false)
  const visitaDos = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-2" })
  assert.deepEqual(visitaDos.caratula.procedimientos, ["Llamada ficticia de seguimiento"])
  assert.notEqual(visitaDos.caratula.versionGuia, preparada.caratula.versionGuia)
})
