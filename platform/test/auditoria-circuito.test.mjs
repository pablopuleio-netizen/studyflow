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
const clave = (visita) => encodeURIComponent(`PROTOCOLO FICTICIO|${visita}`)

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

test("el circuito de guías, versiones y carátulas queda trazable por visita", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-auditoria", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-auditoria-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-auditoria-b" })
  await api(await tokenDe("admin-auditoria-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-auditoria-a", rol: "coordinador" })
  await api(await tokenDe("admin-auditoria-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-auditoria-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-auditoria-a")
  const coordB = await tokenDe("coord-auditoria-b")
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  const confirmada = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  const repetida = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.equal(repetida.version, confirmada.version)
  assert.deepEqual(confirmada.procedimientos, ["ECG ficticio"])
  const visitaDos = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b-v2" })
  assert.deepEqual(visitaDos.procedimientos, ["Llamada ficticia de seguimiento"])
  const lista = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  assert.equal(lista.filas.find(fila => fila.participanteId === "FB-001").procedimientosTexto, "ECG ficticio · Pendiente")
  assert.equal(lista.filas.find(fila => fila.participanteId === "FB-002").procedimientosTexto, "Llamada ficticia de seguimiento · Pendiente")

  const versionUno = (await db.doc(`centros/centro-b/vinculos/${clave("V1")}/versiones/${confirmada.version}`).get()).data()
  await db.doc("centros/centro-b/guias/archivo-b-v2").update({ secciones: [{ id: "b-v2", alias: "V2", procedimientos: ["Llamada ficticia corregida"] }] })
  const corregida = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b-v2" })
  assert.notEqual(corregida.version, visitaDos.version)
  assert.deepEqual((await db.doc(`centros/centro-b/vinculos/${clave("V1")}/versiones/${confirmada.version}`).get()).data(), versionUno)
  assert.equal((await db.doc(`centros/centro-b/vinculos/${clave("V2")}/versiones/${visitaDos.version}`).get()).data().procedimientos[0], "Llamada ficticia de seguimiento")

  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  const trasSync = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(trasSync.version, confirmada.version)
  assert.equal(trasSync.estado, "Alias confirmado")

  const preparada = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(typeof preparada.caratula.version, "number")
  assert.equal(preparada.caratula.versionGuia, confirmada.version)
  assert.ok(Object.hasOwn(preparada.caratula, "version") && Object.hasOwn(preparada.caratula, "versionGuia"))
  const emitida = await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })
  assert.equal(emitida.motivo, "emitida")
  const auditoria = await db.collection("centros/centro-b/auditoria").where("accion", "==", "emisión de carátula").get()
  const evento = auditoria.docs.map(documento => documento.data()).find(item => item.citaId === "ficticio-B-1")
  assert.equal(evento.vinculo, clave("V1"))
  assert.equal(evento.version, preparada.caratula.version)
  assert.equal(evento.versionGuia, confirmada.version)
  assert.equal(evento.archivoId, "archivo-b1")
  assert.equal(evento.seccionId, "b1-v1")

  const vieja = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-2" })
  await db.doc("centros/centro-b/guias/archivo-b-v2").update({ secciones: [{ id: "b-v2", alias: "V2", procedimientos: ["Llamada ficticia posterior"] }] })
  await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-2", seccionId: "b-v2" })
  assert.equal(vieja.caratula.versionGuia, corregida.version)
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-2" })).motivo, "la carátula no usa la versión vigente de la guía")

  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).permitido, false)
  assert.equal((await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b-v2" })).motivo, "la sección no corresponde a la visita")

  const historica = (await db.doc(`centros/centro-b/vinculos/${clave("V1")}/versiones/${confirmada.version}`).get()).data()
  assert.equal(historica.actorUid, "coord-auditoria-b")
  assert.match(historica.en, /^\d{4}-\d{2}-\d{2}T/)
  assert.equal(historica.archivoId, "archivo-b1")
  assert.equal(historica.seccionId, "b1-v1")
  assert.deepEqual(historica, versionUno)
})
