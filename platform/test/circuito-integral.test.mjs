import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { htmlLista } from "../functions/lista-html.js"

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

test("el circuito ficticio va de la agenda a la carátula sin mezclar visitas ni centros", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-circuito", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-circuito-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-circuito-b" })
  await api(await tokenDe("admin-circuito-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-circuito-a", rol: "coordinador" })
  await api(await tokenDe("admin-circuito-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-circuito-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-circuito-a")
  const coordB = await tokenDe("coord-circuito-b")

  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  const agenda = await api(coordB, { operacion: "agenda.listar", centroId: "centro-b", fecha })
  assert.equal(agenda.citas.length, 2)
  assert.equal((await db.collection("centros/centro-b/agenda/2099-01-01/citas").get()).size, 2)
  const presencial = agenda.citas.find(cita => cita.participanteId === "FB-001")
  const telefonica = agenda.citas.find(cita => cita.participanteId === "FB-002")
  assert.equal(presencial.protocolo, "PROTOCOLO FICTICIO")
  assert.equal(presencial.visita, "V1")
  assert.equal(presencial.medico, "Médico ficticio")
  assert.equal(presencial.modalidad, "Presencial")
  assert.equal(telefonica.modalidad, "Telefónica")
  assert.equal(telefonica.visita, "V2")

  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  assert.equal((await db.collection("centros/centro-b/guias").get()).size, 3)
  const pendiente = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(pendiente.estado, "Guía pendiente de validación")
  assert.deepEqual(pendiente.candidatos.map(seccion => seccion.id).sort(), ["b1-v1", "b2-v1"])
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  const sinGuia = await api(coordA, { operacion: "guias.resolver", centroId: "centro-a", fecha, citaId: "ficticio-A-2" })
  assert.equal(sinGuia.estado, "Visita sin guía en Drive")
  const confirmada = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  const otra = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(otra.version, confirmada.version)
  assert.equal(otra.estado, "Alias confirmado")
  const ajena = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b-v2" })
  assert.equal(ajena.permitido, false)
  assert.equal((await db.doc(`centros/centro-b/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}`).get()).data().version, confirmada.version)

  const lista = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  assert.deepEqual(lista.filas.map(fila => fila.participanteId), ["FB-001", "FB-002"])
  assert.equal(lista.filas[0].telefonica, false)
  assert.equal(lista.filas[1].telefonica, true)
  assert.equal(lista.filas[0].procedimientosTexto, "ECG ficticio · Pendiente")
  assert.equal(lista.filas[1].procedimientosTexto, "Llamada ficticia de seguimiento · Pendiente")
  assert.match(htmlLista(lista), /Telefónicas/)
  const listaA = await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  assert.equal(listaA.filas.find(fila => fila.participanteId === "FA-002").procedimientosTexto, "Procedimientos de Drive sin cargar")

  const caratulaUno = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  const caratulaDos = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-2" })
  assert.deepEqual(caratulaUno.caratula.procedimientos, ["ECG ficticio"])
  assert.deepEqual(caratulaDos.caratula.procedimientos, ["Llamada ficticia de seguimiento"])
  assert.equal(caratulaUno.caratula.participanteId, "FB-001")
  assert.equal(caratulaUno.caratula.protocolo, "PROTOCOLO FICTICIO")
  assert.equal(caratulaUno.caratula.visita, "V1")
  assert.equal(caratulaUno.caratula.fecha, fecha)
  assert.equal(caratulaUno.caratula.medico, "Médico ficticio")
  assert.equal(caratulaUno.caratula.archivoId, "archivo-b1")
  assert.equal(caratulaUno.caratula.seccionId, "b1-v1")
  assert.equal(caratulaUno.caratula.versionGuia, confirmada.version)
  const sinValidar = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-2" })
  assert.equal(sinValidar.caratula.emitible, false)
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-a", citaId: "ficticio-A-2" })).permitido, false)

  const antes = (await db.doc(`centros/centro-b/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}/versiones/${confirmada.version}`).get()).data()
  const caratulaAntes = (await db.doc("centros/centro-b/caratulas/ficticio-B-1").get()).data()
  assert.equal((await api(coordA, { operacion: "agenda.listar", centroId: "centro-b", fecha })).permitido, false)
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).permitido, false)
  assert.deepEqual((await db.doc(`centros/centro-b/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}/versiones/${confirmada.version}`).get()).data(), antes)
  assert.deepEqual((await db.doc("centros/centro-b/caratulas/ficticio-B-1").get()).data(), caratulaAntes)

  await db.doc("centros/centro-b/guias/archivo-b1").update({ secciones: [{ id: "b1-v1", alias: "V1", procedimientos: ["ECG ficticio corregido"] }] })
  const versionNueva = await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1", seccionId: "b1-v1" })
  assert.equal(versionNueva.version, confirmada.version + 1)
  const obsoleta = await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })
  assert.equal(obsoleta.motivo, "la carátula no usa la versión vigente de la guía")
  assert.equal((await db.doc("centros/centro-b/caratulas/ficticio-B-1").get()).data().estado, "borrador")
  assert.deepEqual((await db.doc(`centros/centro-b/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}/versiones/${confirmada.version}`).get()).data(), antes)
  const vigente = await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })
  assert.equal(vigente.caratula.versionGuia, versionNueva.version)
  assert.equal((await api(coordB, { operacion: "caratulas.emitir", centroId: "centro-b", citaId: "ficticio-B-1" })).motivo, "emitida")
})
