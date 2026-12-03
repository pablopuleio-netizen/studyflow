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

test("las funciones niegan el centro ajeno aunque el Admin SDK podría leerlo", { concurrency: false }, async () => {
  const raiz = await tokenDe("raiz-iam", { platformAdmin: true })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-iam-a" })
  await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-iam-b" })
  await api(await tokenDe("admin-iam-a"), { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-iam-a", rol: "coordinador" })
  const coordA = await tokenDe("coord-iam-a")
  const ajeno = { centroId: "centro-b", fecha: "2099-01-01", citaId: "ficticio-B-1", protocolo: "OTRO FICTICIO", participanteId: "FB-010", visita: "V3", nombre: "nota.txt" }
  const operaciones = [
    ["agenda.listar", ajeno],
    ["agenda.sincronizar", ajeno],
    ["coordinacion.listar", ajeno],
    ["coordinacion.actualizar", { ...ajeno, remis: "no" }],
    ["guias.sincronizar", ajeno],
    ["lista.armar", ajeno],
    ["hojas.leer", ajeno],
    ["screening.cruzar", ajeno],
    ["alpha.importar", { ...ajeno, visitaOrigen: "alpha-b" }],
    ["historico.consultar", ajeno],
    ["historico.importar", ajeno],
    ["recepcion.registrar", ajeno],
    ["archivos.leer", ajeno],
    ["caratulas.preparar", ajeno],
  ]
  for (const [operacion, cuerpo] of operaciones) {
    const respuesta = await api(coordA, { operacion, ...cuerpo })
    assert.equal(respuesta.permitido, false, operacion)
  }
  const clinica = await api(raiz, { operacion: "historico.consultar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001" })
  assert.equal(clinica.permitido, false)
  const secreto = await db.doc("centros/centro-a/conexiones/alpha").get()
  assert.equal(secreto.exists, false)
})
