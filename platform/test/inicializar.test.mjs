import assert from "node:assert/strict"
import test from "node:test"
import { initializeApp } from "firebase-admin/app"
import { getFirestore } from "firebase-admin/firestore"
import { inicializarCemedic } from "../functions/inicializar.js"

initializeApp({ projectId: "studyflow-rules-test" })
const db = getFirestore()

test("cemedic se completa una vez y la repetición no lo duplica", { concurrency: false }, async () => {
  await db.doc("centros/cemedic").set({
    nombre: "CEMEDIC",
    codigo: "cemedic",
    estado: "activo",
    entorno: "piloto",
    notaLocal: "conservar",
  })
  const primera = await inicializarCemedic(db)
  const segunda = await inicializarCemedic(db)
  const tercera = await inicializarCemedic(db)
  assert.equal(primera.motivo, "completado")
  assert.equal(segunda.motivo, "ya presente")
  assert.equal(tercera.motivo, "ya presente")
  const ficha = (await db.doc("centros/cemedic").get()).data()
  assert.equal(ficha.nombre, "CEMEDIC")
  assert.equal(ficha.codigo, "cemedic")
  assert.equal(ficha.estado, "activo")
  assert.equal(ficha.entorno, "piloto")
  assert.equal(ficha.notaLocal, "conservar")
  assert.equal(ficha.datosClinicosPermitidos, false)
  assert.equal((await db.collection("centros").get()).size, 1)
  assert.equal((await db.collection("centros/cemedic/auditoria").get()).size, 0)
})
