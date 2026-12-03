import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { corregirHistorico } from "../functions/historico.js"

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

test("las mediciones conservan versiones inmutables", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  await api(await tokenDe("admin-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "medico-a", rol: "medico" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("admin-a")
  const coordB = await tokenDe("coord-b")
  const pedido = { centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", variable: "consentimiento_inicio" }
  const primera = await api(coordA, { operacion: "historico.importar", ...pedido })
  const repetida = await api(coordA, { operacion: "historico.importar", ...pedido })
  assert.equal(primera.creados > 0, true)
  assert.equal(repetida.creados, 0)
  const correccion = await api(coordA, { operacion: "historico.corregir", ...pedido, valor: "08:20", motivo: "corrección ficticia", origen: "correccion" })
  assert.equal(correccion.version, 2)
  const lista = await api(coordA, { operacion: "historico.versiones", ...pedido })
  assert.equal(lista.vigente, 2)
  assert.equal(lista.versiones[0].valor, "08:10")
  assert.equal(lista.versiones[1].anterior, 1)
  assert.equal(lista.versiones[0].valor, "08:10")
  const vigente = await api(await tokenDe("medico-a"), { operacion: "historico.consultar", centroId: "centro-a", protocolo: pedido.protocolo, participanteId: pedido.participanteId, visita: pedido.visita })
  assert.equal(vigente.mediciones.find(fila => fila.variable === "consentimiento_inicio").valor, "08:20")
  assert.equal((await api(coordA, { operacion: "historico.version.modificar", ...pedido, version: 1, valor: "09:00" })).motivo, "las versiones anteriores son inmutables")
  assert.equal((await db.doc(`centros/centro-a/historico/${encodeURIComponent("PROTOCOLO FICTICIO|FA-001|V1|consentimiento_inicio")}/versiones/1`).get()).data().valor, "08:10")
  assert.equal((await api(await tokenDe("medico-a"), { operacion: "historico.corregir", ...pedido, valor: "08:30", motivo: "no corresponde" })).permitido, false)
  assert.equal((await api(coordB, { operacion: "historico.corregir", ...pedido, valor: "08:30", motivo: "otro centro" })).permitido, false)
  const paralelas = await Promise.all([
    corregirHistorico(db)({ uid: "admin-a" }, { ...pedido, valor: "08:21", motivo: "una" }),
    corregirHistorico(db)({ uid: "admin-a" }, { ...pedido, valor: "08:22", motivo: "otra" }),
  ])
  assert.equal(new Set(paralelas.map(item => item.version)).size, 2)
  const finales = await api(coordA, { operacion: "historico.versiones", ...pedido })
  assert.equal(finales.versiones.length, finales.vigente)
  assert.equal(finales.versiones.map(fila => fila.version).join(","), "1,2,3,4")
  const auditoria = await db.collection("centros/centro-a/auditoria").where("accion", "==", "corrección de histórico").get()
  assert.equal(auditoria.docs.every(documento => documento.data().valor === undefined && documento.data().version > 0), true)
})
