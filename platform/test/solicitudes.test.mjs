import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { solicitarAcceso } from "../functions/centros.js"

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

test("una sola solicitud pendiente por usuario y centro", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-sol", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-sol-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-sol-b" })
  const adminA = await tokenDe("admin-sol-a")
  const adminB = await tokenDe("admin-sol-b")
  const pedidas = await Promise.all([
    solicitarAcceso(db)({ uid: "nuevo-a" }, { centroId: "centro-a", rol: "consulta" }),
    solicitarAcceso(db)({ uid: "nuevo-a" }, { centroId: "centro-a", rol: "consulta" }),
  ])
  assert.equal(pedidas.every(item => item.solicitudId === "nuevo-a"), true)
  assert.equal(pedidas.filter(item => item.motivo === "pendiente").length, 1)
  assert.equal(pedidas.filter(item => item.motivo === "reutilizada").length, 1)
  assert.equal((await db.collection("centros/centro-a/solicitudes").get()).size, 1)
  const ficha = (await db.doc("centros/centro-a/solicitudes/nuevo-a").get()).data()
  assert.equal(ficha.estado, "pendiente")
  assert.equal(typeof ficha.creadaEn, "string")
  const ajena = await api(adminB, { operacion: "acceso.resolver", centroId: "centro-a", solicitudId: "nuevo-a", estado: "aprobada" })
  assert.equal(ajena.permitido, false)
  const propia = await api(adminA, { operacion: "acceso.resolver", centroId: "centro-a", solicitudId: "nuevo-a", estado: "rechazada" })
  assert.equal(propia.motivo, "rechazada")
  const resuelta = (await db.doc("centros/centro-a/solicitudes/nuevo-a").get()).data()
  assert.equal(typeof resuelta.resueltaEn, "string")
  const auditoria = await db.collection("centros/centro-a/auditoria").where("accion", "==", "solicitud rechazada").get()
  assert.equal(auditoria.size, 1)
  const enB = await api(await tokenDe("nuevo-b"), { operacion: "acceso.solicitar", centroId: "centro-b", rol: "medico" })
  assert.equal(enB.motivo, "pendiente")
  assert.equal((await api(adminA, { operacion: "acceso.resolver", centroId: "centro-b", solicitudId: "nuevo-b", estado: "aprobada" })).permitido, false)
})
