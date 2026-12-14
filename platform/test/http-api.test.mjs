import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { codigoDe, validarEntrada } from "../functions/http.js"

const url = `http://127.0.0.1:${process.env.STUDYFLOW_FUNCTIONS_PORT || "5101"}/studyflow-rules-test/southamerica-east1/api`
initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" })

async function tokenDe(uid, claims = {}) {
  try { await getAuth().createUser({ uid, email: `${uid}@ejemplo.local` }) } catch { /* ya existe */ }
  if (claims.platformAdmin) await getAuth().setCustomUserClaims(uid, { platformAdmin: true })
  const custom = await getAuth().createCustomToken(uid)
  const respuesta = await fetch(`http://${process.env.FIREBASE_AUTH_EMULATOR_HOST}/identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key=demo`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: custom, returnSecureToken: true }),
  })
  return (await respuesta.json()).idToken
}

async function post(token, cuerpo, origen) {
  return fetch(url, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      ...(token ? { authorization: `Bearer ${token}` } : {}),
      ...(origen ? { origin: origen } : {}),
    },
    body: JSON.stringify(cuerpo),
  })
}

test("la función HTTP exige token, origen y centro", { concurrency: false }, async () => {
  assert.equal(validarEntrada({ method: "GET", origin: "", encabezado: "Bearer a", cuerpo: { operacion: "x" } }).status, 405)
  assert.equal(validarEntrada({ method: "POST", origin: "https://otro.ejemplo", encabezado: "Bearer a", cuerpo: { operacion: "x" } }).status, 403)
  assert.equal(codigoDe({ permitido: false, motivo: "operación desconocida" }).status, 404)

  const sinToken = await post("", { operacion: "agenda.listar", centroId: "centro-a", fecha: "2099-01-01" })
  assert.equal(sinToken.status, 401)
  const origen = await post("token-falso", { operacion: "agenda.listar" }, "https://otro.ejemplo")
  assert.equal(origen.status, 403)

  const raiz = await tokenDe("raiz-http", { platformAdmin: true })
  const alta = await post(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-http-a" })
  assert.equal(alta.status, 200)
  await post(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-http-b" })
  const adminA = await tokenDe("admin-http-a")
  const adminB = await tokenDe("admin-http-b")
  await post(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-http-a", rol: "coordinador" })
  await post(adminB, { operacion: "membresias.asignar", centroId: "centro-b", uid: "coord-http-b", rol: "coordinador" })
  const coordA = await tokenDe("coord-http-a")
  const coordB = await tokenDe("coord-http-b")
  const agenda = await post(coordA, { operacion: "agenda.sincronizar", centroId: "centro-a", fecha: "2099-01-01" }, "http://127.0.0.1:5173")
  assert.equal(agenda.status, 200)
  assert.equal(agenda.headers.get("access-control-allow-origin"), "http://127.0.0.1:5173")
  const origenHosting = "https://studyflow-dev-49e37.web.app"
  const hosting = await post(coordA, { operacion: "agenda.listar", centroId: "centro-a", fecha: "2099-01-01" }, origenHosting)
  assert.equal(hosting.status, 200)
  assert.equal(hosting.headers.get("access-control-allow-origin"), origenHosting)
  assert.equal((await hosting.json()).permitido, true)
  const cruce = await post(coordA, { operacion: "agenda.listar", centroId: "centro-b", fecha: "2099-01-01" })
  assert.equal(cruce.status, 403)
  const ajeno = await post(coordB, { operacion: "historico.importar", centroId: "centro-a", protocolo: "PROTOCOLO FICTICIO", participanteId: "FA-001", visita: "V1" })
  assert.equal(ajeno.status, 403)
  const desconocida = await post(coordA, { operacion: "no.existe" })
  assert.equal(desconocida.status, 404)
})
