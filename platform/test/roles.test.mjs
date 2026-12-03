import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getAuth } from "firebase-admin/auth"
import { getFirestore } from "firebase-admin/firestore"
import { getStorage } from "firebase-admin/storage"
import { atender } from "../functions/api.js"

const app = initializeApp({ projectId: "studyflow-rules-test", storageBucket: "studyflow-rules-test.appspot.com" })
const db = getFirestore(app)
const bucket = getStorage(app).bucket()
const api = atender(db, bucket)

async function tokenDe(uid, claims = {}) {
  if (claims.platformAdmin) await getAuth().setCustomUserClaims(uid, { platformAdmin: true })
  const custom = await getAuth().createCustomToken(uid)
  const respuesta = await fetch(`http://${process.env.FIREBASE_AUTH_EMULATOR_HOST}/identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key=demo`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: custom, returnSecureToken: true }),
  })
  const cuerpo = await respuesta.json()
  if (!cuerpo.idToken) throw new Error("el emulador de Auth no entregó token")
  return `Bearer ${cuerpo.idToken}`
}

test.before(async () => {
  const cuentas = [
    ["raiz", "raiz@ejemplo.local", { platformAdmin: true }],
    ["admin-a", "admin-a@ejemplo.local", {}],
    ["coord-a", "coord-a@ejemplo.local", {}],
    ["medico-a", "medico-a@ejemplo.local", {}],
    ["consulta-a", "consulta-a@ejemplo.local", {}],
    ["admin-b", "admin-b@ejemplo.local", {}],
    ["medico-b", "medico-b@ejemplo.local", {}],
  ]
  for (const [uid, email] of cuentas) {
    try { await getAuth().createUser({ uid, email, password: "local-123456" }) } catch { /* ya existe en el emulador */ }
  }
})

test("el superadministrador crea dos centros y no hereda permisos clínicos", async () => {
  const raiz = await tokenDe("raiz", { platformAdmin: true })
  assert.equal((await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "Centro ficticio A", administradorUid: "admin-a" })).permitido, true)
  assert.equal((await api(raiz, { operacion: "centros.crear", centroId: "centro-b", nombre: "Centro ficticio B", administradorUid: "admin-b" })).permitido, true)
  assert.equal((await api(raiz, { operacion: "centros.crear", centroId: "centro-a", nombre: "otra vez" })).motivo, "el centro ya existe")
  assert.equal((await api(raiz, { operacion: "archivos.leer", centroId: "centro-a", nombre: "nota.txt" })).permitido, false)
  assert.equal((await api(await tokenDe("admin-a"), { operacion: "centros.crear", centroId: "centro-c", nombre: "no" })).permitido, false)
})

test("cada rol opera solo dentro de su centro", async () => {
  const adminA = await tokenDe("admin-a")
  assert.equal((await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "coord-a", rol: "coordinador" })).permitido, true)
  assert.equal((await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "medico-a", rol: "medico" })).permitido, true)
  assert.equal((await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "consulta-a", rol: "consulta" })).permitido, true)
  assert.equal((await api(adminA, { operacion: "membresias.asignar", centroId: "centro-b", uid: "medico-a", rol: "medico" })).permitido, false)
  assert.equal((await api(adminA, { operacion: "membresias.asignar", centroId: "centro-a", uid: "raiz", rol: "superadministrador" })).motivo, "rol no válido")

  const casos = [
    ["coord-a", "centro-a", "identidad.ver", true],
    ["coord-a", "centro-b", "identidad.ver", false],
    ["medico-a", "centro-a", "archivo.leer", true],
    ["medico-a", "centro-a", "archivo.escribir", false],
    ["consulta-a", "centro-a", "agenda.ver", true],
    ["consulta-a", "centro-a", "identidad.ver", false],
    ["medico-b", "centro-a", "agenda.ver", false],
  ]
  for (const [uid, centroId, permiso, esperado] of casos) {
    const decision = await api(await tokenDe(uid), { operacion: "permisos.validar", centroId, permiso })
    assert.equal(decision.permitido, esperado, `${uid} ${permiso} ${centroId}`)
  }
})

test("la solicitud de acceso la resuelve el administrador de ese centro", async () => {
  const medicoB = await tokenDe("medico-b")
  const pedida = await api(medicoB, { operacion: "acceso.solicitar", centroId: "centro-a", rol: "consulta" })
  assert.equal(pedida.motivo, "pendiente")
  assert.equal((await api(medicoB, { operacion: "acceso.resolver", centroId: "centro-a", solicitudId: pedida.solicitudId, estado: "aprobada" })).permitido, false)
  const adminB = await tokenDe("admin-b")
  assert.equal((await api(adminB, { operacion: "acceso.resolver", centroId: "centro-a", solicitudId: pedida.solicitudId, estado: "aprobada" })).permitido, false)
  const adminA = await tokenDe("admin-a")
  assert.equal((await api(adminA, { operacion: "acceso.resolver", centroId: "centro-a", solicitudId: pedida.solicitudId, estado: "aprobada" })).motivo, "aprobada")
  assert.equal((await api(medicoB, { operacion: "permisos.validar", centroId: "centro-a", permiso: "agenda.ver" })).permitido, true)
  assert.equal((await api(medicoB, { operacion: "permisos.validar", centroId: "centro-a", permiso: "identidad.ver" })).permitido, false)
})

test("archivos y auditoría quedan protegidos", async () => {
  const coord = await tokenDe("coord-a")
  assert.equal((await api(coord, { operacion: "archivos.guardar", centroId: "centro-a", nombre: "nota.txt", contenido: "texto ficticio" })).permitido, true)
  assert.equal((await api(coord, { operacion: "archivos.leer", centroId: "centro-a", nombre: "nota.txt" })).contenido, "texto ficticio")
  assert.equal((await api(await tokenDe("coord-a"), { operacion: "archivos.guardar", centroId: "centro-b", nombre: "nota.txt", contenido: "no" })).permitido, false)
  const alta = await api(coord, { operacion: "auditoria.registrar", centroId: "centro-a", accion: "revisión ficticia", operacionAuditoria: "create" })
  assert.equal(alta.permitido, true)
  assert.equal((await api(await tokenDe("raiz", { platformAdmin: true }), { operacion: "auditoria.modificar", operacionAuditoria: "delete" })).permitido, false)
})
