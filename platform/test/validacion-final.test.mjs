import assert from "node:assert/strict"
import { writeFileSync, readFileSync } from "node:fs"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"
import { importarAlpha } from "../functions/alpha.js"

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

function lectura(valor) {
  return { soloLectura: true, async leer() { return { ok: true, vinculable: true, lectura: { origen: "alpha-ficticio", consentimientoInicio: valor, formularios: [], evolucionPresente: false } } } }
}

test("concurrencia, versiones, recepción y respaldo local", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })
  const adminA = await tokenDe("admin-a")
  await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })
  const coordA = await tokenDe("coord-a")
  const pedido = { protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1", visitaOrigen: "alpha-v1" }
  await api(coordA, { operacion: "alpha.encolar", centroId: "centro-a", ...pedido })

  let esperando = null
  const lento = {
    soloLectura: true,
    async leer() {
      if (!esperando) esperando = new Promise(resolver => setTimeout(resolver, 300))
      await esperando
      return { ok: true, vinculable: true, lectura: { origen: "alpha-ficticio", consentimientoInicio: "08:10", formularios: [], evolucionPresente: false } }
    },
  }
  const simultaneas = await Promise.all([
    importarAlpha(db, lento)({ uid: "coord-a" }, { centroId: "centro-a", ...pedido }),
    importarAlpha(db, lento)({ uid: "coord-a" }, { centroId: "centro-a", ...pedido }),
  ])
  const motivos = simultaneas.map(item => item.motivo).sort()
  assert.equal(motivos.includes("importada"), true)
  assert.equal(["en curso", "ya importada"].includes(motivos.find(motivo => motivo !== "importada")), true)
  assert.equal((await db.collection("centros/centro-a/extracciones").get()).size, 1)

  const cola = db.doc(`centros/centro-a/cola/${encodeURIComponent("PROTOCOLO FICTICIO|FA-001|alpha-v1")}`)
  await cola.set({ estado: "en_curso", bloqueoHasta: new Date(Date.now() + 60000).toISOString() }, { merge: true })
  assert.equal((await importarAlpha(db, lectura("08:10"))({ uid: "coord-a" }, { centroId: "centro-a", ...pedido })).motivo, "en curso")
  await cola.set({ estado: "en_curso", bloqueoHasta: new Date(Date.now() - 1000).toISOString() }, { merge: true })
  assert.equal((await importarAlpha(db, lectura("08:10"))({ uid: "coord-a" }, { centroId: "centro-a", ...pedido })).motivo, "importada")
  assert.equal((await importarAlpha(db, lectura("08:10"))({ uid: "coord-a" }, { centroId: "centro-a", ...pedido })).motivo, "ya importada")
  assert.equal((await db.collection("centros/centro-a/extracciones").get()).size, 1)

  await cola.set({ estado: "error", reintentos: 1, bloqueoHasta: null }, { merge: true })
  assert.equal((await importarAlpha(db, { soloLectura: true, async leer() { throw new Error("conexion") } })({ uid: "coord-a" }, { centroId: "centro-a", ...pedido })).reintentos, 2)
  assert.equal((await cola.get()).data().estado, "error")
  assert.equal((await importarAlpha(db, lectura("08:10"))({ uid: "coord-a" }, { centroId: "centro-a", ...pedido })).motivo, "importada")

  const primera = await importarHistoricoValor("08:10")
  const segunda = await importarHistoricoValor("08:20")
  assert.equal(primera.creados, 1)
  assert.equal(segunda.creados, 1)
  const medicionId = encodeURIComponent("PROTOCOLO FICTICIO|FA-001|V1|consentimiento_inicio")
  const medicion = await db.doc(`centros/centro-a/historico/${medicionId}`).get()
  assert.equal(medicion.data().vigente, 2)
  assert.equal((await db.doc(`centros/centro-a/historico/${medicionId}/versiones/1`).get()).data().valor, "08:10")
  assert.equal((await db.doc(`centros/centro-a/historico/${medicionId}/versiones/2`).get()).data().valor, "08:20")

  await api(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha: "2099-01-01" })
  await api(adminA, { operacion: "circuito.configurar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", pasos: ["laboratorio"] })
  await api(coordA, { operacion: "recepcion.registrar", centroId: "centro-a", fecha: "2099-01-01", citaId: "ficticio-A-1" })
  await api(coordA, { operacion: "pasos.registrar", centroId: "centro-a", fecha: "2099-01-01", citaId: "ficticio-A-1", paso: "laboratorio", estadoPaso: "hecho" })
  await api(coordA, { operacion: "pasos.registrar", centroId: "centro-a", fecha: "2099-01-01", citaId: "ficticio-A-1", paso: "laboratorio", estadoPaso: "pendiente" })
  const pasos = (await db.collection("centros/centro-a/auditoria").where("accion", "==", "paso").get()).docs.map(documento => documento.data().estadoPaso).sort()
  assert.deepEqual(pasos, ["hecho", "pendiente"])
  assert.equal((await db.doc("centros/centro-a/recepcion/2099-01-01/visitas/ficticio-A-1").get()).data().pasos.laboratorio, "pendiente")
  assert.equal((await api(coordA, { operacion: "auditoria.modificar", centroId: "centro-a", auditoriaId: "x" })).permitido, false)

  const respaldo = []
  for (const documento of (await db.collection("centros/centro-a/historico").get()).docs) {
    const versiones = await documento.ref.collection("versiones").get()
    respaldo.push({ id: documento.id, datos: documento.data(), versiones: versiones.docs.map(version => ({ id: version.id, datos: version.data() })) })
  }
  writeFileSync("prueba/respaldo-historico.json", JSON.stringify(respaldo))
  for (const documento of (await db.collection("centros/centro-a/historico").get()).docs) {
    for (const version of (await documento.ref.collection("versiones").get()).docs) await version.ref.delete()
    await documento.ref.delete()
  }
  assert.equal((await db.collection("centros/centro-a/historico").get()).size, 0)
  for (const fila of JSON.parse(readFileSync("prueba/respaldo-historico.json", "utf8"))) {
    await db.doc(`centros/centro-a/historico/${fila.id}`).set(fila.datos)
    for (const version of fila.versiones) await db.doc(`centros/centro-a/historico/${fila.id}/versiones/${version.id}`).set(version.datos)
  }
  assert.equal((await db.doc(`centros/centro-a/historico/${medicionId}/versiones/1`).get()).data().valor, "08:10")
  assert.equal((await db.doc(`centros/centro-a/historico/${medicionId}`).get()).data().vigente, 2)
})

async function importarHistoricoValor(valor) {
  const { importarHistorico } = await import("../functions/historico.js")
  return importarHistorico(db, lectura(valor))({ uid: "coord-a" }, { centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })
}
