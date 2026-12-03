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

test("la jornada impresa no escribe datos ni mezcla visitas", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-impresion", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-c", nombre: "Centro ficticio C", administradorUid: "admin-impresion" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-impresion-a" })
  await api(await tokenDe("admin-impresion"), { operacion: "membresias.asignar", centroId: "centro-c", uid: "coord-impresion", rol: "coordinador" })
  await api(await tokenDe("admin-impresion-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-impresion-a", rol: "coordinador" })
  const coord = await tokenDe("coord-impresion")
  const ajeno = await tokenDe("coord-impresion-a")
  await api(coord, { operacion: "agenda.sincronizar", centroId: "centro-c", fecha })
  await api(coord, { operacion: "guias.sincronizar", centroId: "centro-c" })
  await api(coord, { operacion: "screening.sincronizar", centroId: "centro-c" })
  await db.doc("centros/centro-c/agenda/2099-01-01/citas/ficticio-C-2").set({ fueraDeVentana: true }, { merge: true })
  await api(coord, { operacion: "coordinacion.actualizar", centroId: "centro-c", fecha, citaId: "ficticio-C-2", preparacion: "Ayuno ficticio" })
  await api(coord, { operacion: "lista.armar", centroId: "centro-c", fecha })
  await db.doc("centros/centro-c/caratulas/ficticio-C-1").set({ centroId: "centro-c", procedimientos: ["Procedimiento obsoleto"], versionGuia: 1, estado: "borrador" })
  const antes = {
    auditoria: (await db.collection("centros/centro-c/auditoria").get()).size,
    caratulas: (await db.collection("centros/centro-c/caratulas").get()).size,
    cita: (await db.doc("centros/centro-c/agenda/2099-01-01/citas/ficticio-C-2").get()).data(),
  }
  const impresa = await api(coord, { operacion: "impresion.jornada", centroId: "centro-c", fecha })
  assert.equal(impresa.permitido, true)
  assert.match(impresa.html, /centro-c · 2099-01-01/)
  assert.match(impresa.html, /1100000201/)
  assert.match(impresa.html, /No informado/)
  assert.equal(impresa.html.indexOf("FC-001") < impresa.html.indexOf("FC-003"), true)
  assert.match(impresa.html, /Telefónicas/)
  assert.match(impresa.html, /Fuera de ventana/)
  assert.match(impresa.html, /Ayuno ficticio/)
  const norte = impresa.html.slice(impresa.html.indexOf("FC-001"), impresa.html.indexOf("FC-002"))
  const inicioSinGuia = impresa.html.lastIndexOf("FC-003")
  const sinGuia = impresa.html.slice(inicioSinGuia, impresa.html.indexOf("FC-005", inicioSinGuia))
  assert.match(norte, /Signos norte ficticios/)
  assert.doesNotMatch(sinGuia, /Signos norte ficticios/)
  assert.match(sinGuia, /Carátula no emitida/)
  assert.doesNotMatch(impresa.html, /Procedimiento obsoleto/)
  assert.equal((await api(ajeno, { operacion: "impresion.jornada", centroId: "centro-c", fecha })).permitido, false)
  assert.equal((await db.collection("centros/centro-c/auditoria").get()).size, antes.auditoria)
  assert.equal((await db.collection("centros/centro-c/caratulas").get()).size, antes.caratulas)
  assert.deepEqual((await db.doc("centros/centro-c/agenda/2099-01-01/citas/ficticio-C-2").get()).data(), antes.cita)
  assert.equal(impresa.centroId, "centro-c")
  assert.equal(impresa.fecha, fecha)
  assert.equal((impresa.html.match(/<article class="caratula">/g) || []).length, 7)
  assert.equal(impresa.html.includes('<h1 class="corte">'), false)
  const bloques = []
  let desde = 0
  while (bloques.length < 7) {
    const inicio = impresa.html.indexOf('<article class="caratula">', desde)
    const siguiente = impresa.html.indexOf('<article class="caratula">', inicio + 1)
    bloques.push(impresa.html.slice(inicio, siguiente < 0 ? undefined : siguiente))
    desde = siguiente
  }
  assert.match(bloques[0], /<h1>Carátulas de la jornada<\/h1>[\s\S]*FC-001/)
  assert.equal(bloques.slice(1).some(bloque => bloque.includes("Carátulas de la jornada")), false)
  assert.doesNotMatch(impresa.html, /FA-00/)
  assert.equal((await api(coord, { operacion: "impresion.jornada", centroId: "centro-c" })).motivo, "faltan el centro o la fecha seleccionados")

  await api(ajeno, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(ajeno, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(ajeno, { operacion: "screening.sincronizar", centroId: "centro-a" })
  await api(ajeno, { operacion: "lista.armar", centroId: "centro-a", fecha })
  await db.doc("centros/centro-a/agenda/2099-01-01/citas/f-1").set({ centroId: "centro-a" })
  const centroA = await api(ajeno, { operacion: "impresion.jornada", centroId: "centro-a", fecha })
  assert.match(centroA.html, /Centro ficticio A/)
  assert.match(centroA.html, /Lista diaria · centro-a · 2099-01-01/)
  assert.match(centroA.html, /FA-001/)
  assert.match(centroA.html, /FA-002/)
  assert.doesNotMatch(centroA.html, /ID sin informar/)
  assert.doesNotMatch(centroA.html, /Médico sin definir/)
  assert.doesNotMatch(centroA.html, /FC-00/)
  assert.equal((centroA.html.match(/<article class="caratula">/g) || []).length, 1)
  assert.match(centroA.html, /FA-002/)
  assert.match(centroA.html, /Signos vitales ficticios/)
  assert.doesNotMatch(centroA.html, /Carátula FA-002|Carátula no emitida/)

  const auditoria = (await db.collection("centros/centro-c/auditoria").get()).size
  const alfa = await api(coord, { operacion: "impresion.medico", centroId: "centro-c", fecha, medico: "Médico Alfa" })
  const beta = await api(coord, { operacion: "impresion.medico", centroId: "centro-c", fecha, medico: "Médico Beta" })
  const gamma = await api(coord, { operacion: "impresion.medico", centroId: "centro-c", fecha, medico: "Médico Gamma" })
  assert.equal(alfa.medico, "Médico Alfa")
  assert.match(alfa.html, /centro-c · 2099-01-01 · Médico Alfa/)
  assert.deepEqual([...alfa.html.matchAll(/FC-00\d/g)].map(coincidencia => coincidencia[0]).filter((id, indice, todos) => todos.indexOf(id) === indice), ["FC-001", "FC-002", "FC-004", "FC-003"])
  assert.equal(alfa.html.indexOf("Telefónicas") > alfa.html.indexOf("FC-004"), true)
  assert.doesNotMatch(alfa.html, /FC-005|FC-006|FC-008/)
  assert.equal((alfa.html.match(/<article class="caratula">/g) || []).length, 2)
  assert.doesNotMatch(beta.html, /FC-001|FC-008/)
  assert.equal(beta.html.indexOf("FC-005") < beta.html.indexOf("FC-006"), true)
  assert.match(beta.html, /Telefónicas/)
  assert.match(gamma.html, /FC-008/)
  assert.doesNotMatch(gamma.html, /Telefónicas|FC-001|FC-005/)
  assert.match(alfa.html, /break-before: page/)
  assert.match(alfa.html, /\.caratula \{ break-before: page; break-inside: auto; \}/)
  assert.equal((await api(coord, { operacion: "impresion.medico", centroId: "centro-c", fecha, medico: "Médico ficticio" })).permitido, false)
  assert.equal((await api(ajeno, { operacion: "impresion.medico", centroId: "centro-c", fecha, medico: "Médico Alfa" })).permitido, false)
  assert.equal((await db.collection("centros/centro-c/auditoria").get()).size, auditoria)
  const completa = await api(coord, { operacion: "impresion.jornada", centroId: "centro-c", fecha })
  assert.equal((completa.html.match(/<article class="caratula">/g) || []).length, 3)
  assert.match(completa.html, /<h2>Telefónicas<\/h2>/)
  assert.equal(completa.html.indexOf("<h2>Telefónicas</h2>") > completa.html.indexOf("FC-004"), true)
  assert.equal(completa.html.indexOf("FC-006") > completa.html.indexOf("<h2>Telefónicas</h2>"), true)
  assert.match(completa.html, /Médico Beta/)
  assert.match(completa.html, /Médico Gamma/)
  await api(await tokenDe("admin-impresion-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  assert.equal((await api(coordA, { operacion: "agenda.listar", centroId: "centro-c", fecha })).permitido, false)
  assert.equal((await api(coordA, { operacion: "impresion.medico", centroId: "centro-c", fecha, medico: "Médico Alfa" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "impresion.jornada", centroId: "centro-a", fecha })).permitido, true)
})
