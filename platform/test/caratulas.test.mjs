import assert from "node:assert/strict"
import { mkdirSync, writeFileSync } from "node:fs"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { htmlCaratula } from "../functions/caratula-html.js"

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

test("las carátulas respetan la guía del centro y no se emiten sin validar", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-otro").set({ centroId: "centro-a", protocolo: "OTRO FICTICIO", visita: "V1", participanteId: "FA-009", medico: "Médico ficticio" })
  const vinculada = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  const sinVisita = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-2" })
  const sinProtocolo = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-otro" })
  const pendiente = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.deepEqual(vinculada.caratula.procedimientos, ["Signos vitales ficticios", "Extracción ficticia"])
  assert.equal(vinculada.caratula.archivoId, "archivo-a")
  assert.equal(sinVisita.caratula.estadoGuia, "Visita sin guía en Drive")
  assert.deepEqual(sinVisita.caratula.procedimientos, [])
  assert.equal(sinProtocolo.caratula.estadoGuia, "Protocolo sin vincular")
  assert.equal(pendiente.caratula.emitible, false)
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).permitido, false)
  await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  const confirmada = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.deepEqual(confirmada.caratula.procedimientos, ["ECG ficticio"])
  assert.equal(confirmada.caratula.estadoGuia, "Alias confirmado")
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-a", citaId: "ficticio-A-1" })).motivo, "emitida")
  assert.equal((await api(await tokenDe("consulta-a"), { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })).permitido, false)
  const segunda = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  assert.equal(segunda.caratula.version, 2)
  mkdirSync(new URL("../prueba/salida/", import.meta.url), { recursive: true })
  writeFileSync(new URL("../prueba/salida/caratula-centro-a.html", import.meta.url), htmlCaratula(vinculada.caratula))
  writeFileSync(new URL("../prueba/salida/caratula-centro-b.html", import.meta.url), htmlCaratula(confirmada.caratula))
})
