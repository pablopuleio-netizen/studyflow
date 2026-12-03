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

test("los horarios quedan en la cita y no alteran la guía ni el calendario", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-horarios", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-horarios-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-c", nombre: "Centro ficticio C", administradorUid: "admin-horarios-c" })
  await api(await tokenDe("admin-horarios-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-horarios", rol: "coordinador" })
  await api(await tokenDe("admin-horarios-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "med-horarios", rol: "medico" })
  await api(await tokenDe("admin-horarios-c"), { operacion: "membresias.asignar", centroId: "centro-c", uid: "coord-horarios-c", rol: "coordinador" })
  const coord = await tokenDe("coord-horarios")
  const medico = await tokenDe("med-horarios")
  const coordC = await tokenDe("coord-horarios-c")
  await api(coord, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coord, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordC, { operacion: "agenda.sincronizar", centroId: "centro-c", fecha })
  await api(coordC, { operacion: "guias.sincronizar", centroId: "centro-c" })
  await api(coord, { operacion: "lista.armar", centroId: "centro-a", fecha })
  await api(coordC, { operacion: "lista.armar", centroId: "centro-c", fecha })
  const guiaAntes = (await db.doc(`centros/centro-a/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}`).get()).data()
  const citaAntes = (await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data()

  const consulta = await api(coord, { operacion: "horarios.consultar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  assert.deepEqual(consulta.procedimientos.map(item => item.procedimiento), ["Signos vitales ficticios", "Extracción ficticia"])
  assert.equal(consulta.procedimientos.every(item => item.estado === "Pendiente"), true)
  const parcial = await api(coord, { operacion: "horarios.guardar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", horarios: [
    { procedimiento: "Signos vitales ficticios", hora: "08:10" },
    { procedimiento: "Extracción ficticia", hora: "" },
  ] })
  assert.deepEqual(parcial.procedimientos.map(item => item.estado), ["Asignado", "Pendiente"])
  const corregido = await api(coord, { operacion: "horarios.guardar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", horarios: [
    { procedimiento: "Signos vitales ficticios", hora: "08:20" },
  ] })
  assert.equal(corregido.procedimientos[0].hora, "08:20")
  const recargado = await api(coord, { operacion: "horarios.consultar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  assert.equal(recargado.procedimientos[0].hora, "08:20")
  assert.equal(recargado.procedimientos[0].asignadoPor, "coord-horarios")
  assert.equal(recargado.procedimientos[0].modificadoPor, "coord-horarios")
  assert.equal(recargado.procedimientos[1].estado, "Pendiente")
  const medicoVe = await api(medico, { operacion: "horarios.consultar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  assert.equal(medicoVe.soloLectura, true)
  assert.equal(medicoVe.procedimientos[0].hora, "08:20")
  assert.equal((await api(medico, { operacion: "horarios.guardar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", horarios: [{ procedimiento: "Signos vitales ficticios", hora: "09:00" }] })).permitido, false)
  const agenda = await api(medico, { operacion: "agenda.listar", centroId: "centro-a", fecha })
  assert.equal(agenda.citas.find(cita => cita.id === "ficticio-A-1").horarios[0].hora, "08:20")

  await api(coordC, { operacion: "horarios.guardar", centroId: "centro-c", fecha, citaId: "ficticio-C-1", horarios: [{ procedimiento: "Signos norte ficticios", hora: "08:05" }] })
  await api(coordC, { operacion: "horarios.guardar", centroId: "centro-c", fecha, citaId: "ficticio-C-2", horarios: [{ procedimiento: "Signos norte ficticios", hora: "08:40" }] })
  const uno = await api(coordC, { operacion: "horarios.consultar", centroId: "centro-c", fecha, citaId: "ficticio-C-1" })
  const dos = await api(coordC, { operacion: "horarios.consultar", centroId: "centro-c", fecha, citaId: "ficticio-C-2" })
  assert.equal(uno.procedimientos[0].hora, "08:05")
  assert.equal(dos.procedimientos[0].hora, "08:40")
  assert.equal((await api(coord, { operacion: "horarios.consultar", centroId: "centro-c", fecha, citaId: "ficticio-C-1" })).permitido, false)
  assert.equal((await api(coord, { operacion: "horarios.guardar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", horarios: [{ procedimiento: "Procedimiento ajeno", hora: "08:00" }] })).motivo, "el procedimiento no corresponde a la visita")
  assert.deepEqual((await db.doc(`centros/centro-a/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}`).get()).data(), guiaAntes)
  assert.equal((await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data().hora, citaAntes.hora)
  const auditoria = await db.collection("centros/centro-a/auditoria").where("accion", "==", "modificación de horario").get()
  assert.equal(auditoria.docs.some(documento => documento.data().horaAnterior === "08:10" && documento.data().hora === "08:20" && documento.data().actorUid === "coord-horarios"), true)
})
