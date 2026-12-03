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

test("circuito completo de dos centros ficticios", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  assert.equal((await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })).permitido, true)
  assert.equal((await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })).permitido, true)
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "medico-a", rol: "medico" })
  await api(await tokenDe("admin-b"), { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const coordB = await tokenDe("coord-b")
  const consulta = await tokenDe("consulta-a")
  const medico = await tokenDe("medico-a")

  assert.equal((await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha })).citas, 2)
  assert.equal((await api(coordB, { operacion: "agenda.sincronizar", centroId: "centro-b", fecha })).citas, 2)
  const original = (await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data().protocolo
  assert.equal((await api(coordA, { operacion: "coordinacion.actualizar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", remis: "si", observaciones: "Remis 08:10", telefono: "1100000001" })).permitido, true)
  assert.equal((await db.doc("centros/centro-a/agenda/2099-01-01/citas/ficticio-A-1").get()).data().protocolo, original)
  assert.equal((await api(consulta, { operacion: "coordinacion.listar", centroId: "centro-a", fecha })).filas[0].telefono, undefined)

  assert.equal((await api(coordA, { operacion: "screening.sincronizar", centroId: "centro-a" })).filas, 4)
  assert.equal((await api(coordA, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })).estado, "coincidencia única")
  assert.equal((await api(consulta, { operacion: "screening.cruzar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })).telefono, undefined)

  assert.equal((await api(coordA, { operacion: "guias.sincronizar", centroId: "centro-a" })).guias, 1)
  assert.equal((await api(coordB, { operacion: "guias.sincronizar", centroId: "centro-b" })).guias, 3)
  assert.equal((await api(coordA, { operacion: "guias.resolver", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })).estado, "Guía vinculada")
  assert.equal((await api(coordB, { operacion: "guias.resolver", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })).estado, "Guía pendiente de validación")

  const lista = await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  const despues = (await db.collection("centros/centro-a/auditoria").where("accion", "==", "resolución de guía").get()).size
  await api(coordA, { operacion: "lista.armar", centroId: "centro-a", fecha })
  assert.equal((await db.collection("centros/centro-a/auditoria").where("accion", "==", "resolución de guía").get()).size, despues)
  assert.equal(lista.filas[0].procedimientosTexto.includes("Signos vitales ficticios"), true)
  assert.equal(lista.filas[1].telefonica, true)
  assert.equal((await api(consulta, { operacion: "lista.armar", centroId: "centro-a", fecha })).filas[0].telefono, undefined)
  assert.equal((await api(coordA, { operacion: "lista.armar", centroId: "centro-b", fecha })).permitido, false)

  const caratula = await api(coordA, { operacion: "caratulas.preparar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })
  assert.deepEqual(caratula.caratula.procedimientos, ["Signos vitales ficticios", "Extracción ficticia"])
  assert.equal((await api(coordA, { operacion: "caratulas.emitir", centroId: "centro-a", citaId: "ficticio-A-1" })).motivo, "emitida")
  assert.equal((await api(coordB, { operacion: "caratulas.preparar", centroId: "centro-b", fecha, citaId: "ficticio-B-1" })).caratula.emitible, false)

  const hoja = await api(medico, { operacion: "hojas.guardar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", fecha, medico: "Médico ficticio", consentimientoInicio: "08:10", ta1Hora: "08:40", ta3Hora: "08:48", ecgOpcion: "Normal", fsh: "No", embarazo: "No" })
  assert.equal(hoja.hoja.estado, "Borrador de prueba")
  assert.equal((await api(medico, { operacion: "hojas.leer", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })).hoja.ecgOpcion, "Normal")

  const pedido = { protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", visitaOrigen: "alpha-v1" }
  assert.equal((await api(coordA, { operacion: "alpha.encolar", centroId: "centro-a", ...pedido })).motivo, "encolada")
  assert.equal((await api(coordA, { operacion: "alpha.importar", centroId: "centro-a", ...pedido })).motivo, "importada")
  assert.equal((await api(coordB, { operacion: "alpha.importar", centroId: "centro-a", ...pedido })).permitido, false)
  const historico = await api(coordA, { operacion: "historico.importar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })
  assert.equal(historico.creados > 0, true)
  const consultaHistorico = await api(medico, { operacion: "historico.consultar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })
  assert.equal(consultaHistorico.mediciones.some(fila => fila.variable === "consentimiento_inicio"), true)
  assert.equal(consultaHistorico.mediciones.some(fila => fila.variable === "fsh" && fila.valor === "No"), true)
  assert.equal(consultaHistorico.mediciones.some(fila => fila.variable === "ecg_opcion" && fila.valor === "Normal"), true)
  assert.equal(consultaHistorico.mediciones.some(fila => fila.variable === "evolucion"), false)
  assert.equal((await api(adminA, { operacion: "circuito.configurar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", pasos: ["laboratorio", "ecg"] })).permitido, true)
  assert.equal((await api(coordA, { operacion: "recepcion.registrar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })).estado, "en curso")
  assert.equal((await api(coordB, { operacion: "recepcion.registrar", centroId: "centro-a", fecha, citaId: "ficticio-A-1" })).permitido, false)
  assert.equal((await api(coordA, { operacion: "pasos.registrar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", paso: "laboratorio", estadoPaso: "hecho" })).permitido, true)
  assert.equal((await api(coordA, { operacion: "pasos.registrar", centroId: "centro-a", fecha, citaId: "ficticio-A-1", paso: "ecg", estadoPaso: "hecho" })).estado, "completada")
  const impresa = await api(coordA, { operacion: "impresion.conjunta", centroId: "centro-a", citaId: "ficticio-A-1", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })
  assert.equal(impresa.motivo, "documentos independientes")
  assert.equal(impresa.caratula.version > 0 && impresa.hoja.version > 0, true)
  assert.equal((await api(consulta, { operacion: "historico.consultar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })).permitido, false)

  const auditoria = await db.collection("centros/centro-a/auditoria").get()
  assert.equal(auditoria.size > 5, true)
  assert.equal(auditoria.docs.every(documento => documento.data().telefono === undefined && documento.data().nacimiento === undefined), true)
})
