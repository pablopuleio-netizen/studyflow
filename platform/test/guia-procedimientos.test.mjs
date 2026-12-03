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
const authHost = process.env.FIREBASE_AUTH_EMULATOR_HOST
const clave = encodeURIComponent("PROTOCOLO FICTICIO|V1")

async function tokenDe(uid, claims = {}) {
  try { await getAuth().createUser({ uid, email: `${uid}@ejemplo.local` }) } catch { /* ya existe */ }
  if (claims.platformAdmin) await getAuth().setCustomUserClaims(uid, { platformAdmin: true })
  const custom = await getAuth().createCustomToken(uid)
  const respuesta = await fetch(`http://${authHost}/identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key=demo`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: custom, returnSecureToken: true }),
  })
  return `Bearer ${(await respuesta.json()).idToken}`
}

test("confirmar b1-v1 deja los procedimientos en la visita y en la versión vigente", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-proc", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-proc-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-proc-b" })
  await api(await tokenDe("admin-proc-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-proc-a", rol: "coordinador" })
  await api(await tokenDe("admin-proc-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-proc-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-proc-a")
  const coordB = await tokenDe("coord-proc-b")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })

  const antes = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  assert.equal(antes.filas.find(fila => fila.participanteId === "FB-001").procedimientosTexto, "Procedimientos de Drive sin cargar")
  const confirmada = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.deepEqual(confirmada.procedimientos, ["ECG ficticio"])
  const version1 = (await db.doc(`centros/centro-b/vinculos/${clave}/versiones/1`).get()).data()
  const version2 = (await db.doc(`centros/centro-b/vinculos/${clave}/versiones/${confirmada.version}`).get()).data()
  assert.equal(version1.estado, "Guía pendiente de validación")
  assert.deepEqual(version1.procedimientos, [])
  assert.equal(version2.estado, "Alias confirmado")
  assert.equal(version2.archivoId, "archivo-b1")
  assert.equal(version2.seccionId, "b1-v1")
  assert.deepEqual(version2.procedimientos, ["ECG ficticio"])
  assert.equal(version2.actorUid, "coord-proc-b")
  assert.match(version2.en, /^\d{4}-\d{2}-\d{2}T/)

  const listaB = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  const visita = listaB.filas.find(fila => fila.participanteId === "FB-001")
  const telefonica = listaB.filas.find(fila => fila.participanteId === "FB-002")
  assert.equal(visita.procedimientosTexto, "ECG ficticio · Pendiente")
  assert.equal(visita.guiaVersion, confirmada.version)
  assert.equal(telefonica.visita, "V2")
  assert.equal(telefonica.procedimientosTexto, "Llamada ficticia de seguimiento · Pendiente")
  assert.notEqual(telefonica.guiaVersion, visita.guiaVersion)
  const caratula = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(caratula.caratula.emitible, true)
  assert.deepEqual(caratula.caratula.procedimientos, ["ECG ficticio"])
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).motivo, "emitida")
  assert.deepEqual((await db.doc(`centros/centro-b/vinculos/${clave}/versiones/1`).get()).data(), version1)

  await db.doc(`centros/centro-a/agenda/${fecha}/citas/sin-procedimientos`).set({ centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", visita: "V9", participanteId: "FA-009", medico: "Médico ficticio" })
  const guiaA = (await db.doc("centros/centro-a/guias/archivo-a").get()).data()
  await db.doc("centros/centro-a/guias/archivo-a").set({ ...guiaA, secciones: [...guiaA.secciones, { id: "a-v9", alias: "V9", procedimientos: [] }] })
  const vacia = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "sin-procedimientos" })
  assert.equal(vacia.caratula.emitible, false)
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-a", citaId: "sin-procedimientos" })).permitido, false)

  const listaA = await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  assert.equal(listaA.filas.find(fila => fila.participanteId === "FA-001").procedimientosTexto.includes("Signos vitales ficticios"), true)
  const caratulaA = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  assert.deepEqual(caratulaA.caratula.procedimientos, ["Signos vitales ficticios", "Extracción ficticia"])
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-a", citaId: "ficticio-A-1" })).motivo, "emitida")
  assert.equal((await api(coordA, { operacion: "lista.armar", centroId: "centro-b", fecha })).permitido, false)
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })).permitido, false)
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-a", citaId: "ficticio-A-1" })).permitido, false)
  assert.equal((await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b1-v1" })).motivo, "la sección no corresponde a la visita")
  const repetida = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(repetida.version, confirmada.version)
  assert.equal(repetida.participanteId, "FB-001")
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  const segunda = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b-v2" })
  assert.equal(segunda.participanteId, "FB-002")
  assert.equal(segunda.visita, "V2")
  assert.equal(segunda.archivoId, "archivo-b-v2")
  assert.equal(segunda.seccionId, "b-v2")
  assert.deepEqual(segunda.procedimientos, ["Llamada ficticia de seguimiento"])
  const listaFinal = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  assert.equal(listaFinal.filas.find(fila => fila.participanteId === "FB-001").procedimientosTexto, "ECG ficticio · Pendiente")
  assert.equal(listaFinal.filas.find(fila => fila.participanteId === "FB-002").procedimientosTexto, "Llamada ficticia de seguimiento · Pendiente")
  const caratulaUno = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  const caratulaDos = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-2" })
  assert.deepEqual(caratulaUno.caratula.procedimientos, ["ECG ficticio"])
  assert.deepEqual(caratulaDos.caratula.procedimientos, ["Llamada ficticia de seguimiento"])
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-2" })).motivo, "emitida")
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-2" })).permitido, false)
  const versionUno = (await db.doc(`centros/centro-b/vinculos/${clave}/versiones/${confirmada.version}`).get()).data()
  await db.doc("centros/centro-b/guias/archivo-b-v2").update({ secciones: [{ id: "b-v2", alias: "V2", procedimientos: ["Llamada ficticia corregida"] }] })
  const corregida = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b-v2" })
  assert.deepEqual(corregida.procedimientos, ["Llamada ficticia corregida"])
  assert.notEqual(corregida.version, segunda.version)
  assert.deepEqual((await db.doc(`centros/centro-b/vinculos/${clave}/versiones/${confirmada.version}`).get()).data(), versionUno)
  const claveDos = encodeURIComponent("PROTOCOLO FICTICIO|V2")
  assert.equal((await db.doc(`centros/centro-b/vinculos/${claveDos}/versiones/${segunda.version}`).get()).data().procedimientos[0], "Llamada ficticia de seguimiento")
})
