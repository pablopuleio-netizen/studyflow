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

function horasDe(fila) {
  return (fila.horarios || []).map(item => `${item.procedimiento} · ${item.hora || "Pendiente"}`)
}

test("la lista y las carátulas muestran el horario persistido de cada cita", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-horarios-lista", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-hl-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-c", nombre: "Centro ficticio C", administradorUid: "admin-hl-c" })
  await api(await tokenDe("admin-hl-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-hl", rol: "coordinador" })
  await api(await tokenDe("admin-hl-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "med-hl", rol: "medico" })
  await api(await tokenDe("admin-hl-c"), { operacion: "membresias.asignar", centroId: "centro-c", uid: "coord-hl-c", rol: "coordinador" })
  const coord = await tokenDe("coord-hl")
  const medico = await tokenDe("med-hl")
  const coordC = await tokenDe("coord-hl-c")
  await api(coord, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })
  await api(coord, { operacion: "guias.sincronizar", centroId: "centro-a" })
  await api(coordC, { operacion: "agenda.sincronizar", centroId: "centro-c", fecha })
  await api(coordC, { operacion: "guias.sincronizar", centroId: "centro-c" })
  await api(coord, { operacion: "lista.armar", centroId: "centro-a", fecha })
  await api(coordC, { operacion: "lista.armar", centroId: "centro-c", fecha })
  const guiaAntes = (await db.doc(`centros/centro-a/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}`).get()).data()
  const citaAntes = (await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data().hora

  const parcial = await api(coord, { operacion: "horarios.guardar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", horarios: [
    { procedimiento: "Signos vitales ficticios", hora: "08:00" },
    { procedimiento: "Extracción ficticia", hora: "" },
  ] })
  assert.deepEqual(parcial.procedimientos.map(item => item.estado), ["Asignado", "Pendiente"])
  await api(coordC, { operacion: "horarios.guardar", centroId: "centro-c", fecha, citaId: "ficticio-C-1", horarios: [{ procedimiento: "Signos norte ficticios", hora: "08:05" }] })
  await api(coordC, { operacion: "horarios.guardar", centroId: "centro-c", fecha, citaId: "ficticio-C-2", horarios: [{ procedimiento: "Signos norte ficticios", hora: "08:40" }] })

  const listaA = await api(coord, { operacion: "lista.armar", centroId: "centro-a", fecha })
  const fa = listaA.filas.find(fila => fila.participanteId === "FA-001")
  assert.deepEqual(horasDe(fa), ["Signos vitales ficticios · 08:00", "Extracción ficticia · Pendiente"])
  assert.equal(fa.procedimientosTexto, "Signos vitales ficticios · 08:00 · Extracción ficticia · Pendiente")
  assert.equal(listaA.filas.find(fila => fila.participanteId === "FA-002").procedimientosTexto, "Procedimientos de Drive sin cargar")
  assert.equal(listaA.filas.findIndex(fila => fila.participanteId === "FA-002") > listaA.filas.findIndex(fila => fila.participanteId === "FA-001"), true)

  const listaC = await api(coordC, { operacion: "lista.armar", centroId: "centro-c", fecha })
  const alfa = listaC.filas.filter(fila => fila.medico === "Médico Alfa")
  assert.deepEqual(alfa.map(fila => fila.participanteId), ["FC-001", "FC-002", "FC-004", "FC-003"])
  assert.equal(alfa.at(-1).telefonica, true)
  assert.deepEqual(horasDe(alfa[0]), ["Signos norte ficticios · 08:05"])
  assert.deepEqual(horasDe(alfa[1]), ["Signos norte ficticios · 08:40"])
  assert.equal(listaC.filas.some(fila => fila.participanteId === "FA-001"), false)
  assert.equal((await api(coord, { operacion: "lista.armar", centroId: "centro-c", fecha })).permitido, false)

  const persistido = (await db.doc("centros/centro-a/operacion/2099-01-01/horarios/ficticio-A-1").get()).data().procedimientos.map(item => item.hora)
  const consulta = await api(medico, { operacion: "horarios.consultar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  const listaMedico = await api(medico, { operacion: "lista.armar", centroId: "centro-a", fecha })
  const impresa = await api(medico, { operacion: "impresion.jornada", centroId: "centro-a", fecha })
  assert.equal(consulta.soloLectura, true)
  assert.deepEqual(consulta.procedimientos.map(item => item.hora), persistido)
  assert.deepEqual(listaMedico.filas.find(fila => fila.participanteId === "FA-001").horarios.map(item => item.hora), persistido)
  assert.equal((await api(medico, { operacion: "horarios.guardar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", horarios: [{ procedimiento: "Signos vitales ficticios", hora: "09:00" }] })).permitido, false)
  const portada = impresa.html.slice(0, impresa.html.indexOf('<article class="caratula"'))
  const caratula = impresa.html.slice(impresa.html.indexOf("Carátula FA-001"), impresa.html.indexOf("Carátula FA-002"))
  for (const fragmento of [portada, caratula]) {
    assert.match(fragmento, /Signos vitales ficticios · 08:00/)
    assert.match(fragmento, /Extracción ficticia · Pendiente/)
    assert.doesNotMatch(fragmento, /08:05/)
  }
  assert.match(impresa.html, /@page \{ size: A4; margin: 12mm; \}/)
  assert.match(impresa.html, /\.caratula \{ break-before: page; break-inside: auto; \}/)
  assert.deepEqual((await db.doc(`centros/centro-a/vinculos/${encodeURIComponent("PROTOCOLO FICTICIO|V1")}`).get()).data(), guiaAntes)
  assert.equal((await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data().hora, citaAntes)
})
