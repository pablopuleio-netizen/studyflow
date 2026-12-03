import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { sincronizarAgenda } from "../functions/agenda.js"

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

test("la logística queda en cada centro y no pisa Calendar", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  const adminB = await tokenDe("admin-b")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "medico-a", rol: "medico" })
  await api(adminB, { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  const original = (await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data()
  const cambio = await api(coordA, {
    operacion: "coordinacion.actualizar",
    centroId: "centro-a",
    fecha,
    citaId: "ficticio-A-1",
    telefono: "1100000001",
    domicilio: "Calle ficticia 123",
    remis: "si",
    observaciones: "Remis 08:10",
    contacto: "Confirmado",
    nacimiento: "01/01/1980",
    protocolo: "NO DEBE CAMBIAR",
  })
  assert.equal(cambio.permitido, true)
  assert.equal((await api(adminA, { operacion: "coordinacion.actualizar", centroId: "centro-a", fecha, citaId: "ficticio-A-2", contacto: "Pendiente" })).permitido, true)
  const despues = (await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data()
  assert.equal(despues.protocolo, original.protocolo)
  assert.equal(despues.visita, original.visita)
  assert.equal((await api(await tokenDe("medico-a"), { operacion: "coordinacion.actualizar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", remis: "no" })).permitido, false)
  assert.equal((await api(coordB, { operacion: "coordinacion.actualizar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", remis: "no" })).permitido, false)
  const delCoordinador = await api(coordA, { operacion: "coordinacion.listar", centroId: "centro-a", fecha })
  const deConsulta = await api(await tokenDe("consulta-a"), { operacion: "coordinacion.listar", centroId: "centro-a", fecha })
  const deOtro = await api(coordB, { operacion: "coordinacion.listar", centroId: "centro-a", fecha })
  const fila = delCoordinador.filas.find(item => item.citaId === "ficticio-A-1")
  assert.equal(fila.telefono, "1100000001")
  assert.equal(fila.nacimiento, "01/01/1980")
  assert.equal(fila.remis, "si")
  assert.equal(fila.protocolo, "PROTOCOLO FICTICIO")
  assert.equal(Object.hasOwn(deConsulta.filas[0], "telefono"), false)
  assert.equal(Object.hasOwn(deConsulta.filas[0], "domicilio"), false)
  assert.equal(Object.hasOwn(deConsulta.filas[0], "nacimiento"), false)
  assert.equal(fila.domicilio, "Calle ficticia 123")
  assert.equal(deConsulta.filas.find(item => item.citaId === "ficticio-A-1").remis, "si")
  assert.equal(deOtro.permitido, false)
  assert.equal((await db.collection("centros/centro-a/agenda/2099-01-01/citas").get()).size, 2)
  const antes = (await db.doc("centros/centro-a/operacion/2099-01-01/logistica/ficticio-A-1").get()).data().remis
  const fallo = await sincronizarAgenda(db, async () => { throw new Error("fuente") })({ uid: "coord-a" }, { centroId: "centro-a", fecha })
  assert.equal(fallo.conservada, true)
  assert.equal((await db.doc("centros/centro-a/operacion/2099-01-01/logistica/ficticio-A-1").get()).data().remis, antes)
  const eventos = await db.collection("centros/centro-a/auditoria").get()
  assert.equal(eventos.docs.some(documento => documento.data().accion === "actualización de logística" && !documento.data().telefono), true)
})
