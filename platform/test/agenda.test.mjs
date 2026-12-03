import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { sincronizarAgenda } from "../functions/agenda.js"

const app = initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" })
const db = getFirestore(app)
const api = atender(db, getStorage(app).bucket())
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
  const cuerpo = await respuesta.json()
  return `Bearer ${cuerpo.idToken}`
}

test("agenda ficticia de dos centros, sin mezcla ni pérdida si la fuente falla", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  const adminB = await tokenDe("admin-b")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  const coordA = await tokenDe("coord-a")
  const primera = await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  const segunda = await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  assert.equal(primera.citas, 2)
  assert.equal(segunda.citas, 2)
  const docs = await db.collection("centros/centro-a/agenda/2099-01-01/citas").get()
  assert.equal(docs.size, 2)
  assert.equal((await api(adminB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })).citas, 2)
  const vistaA = await api(await tokenDe("consulta-a"), { operacion: "agenda.listar", centroId: "centro-a", fecha })
  const vistaCruzada = await api(coordA, { operacion: "agenda.listar", centroId: "centro-b", fecha })
  assert.equal(vistaA.permitido, true)
  assert.equal(vistaA.citas.every(cita => cita.centroId === "centro-a" && cita.participante.includes("A")), true)
  assert.equal(vistaCruzada.permitido, false)
  assert.equal((await api(await tokenDe("consulta-a"), { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })).permitido, false)
  const antes = (await db.collection("centros/centro-a/agenda/2099-01-01/citas").get()).size
  const fallo = await sincronizarAgenda(db, async () => { throw new Error("fuente") })({ uid: "coord-a" }, { centroId: "centro-a", fecha })
  assert.equal(fallo.conservada, true)
  assert.equal((await db.collection("centros/centro-a/agenda/2099-01-01/citas").get()).size, antes)
  assert.equal((await api(coordA, { operacion: "agenda.listar", centroId: "centro-a", fecha })).citas.length, antes)
  await db.doc("centros/centro-a/agenda/2099-01-01/citas/f-1").set({ centroId: "centro-a" })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  const guardados = [
    { procedimiento: "Signos vitales ficticios", hora: "08:00", participanteId: "FA-001", citaId: "ficticio-A-1" },
    { procedimiento: "Extracción ficticia", hora: "08:30", participanteId: "FA-001", citaId: "ficticio-A-1" },
  ]
  await db.doc("centros/centro-a/operacion/2099-01-01/horarios/ficticio-A-1").set({
    centroId: "centro-a", citaId: "ficticio-A-1", participanteId: "FA-001", fecha, procedimientos: guardados,
  })
  const visible = await api(coordA, { operacion: "agenda.listar", centroId: "centro-a", fecha })
  const consulta = await api(coordA, { operacion: "horarios.consultar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  const persistido = (await db.doc("centros/centro-a/operacion/2099-01-01/horarios/ficticio-A-1").get()).data().procedimientos.map(item => item.hora)
  assert.deepEqual(persistido, ["08:00", "08:30"])
  assert.deepEqual(visible.citas.find(cita => cita.id === "ficticio-A-1").horarios.map(item => item.hora), persistido)
  assert.deepEqual(consulta.procedimientos.map(item => item.hora), persistido)
  assert.equal(visible.citas.some(cita => cita.id === "f-1" || !String(cita.participanteId || "").trim()), false)
  assert.equal((await db.doc("centros/centro-a/agenda/2099-01-01/citas/f-1").get()).exists, true)
  assert.equal((await db.collection("centros/centro-a/agenda/2099-01-01/citas").get()).size, antes + 1)
})
