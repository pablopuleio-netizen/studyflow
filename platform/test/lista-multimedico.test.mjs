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

test("la jornada de centro-c agrupa médicos y no mezcla las guías de A y B", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-multi", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-multi-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-multi-b" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-c", nombre: "Centro ficticio C", administradorUid: "admin-multi-c" })
  await api(await tokenDe("admin-multi-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-multi-a", rol: "coordinador" })
  await api(await tokenDe("admin-multi-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-multi-b", rol: "coordinador" })
  await api(await tokenDe("admin-multi-c"), { operacion: "membresias.asignar", centroId: "centro-c", uid: "coord-multi-c", rol: "coordinador" })
  const coordA = await tokenDe("coord-multi-a")
  const coordB = await tokenDe("coord-multi-b")
  const coordC = await tokenDe("coord-multi-c")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  await api(coordC, { operacion: "agenda.sincronizar", centroId: "centro-c", fecha })
  await api(coordC, { operacion: "agenda.sincronizar", centroId: "centro-c", fecha })
  await api(coordC, { operacion: "guias.sincronizar", centroId: "centro-c" })
  await api(coordC, { operacion: "screening.sincronizar", centroId: "centro-c" })
  assert.equal((await db.collection("centros/centro-c/agenda/2099-01-01/citas").get()).size, 7)
  await db.doc("centros/centro-c/agenda/2099-01-01/citas/ficticio-C-2").set({ fueraDeVentana: true }, { merge: true })
  await api(coordC, { operacion: "coordinacion.actualizar", centroId: "centro-c", fecha, citaId: "ficticio-C-2", preparacion: "Ayuno ficticio" })

  const lista = await api(coordC, { operacion: "lista.armar", centroId: "centro-c", fecha })
  assert.deepEqual(lista.filas.map(fila => fila.participanteId), ["FC-001", "FC-002", "FC-004", "FC-005", "FC-008", "FC-003", "FC-006"])
  assert.deepEqual(lista.filas.map(fila => fila.hora), ["08:00", "08:30", "10:00", "09:00", "08:15", "11:00", "12:00"])
  assert.deepEqual(lista.filas.filter(fila => fila.medico === "Médico Alfa" && fila.telefonica).map(fila => fila.participanteId), ["FC-003"])
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-001").procedimientosTexto, "Signos norte ficticios · Pendiente")
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-001").telefono, "1100000201")
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-002").alertas.includes("Fuera de ventana"), true)
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-002").alertas.includes("Ayuno ficticio"), true)
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-003").procedimientosTexto, "Procedimientos de Drive sin cargar")
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-004").estadoGuia, "Guía pendiente de validación")
  assert.equal(lista.filas.find(fila => fila.participanteId === "FC-008").estadoGuia, "Visita sin guía en Drive")

  const coordinacion = await api(coordC, { operacion: "coordinacion.listar", centroId: "centro-c", fecha })
  assert.equal(coordinacion.filas.length, 7)
  assert.deepEqual(coordinacion.filas.filter(fila => fila.medico === "Médico Beta").map(fila => fila.citaId).sort(), ["ficticio-C-5", "ficticio-C-6"])

  const listaA = await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  const listaB = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  assert.equal(listaA.filas.find(fila => fila.participanteId === "FA-002").estadoGuia, "Visita sin guía en Drive")
  assert.equal(listaB.filas.find(fila => fila.participanteId === "FB-002").procedimientosTexto, "Llamada ficticia de seguimiento · Pendiente")
  assert.equal(listaB.filas.find(fila => fila.participanteId === "FB-002").estadoGuia, "Guía vinculada")

  const norte = await api(coordC, { operacion: "caratulas.preparar", centroId: "centro-c", fecha, citaId: "ficticio-C-1" })
  const telefono = await api(coordC, { operacion: "caratulas.preparar", centroId: "centro-c", fecha, citaId: "ficticio-C-3" })
  assert.deepEqual(norte.caratula.procedimientos, ["Signos norte ficticios"])
  assert.equal(telefono.caratula.emitible, false)
  assert.equal((await api(coordC, { operacion: "caratulas.emitir", centroId: "centro-c", citaId: "ficticio-C-3" })).permitido, false)
  await api(coordC, { operacion: "guias.resolver", centroId: "centro-c", fecha, citaId: "ficticio-C-4", seccionId: "sur-1-v1" })
  const sur = await api(coordC, { operacion: "caratulas.preparar", centroId: "centro-c", fecha, citaId: "ficticio-C-5" })
  assert.deepEqual(sur.caratula.procedimientos, ["Laboratorio sur ficticio"])
  assert.equal((await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-c", fecha, citaId: "ficticio-C-1" })).permitido, false)
  assert.equal((await api(coordC, { operacion: "guias.resolver", centroId: "centro-c", fecha, citaId: "ficticio-C-3", seccionId: "norte-v1" })).motivo, "la sección no corresponde a la visita")
})
