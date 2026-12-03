import assert from 'node:assert/strict'
import test from 'node:test'
import { containsLogistics, medicalDetailText, medicalListText, pendingLabels, sanitizeMedicalText } from './src/medicalView.js'

const dirty = {
  participant_id: 'DEMO100-001',
  participant_name: 'Participante demostración (Calle Falsa 123, piso 4, barrio Centro)',
  protocol: 'ESTUDIO FICTICIO',
  visit: 'V2',
  physician: 'Gaby',
  modality: 'Telefónica',
  operational_modality: 'Telefónica',
  protocol_modality: 'Sin matriz validada',
  matrix_linked: false,
  identifier_status: 'candidato',
  alerts: [{ message: 'Alerta operativa: verificar coordinación de traslado.' }],
}

test('la lista lateral y el panel central no muestran domicilio ni teléfono', () => {
  const list = medicalListText(dirty)
  const detail = medicalDetailText(dirty)
  assert.equal(containsLogistics(list), false)
  assert.equal(containsLogistics(detail), false)
  assert.equal(list.includes('Calle'), false)
  assert.equal(detail.includes('piso'), false)
  assert.equal(detail.includes('barrio'), false)
  assert.match(sanitizeMedicalText(dirty.participant_name), /^Participante demostración$/)
})

test('los pendientes son etiquetas breves y no repiten el encabezado', () => {
  const labels = pendingLabels(dirty)
  assert.ok(labels.includes('Matriz pendiente.'))
  assert.ok(labels.includes('Participante pendiente de validar.'))
  assert.equal(labels.some(label => label.includes('Participante demostración')), false)
})
