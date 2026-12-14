import assert from "node:assert/strict"
import test from "node:test"
import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { ORIGENES, validarEntrada } from "../functions/http.js"
import { leerCalendario } from "../functions/fuentes/calendar.js"
import { comprobarEntorno, DEMO, PROYECTO, sembrar } from "../scripts/sembrar-demo-hosting.mjs"

const raiz = join(dirname(fileURLToPath(import.meta.url)), "..")
const origenHosting = "https://studyflow-dev-49e37.web.app"
const token = "Bearer eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.demo"

test("hosting-dev publica el panel cloud con rewrite /api en São Paulo", () => {
  const firebase = JSON.parse(readFileSync(join(raiz, "firebase.json"), "utf8"))
  assert.equal(firebase.hosting.public, "hosting-dev")
  assert.deepEqual(firebase.hosting.rewrites, [{
    source: "/api",
    function: { functionId: "api", region: "southamerica-east1" },
  }])
  const panel = readFileSync(join(raiz, "hosting-dev/index.html"), "utf8")
  const config = readFileSync(join(raiz, "hosting-dev/config.js"), "utf8")
  assert.match(panel, /const api = "\/api"/)
  assert.match(panel, /identitytoolkit\.googleapis\.com\/v1\/accounts:signInWithPassword/)
  assert.match(panel, /authorization: `Bearer \$\{token\}`/)
  assert.match(config, /projectId: "studyflow-dev-49e37"/)
  assert.match(config, /centroId: "demo-hosting"/)
  const emulador = readFileSync(join(raiz, "web/index.html"), "utf8")
  assert.match(emulador, /fetch\("\/entrar"/)
  assert.match(emulador, /StudyFlow local/)
})

test("origen Hosting + Bearer pasan la puerta HTTP juntos", () => {
  assert.equal(ORIGENES.has(origenHosting), true)
  assert.equal(ORIGENES.has("https://studyflow-dev-49e37.firebaseapp.com"), true)
  const ok = validarEntrada({
    method: "POST",
    origin: origenHosting,
    encabezado: token,
    cuerpo: { operacion: "agenda.listar", centroId: DEMO.centroId, fecha: "2099-01-01" },
  })
  assert.equal(ok, null)
  const options = validarEntrada({
    method: "OPTIONS",
    origin: origenHosting,
    encabezado: "",
    cuerpo: null,
  })
  assert.equal(options.status, 204)
  const ajeno = validarEntrada({
    method: "POST",
    origin: "https://otro.ejemplo",
    encabezado: token,
    cuerpo: { operacion: "agenda.listar" },
  })
  assert.equal(ajeno.status, 403)
  const sinToken = validarEntrada({
    method: "POST",
    origin: origenHosting,
    encabezado: "",
    cuerpo: { operacion: "agenda.listar" },
  })
  assert.equal(sinToken.status, 401)
})

test("calendario ficticio del centro demo-hosting", async () => {
  const lectura = await leerCalendario({ centroId: DEMO.centroId, fecha: "2099-01-01" })
  assert.equal(lectura.ok, true)
  assert.equal(lectura.origen, "calendar-ficticio")
  assert.equal(lectura.eventos.length, 2)
  assert.equal(lectura.eventos[0].participanteId, "FD-001")
  assert.equal(lectura.eventos[0].id, "ficticio-D-1")
})

test("seed demo-hosting aborta fuera de DEV, con emuladores o sin contraseña", () => {
  assert.equal(PROYECTO, "studyflow-dev-49e37")
  assert.equal(comprobarEntorno({ env: { STUDYFLOW_DEMO_PASSWORD: "secreto-demo-1", GCLOUD_PROJECT: "otro" } }).ok, false)
  assert.equal(comprobarEntorno({
    env: {
      STUDYFLOW_DEMO_PASSWORD: "secreto-demo-1",
      GCLOUD_PROJECT: PROYECTO,
      FIRESTORE_EMULATOR_HOST: "127.0.0.1:8080",
    },
  }).ok, false)
  assert.equal(comprobarEntorno({ env: { GCLOUD_PROJECT: PROYECTO } }).ok, false)
  assert.equal(comprobarEntorno({
    env: { STUDYFLOW_DEMO_PASSWORD: "secreto-demo-1", GCLOUD_PROJECT: PROYECTO },
  }).ok, true)
})

test("seed demo-hosting aborta si el usuario o el centro ya existen", async () => {
  const password = "secreto-demo-1"
  const authColision = {
    async getUser() { return { uid: DEMO.uid } },
    async getUserByEmail() { throw Object.assign(new Error("x"), { code: "auth/user-not-found" }) },
  }
  const r1 = await sembrar({ auth: authColision, db: { doc() { return { async get() { return { exists: false } } } } }, password })
  assert.equal(r1.ok, false)
  assert.match(r1.motivo, /colisión: ya existe el usuario/)

  const authLibre = {
    async getUser() { throw Object.assign(new Error("x"), { code: "auth/user-not-found" }) },
    async getUserByEmail() { throw Object.assign(new Error("x"), { code: "auth/user-not-found" }) },
  }
  const r2 = await sembrar({
    auth: authLibre,
    db: { doc() { return { async get() { return { exists: true } } } } },
    password,
  })
  assert.equal(r2.ok, false)
  assert.match(r2.motivo, /colisión: ya existe el centro/)
})
