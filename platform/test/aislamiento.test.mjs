import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import test from "node:test"
import { decidirAcceso, decidirAuditoria, permisosDe } from "../functions/autorizacion.js"
import { estadoAcceso, modificarAuditoria, registrarAuditoria } from "../functions/index.js"

const reglas = readFileSync(new URL("../firestore.rules", import.meta.url), "utf8")
const storage = readFileSync(new URL("../storage.rules", import.meta.url), "utf8")
const entornos = JSON.parse(readFileSync(new URL("../entornos.json", import.meta.url), "utf8"))

function membresia(centroId, roles) {
  return { centroId, roles, activo: true, hasta: null }
}

test("dos centros ficticios no se cruzan", () => {
  const medicoA = { uid: "user-a", platformAdmin: false }
  const deA = membresia("centro-a", ["medico"])
  assert.equal(decidirAcceso({ auth: medicoA, centroPedido: "centro-a", membresia: deA, permiso: "agenda.ver" }).permitido, true)
  assert.equal(decidirAcceso({ auth: medicoA, centroPedido: "centro-b", membresia: deA, permiso: "agenda.ver" }).motivo, "sin membresía vigente en el centro")
  assert.equal(decidirAcceso({ auth: null, centroPedido: "centro-a", membresia: deA, permiso: "agenda.ver" }).motivo, "sin identidad")
})

test("la consulta no ve identidad y el médico sí, solo en su centro", () => {
  const consulta = membresia("centro-a", ["consulta"])
  assert.equal(decidirAcceso({ auth: { uid: "c" }, centroPedido: "centro-a", membresia: consulta, permiso: "identidad.ver" }).permitido, false)
  assert.equal(permisosDe(["consulta"]).includes("identidad.ver"), false)
  assert.equal(permisosDe(["medico"]).includes("identidad.ver"), true)
})

test("el superadministrador no lee la agenda de un centro", () => {
  const raiz = { uid: "raiz", platformAdmin: true }
  assert.equal(decidirAcceso({ auth: raiz, centroPedido: "centro-a", membresia: null, permiso: "agenda.ver" }).permitido, false)
  assert.equal(decidirAcceso({ auth: raiz, centroPedido: null, membresia: null, permiso: "centro.crear" }).permitido, true)
  assert.equal(decidirAcceso({ auth: { uid: "user-a" }, centroPedido: null, membresia: null, permiso: "centro.crear" }).permitido, false)
})

test("los datos clínicos siguen cerrados aunque el miembro tenga permiso", () => {
  const admin = membresia("centro-b", ["administrador"])
  const decision = decidirAcceso({
    auth: { uid: "admin-b" },
    centroPedido: "centro-b",
    membresia: admin,
    permiso: "clinico.leer",
    datosClinicosPermitidos: entornos.prod.datosClinicosPermitidos,
  })
  assert.equal(decision.permitido, false)
  assert.equal(decision.motivo, "datos clínicos no habilitados")
})

test("la auditoría no se modifica ni se elimina, tampoco por la plataforma", () => {
  assert.equal(decidirAuditoria("create").permitido, true)
  assert.equal(decidirAuditoria("update").permitido, false)
  assert.equal(decidirAuditoria("delete").permitido, false)
})

test("las reglas niegan al cliente la clínica, la auditoría y el storage", () => {
  assert.match(reglas, /match \/clinico\/\{documento=\*\*\} \{\s*allow read, write: if false;/s)
  assert.match(reglas, /match \/auditoria\/\{eventoId\} \{\s*allow read, create, update, delete: if false;/s)
  assert.match(storage, /allow read, write: if false;/)
  assert.equal(entornos.frontend.acopladoAlBackend, false)
  assert.equal(entornos.prod.respaldo.copiaIndependiente.includes("retención bloqueada"), true)
})

function baseFicticia() {
  const docs = new Map()
  const guardar = (ruta, datos) => docs.set(ruta, datos)
  guardar("centros/centro-a/miembros/user-a", membresia("centro-a", ["medico"]))
  guardar("centros/centro-b/miembros/user-b", membresia("centro-b", ["coordinador"]))
  return {
    doc(ruta) {
      return {
        async get() {
          return { exists: docs.has(ruta), data: () => docs.get(ruta) }
        },
      }
    },
    collection(ruta) {
      return {
        doc() {
          const id = "evento-1"
          return {
            id,
            async create(datos) {
              const clave = `${ruta}/${id}`
              if (docs.has(clave)) throw new Error("ya existe")
              docs.set(clave, datos)
            },
          }
        },
      }
    },
  }
}

test("la función cruza identidad y membresía de los dos centros", async () => {
  const db = baseFicticia()
  const consultar = estadoAcceso(db, false)
  assert.equal((await consultar({ uid: "user-a" }, { centroId: "centro-a", permiso: "agenda.ver" })).permitido, true)
  assert.equal((await consultar({ uid: "user-a" }, { centroId: "centro-b", permiso: "agenda.ver" })).permitido, false)
  assert.equal((await consultar({ uid: "user-b" }, { centroId: "centro-a", permiso: "lista.ver" })).permitido, false)
  assert.equal((await consultar(null, { centroId: "centro-a", permiso: "agenda.ver" })).motivo, "sin identidad")
})

test("registrar auditoría agrega y modificar la rechaza", async () => {
  const db = baseFicticia()
  const alta = await registrarAuditoria(db)({ uid: "user-b" }, { centroId: "centro-b", accion: "alta de miembro", operacion: "create" })
  assert.equal(alta.permitido, true)
  const cambio = await modificarAuditoria()({ uid: "raiz", platformAdmin: true }, { operacion: "delete" })
  assert.equal(cambio.permitido, false)
  const ajena = await registrarAuditoria(db)({ uid: "user-a" }, { centroId: "centro-b", accion: "intento", operacion: "create" })
  assert.equal(ajena.permitido, false)
})
