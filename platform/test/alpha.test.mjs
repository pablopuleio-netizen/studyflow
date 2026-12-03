import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { adaptadorFicticio } from "../functions/fuentes/alpha.js"
import { importarAlpha } from "../functions/alpha.js"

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

test("Alpha ficticio solo se lee y no cruza centros", { concurrency: false }, async () => {
  assert.equal(adaptadorFicticio().soloLectura, true)
  assert.equal(adaptadorFicticio().escribir, undefined)
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  const pedido = { protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", visitaOrigen: "alpha-v1" }
  assert.equal((await api(coordA, { operacion: "alpha.encolar", centroId: "centro-a", ...pedido })).motivo, "encolada")
  assert.equal((await api(coordA, { operacion: "alpha.encolar", centroId: "centro-a", ...pedido })).motivo, "reutilizada")
  assert.equal((await db.collection("centros/centro-a/cola").get()).size, 1)
  await api(coordA, { operacion: "hojas.guardar", centroId: "centro-a", ...pedido, fecha: "2099-01-01", medico: "Médico ficticio", consentimientoInicio: "08:10", ta1Hora: "08:30", ecgHora: "09:05", peso: "71" })
  const fallo = await importarAlpha(db, { soloLectura: true, async leer() { throw new Error("conexion") } })({ uid: "coord-a" }, { centroId: "centro-a", ...pedido })
  assert.equal(fallo.motivo, "error de conexión")
  assert.equal(fallo.reintentos, 1)
  const importada = await api(coordA, { operacion: "alpha.importar", centroId: "centro-a", ...pedido })
  assert.equal(importada.motivo, "importada")
  assert.equal(importada.discrepancias.some(item => item.campo === "ta1Hora" && item.tipo === "inconsistente"), true)
  assert.equal(importada.discrepancias.some(item => item.campo === "ecgHora" && item.tipo === "faltante"), true)
  assert.equal(importada.campos.includes("consentimientoInicio"), true)
  const suelta = await api(coordA, { operacion: "alpha.encolar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-009", visita: "V9", visitaOrigen: "alpha-v9" })
  assert.equal(suelta.motivo, "encolada")
  assert.equal((await api(coordA, { operacion: "alpha.importar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-009", visita: "V9", visitaOrigen: "alpha-v9" })).motivo, "no vinculable")
  assert.equal((await api(coordB, { operacion: "alpha.importar", centroId: "centro-a", ...pedido })).permitido, false)
  const deB = { protocolo: "OTRO FICTICIO", participanteId: "FB-010", visita: "V3", visitaOrigen: "alpha-b3" }
  await api(coordB, { operacion: "alpha.encolar", centroId: "centro-b", ...deB })
  const lecturaB = await api(coordB, { operacion: "alpha.importar", centroId: "centro-b", ...deB })
  assert.equal(lecturaB.motivo, "importada")
  assert.equal(lecturaB.campos.includes("consentimientoFin"), false)
  const eventos = await db.collection("centros/centro-a/auditoria").where("accion", "==", "importación de alpha").get()
  assert.equal(eventos.docs.every(documento => documento.data().ta1Hora === undefined && documento.data().peso === undefined), true)
  const agenda = await db.collection("centros/centro-a/agenda").get()
  assert.equal(agenda.size, 0)
})
