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

test("el histórico guarda mediciones verificadas y no el texto de la evolución", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "medico-a", rol: "medico" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("admin-a")
  const pedido = { protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" }
  const primera = await api(coordA, { operacion: "historico.importar", centroId: "centro-a", ...pedido })
  const segunda = await api(coordA, { operacion: "historico.importar", centroId: "centro-a", ...pedido })
  assert.equal(primera.creados > 0, true)
  assert.equal(segunda.creados, 0)
  assert.equal(segunda.omitidos, primera.creados)
  const vista = await api(await tokenDe("medico-a"), { operacion: "historico.consultar", centroId: "centro-a", ...pedido })
  assert.equal(vista.mediciones.some(fila => fila.variable === "consentimiento_inicio" && fila.valor === "08:10"), true)
  assert.equal(vista.mediciones.some(fila => fila.variable === "evolucion"), false)
  assert.equal((await api(await tokenDe("consulta-a"), { operacion: "historico.consultar", centroId: "centro-a", ...pedido })).permitido, false)
  assert.equal((await api(await tokenDe("coord-b"), { operacion: "historico.consultar", centroId: "centro-a", ...pedido })).permitido, false)
  assert.equal((await api(coordA, { operacion: "historico.importar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-009", visita: "V9" })).motivo, "no vinculable")
  const eventos = await db.collection("centros/centro-a/auditoria").where("accion", "==", "importación de histórico").get()
  assert.equal(eventos.docs.every(documento => documento.data().valor === undefined), true)
})
