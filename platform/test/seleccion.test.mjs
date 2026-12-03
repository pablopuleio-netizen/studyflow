import assert from "node:assert/strict"
import test from "node:test"
import { aplicarResolucion } from "../web/seleccion.mjs"

test("una respuesta tardía no pinta la sección de otra visita", () => {
  let estado = { solicitud: 0, citaActual: "ficticio-B-1", secciones: new Map() }
  function pedir(id, cuerpo) {
    const marca = ++estado.solicitud
    estado = { ...estado, solicitud: marca, citaActual: id }
    return { marca, id, cuerpo }
  }
  const primera = pedir("ficticio-B-2", { estado: "Guía vinculada", visita: "V2", candidatos: [{ id: "b-v2", alias: "V2", archivoId: "archivo-b-v2", procedimientos: ["Llamada ficticia de seguimiento"] }, { id: "b1-v1", alias: "V1", archivoId: "archivo-b1", procedimientos: ["ECG ficticio"] }] })
  const segunda = pedir("ficticio-B-1", { estado: "Guía pendiente de validación", visita: "V1", seccionId: "b-v2", archivoId: "archivo-b-v2", candidatos: [{ id: "b1-v1", alias: "V1", archivoId: "archivo-b1", procedimientos: ["ECG ficticio"] }, { id: "b2-v1", alias: "V1", archivoId: "archivo-b2", procedimientos: ["Laboratorio ficticio"] }, { id: "b-v2", alias: "V2", archivoId: "archivo-b-v2", procedimientos: ["Llamada ficticia de seguimiento"] }] })
  estado = aplicarResolucion(estado, { ...primera, citaActual: "ficticio-B-1" })
  assert.equal(estado.secciones.has("ficticio-B-2"), false)
  estado = aplicarResolucion(estado, { ...segunda, citaActual: "ficticio-B-1" })
    assert.deepEqual(estado.visibles.map(seccion => seccion.id), ["b1-v1", "b2-v1"])
    assert.equal(estado.visibles.some(seccion => seccion.id === "b-v2"), false)
  for (let vez = 0; vez < 20; vez += 1) {
    const id = vez % 2 === 0 ? "ficticio-B-2" : "ficticio-B-1"
    const pedido = pedir(id, id === "ficticio-B-2"
      ? { estado: "Guía vinculada", visita: "V2", candidatos: [{ id: "b-v2", alias: "V2", archivoId: "archivo-b-v2", procedimientos: ["Llamada ficticia de seguimiento"] }] }
      : { estado: "Alias confirmado", visita: "V1", candidatos: [{ id: "b1-v1", alias: "V1", archivoId: "archivo-b1", procedimientos: ["ECG ficticio"] }, { id: "b2-v1", alias: "V1", archivoId: "archivo-b2", procedimientos: ["Laboratorio ficticio"] }] })
    estado = aplicarResolucion(estado, { ...pedido, citaActual: id })
    assert.equal(estado.visibles.some(seccion => seccion.id === "b-v2"), id === "ficticio-B-2")
    assert.equal(estado.visibles.some(seccion => seccion.id === "b1-v1"), id === "ficticio-B-1")
  }
})
