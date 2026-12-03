const assert = require('assert')
const { analizar } = require('./coherencia')

const casos = [
  { nombre: 'ecg normal contra anormal', esperado: 'posible_contradiccion', regla: 'ecg', entrada: { evolucion: 'ECG normal.', ecg: { resultado: 'anormal', campo: 'resultado_ecg' } } },
  { nombre: 'ecg anormal contra normal', esperado: 'posible_contradiccion', regla: 'ecg', entrada: { evolucion: 'El ECG resultó anormal.', ecg: { resultado: 'normal', campo: 'resultado_ecg' } } },
  { nombre: 'niega eventos y hay uno', esperado: 'posible_contradiccion', regla: 'eventos_adversos', entrada: { evolucion: 'No presenta eventos adversos.', eventos: [{ tipo: 'evento', enPeriodo: true, campo: 'evento_1' }] } },
  { nombre: 'dice revisado y no lo está', esperado: 'posible_contradiccion', regla: 'laboratorio', entrada: { evolucion: 'Laboratorio revisado.', laboratorio: { realizado: true, informeDisponible: true, revisado: false, validado: false, campo: 'lab' } } },
  { nombre: 'dice validado y no lo está', esperado: 'posible_contradiccion', regla: 'laboratorio', entrada: { evolucion: 'Laboratorio validado.', laboratorio: { realizado: true, informeDisponible: true, revisado: true, validado: false, campo: 'lab' } } },
  { nombre: 'hora de ecg distinta el mismo día', esperado: 'posible_contradiccion', regla: 'horarios', entrada: { evolucion: 'ECG a las 10:00 del 07/10/2026.', procedimientos: [{ nombre: 'ECG', fecha: '2026-10-07', hora: '14:36', campo: 'hora_ecg' }] } },
  { nombre: 'ecg normal coincide', esperado: 'coincidente', regla: 'ecg', entrada: { evolucion: 'ECG normal.', ecg: { resultado: 'normal', campo: 'resultado_ecg' } } },
  { nombre: 'sin cambios no es normal', esperado: 'no_evaluable', regla: 'ecg', entrada: { evolucion: 'ECG sin cambios significativos.', ecg: { resultado: 'normal', campo: 'resultado_ecg' } } },
  { nombre: 'sin cambios no es anormal', esperado: 'no_evaluable', regla: 'ecg', entrada: { evolucion: 'ECG sin cambios significativos.', ecg: { resultado: 'anormal', campo: 'resultado_ecg' } } },
  { nombre: 'incertidumbre', esperado: 'no_evaluable', regla: 'ecg', entrada: { evolucion: 'ECG posiblemente normal.', ecg: { resultado: 'anormal', campo: 'resultado_ecg' } } },
  { nombre: 'realizado no implica revisado', esperado: 'coincidente', regla: 'laboratorio', entrada: { evolucion: 'Laboratorio realizado.', laboratorio: { realizado: true, informeDisponible: false, revisado: false, validado: false, campo: 'lab' } } },
  { nombre: 'antecedente no es evento', esperado: 'no_evaluable', regla: 'eventos_adversos', entrada: { evolucion: 'Antecedente de hipertensión.', eventos: [{ tipo: 'antecedente', enPeriodo: true, campo: 'antecedente' }] } },
  { nombre: 'niega y solo hay antecedente', esperado: 'coincidente', regla: 'eventos_adversos', entrada: { evolucion: 'Sin eventos adversos.', eventos: [{ tipo: 'antecedente', enPeriodo: true, campo: 'antecedente' }] } },
  { nombre: 'cita no es hora de procedimiento', esperado: 'no_evaluable', regla: 'horarios', entrada: { evolucion: 'La próxima cita es a las 10:00.', procedimientos: [{ nombre: 'ECG', fecha: '2026-10-07', hora: '14:36', campo: 'hora_ecg' }] } },
  { nombre: 'hora sin fecha', esperado: 'sin_datos', regla: 'horarios', entrada: { evolucion: 'ECG a las 14:36.', procedimientos: [{ nombre: 'ECG', fecha: '2026-10-07', hora: '14:36', campo: 'hora_ecg' }] } },
  { nombre: 'hora y fecha coinciden', esperado: 'coincidente', regla: 'horarios', entrada: { evolucion: 'ECG a las 14:36 del 07/10/2026.', procedimientos: [{ nombre: 'ECG', fecha: '2026-10-07', hora: '14:36', campo: 'hora_ecg' }] } },
]

let verdaderos = 0
let falsas = 0
for (const caso of casos) {
  const hallazgo = analizar(caso.entrada).find(item => item.regla === caso.regla)
  const alarma = hallazgo.clasificacion === 'posible_contradiccion'
  const debiaAlarmar = caso.esperado === 'posible_contradiccion'
  if (alarma === debiaAlarmar && hallazgo.clasificacion === caso.esperado) verdaderos += 1
  else falsas += 1
  assert.strictEqual(hallazgo.clasificacion, caso.esperado, caso.nombre)
  assert.strictEqual(JSON.stringify(hallazgo).includes('ECG normal'), false)
  assert.ok(!('fragmento' in hallazgo))
}
console.log(JSON.stringify({ casos: casos.length, aciertos: verdaderos, falsasAlarmas: falsas }))
