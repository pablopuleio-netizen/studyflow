import assert from "node:assert/strict"
import { mkdirSync, writeFileSync } from "node:fs"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { htmlHoja } from "../functions/hoja-html.js"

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

test("cada centro guarda su hoja de trabajo y no la mezcla", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "medico-a", rol: "medico" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "medico-b", rol: "medico" })
  const medicoA = await tokenDe("medico-a")
  const base = { fecha: "2099-01-01", medico: "Médico ficticio", consentimientoInicio: "08:10", consentimientoFin: "08:25", ta1Hora: "08:40", ta3Hora: "08:48", ecgHora: "09:05", laboratorioHora: "09:20", ecgOpcion: "Normal", fsh: "No", embarazo: "No" }
  const guardada = await api(medicoA, { operacion: "hojas.guardar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", ...base, altura: "170", peso: "70", imc: "24.2", cintura1: "80", cintura2: "81", observaciones: "Sin novedad ficticia" })
  assert.equal(guardada.hoja.estado, "Borrador de prueba")
  assert.equal(guardada.hoja.centroNombre, "Centro ficticio A")
  assert.equal(guardada.hoja.version, 1)
  assert.equal((await api(medicoA, { operacion: "hojas.guardar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", ...base, ta2Hora: "08:44" })).motivo, "la segunda toma no lleva horario")
  assert.equal((await api(medicoA, { operacion: "hojas.guardar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", ...base, ta1Hora: "8:40" })).motivo, "primera toma debe ser HH:MM")
  const otra = await api(await tokenDe("coord-a"), { operacion: "hojas.guardar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", ...base, peso: "71", configuracion: { encabezado: "Centro ficticio A · sede 1" } })
  assert.equal(otra.hoja.version, 2)
  assert.equal(otra.hoja.centroNombre, "Centro ficticio A · sede 1")
  const leida = await api(medicoA, { operacion: "hojas.leer", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })
  assert.equal(leida.hoja.peso, "71")
  const deB = await api(await tokenDe("medico-b"), { operacion: "hojas.guardar", centroId: "centro-b", protocolo: "OTRO FICTICIO", participanteId: "FB-001", visita: "V3", ...base, ecgOpcion: "No evaluable" })
  assert.equal(deB.hoja.centroNombre, "Centro ficticio B")
  assert.equal((await api(medicoA, { operacion: "hojas.leer", centroId: "centro-b", protocolo: "OTRO FICTICIO", participanteId: "FB-001", visita: "V3" })).permitido, false)
  assert.equal((await api(await tokenDe("consulta-a"), { operacion: "hojas.guardar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })).permitido, false)
  const eventos = await db.collection("centros/centro-a/auditoria").where("accion", "==", "guardado de hoja de trabajo").get()
  assert.equal(eventos.size >= 2, true)
  assert.equal(eventos.docs.every(documento => documento.data().peso === undefined), true)
  mkdirSync(new URL("../prueba/salida/", import.meta.url), { recursive: true })
  writeFileSync(new URL("../prueba/salida/hoja-centro-a.html", import.meta.url), htmlHoja(leida.hoja))
  writeFileSync(new URL("../prueba/salida/hoja-centro-b.html", import.meta.url), htmlHoja(deB.hoja))
})
