import assert from "node:assert/strict"
import { mkdirSync, writeFileSync } from "node:fs"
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

test("la lista de cada centro ordena, separa telefónicas y oculta identidad", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  const adminB = await tokenDe("admin-b")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(adminB, { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })
  await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordA, { operacion: "screening.sincronizar", centroId: "centro-a" })
  await api(coordB, { operacion: "screening.sincronizar", centroId: "centro-b" })
  await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })
  await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").set({ fueraDeVentana: true }, { merge: true })
  await api(coordA, { operacion: "coordinacion.actualizar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", remis: "si", observaciones: "Remis 08:10", preparacion: "Revisar reconsentimiento" })
  const listaA = await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  const listaB = await api(coordB, { operacion: "lista.armar", centroId: "centro-b", fecha })
  const consulta = await api(await tokenDe("consulta-a"), { operacion: "lista.armar", centroId: "centro-a", fecha })
  assert.equal((await api(coordA, { operacion: "lista.armar", centroId: "centro-b", fecha })).permitido, false)
  assert.deepEqual(listaA.filas.map(fila => fila.citaId), ["ficticio-A-1", "ficticio-A-2"])
  assert.equal(listaA.filas[0].telefonica, false)
  assert.equal(listaA.filas[1].telefonica, true)
  assert.equal(listaA.filas[0].procedimientosTexto.includes("Signos vitales ficticios"), true)
  assert.equal(listaA.filas[1].procedimientosTexto, "Procedimientos de Drive sin cargar")
  assert.equal(listaA.filas[0].remis, "Sí")
  assert.equal(listaA.filas[0].alertas.includes("Fuera de ventana"), true)
  assert.equal(listaA.filas[0].telefono, "1100000001")
  assert.equal(listaA.filas[0].hora, "")
  assert.equal(listaB.filas[0].procedimientosTexto, "Procedimientos de Drive sin cargar")
  assert.equal(listaB.filas[0].alertas.includes("Guía pendiente de validación"), true)
  assert.equal(listaB.filas[0].telefono, "No informado")
  assert.equal(consulta.filas[0].telefono, undefined)
  assert.equal(consulta.filas[0].domicilio, undefined)
  assert.equal(consulta.filas[0].nacimiento, undefined)
  mkdirSync(new URL("../prueba/salida/", import.meta.url), { recursive: true })
  writeFileSync(new URL("../prueba/salida/lista-centro-a.html", import.meta.url), htmlLista(listaA))
  writeFileSync(new URL("../prueba/salida/lista-centro-b.html", import.meta.url), htmlLista(listaB))
  writeFileSync(new URL("../prueba/salida/lista-consulta-a.html", import.meta.url), htmlLista(consulta))
})
