import assert from 'node:assert/strict'
import test from 'node:test'
import {
  componerVistaOperativa,
  esAlertaSistema,
  filtrarAvisosCaratula,
  itemCoincideCaratula,
} from './caratulaAvisos'

test('ítems completos: ignora formato y conserva condiciones', () => {
  assert.equal(itemCoincideCaratula('Laboratorio', 'laboratorio.'), true)
  assert.equal(itemCoincideCaratula('· ECG', 'ECG'), true)
  assert.equal(itemCoincideCaratula('Laboratorio', 'Laboratorio — traer muestra en ayunas'), false)
  assert.equal(itemCoincideCaratula('ECG 08:30', 'ECG'), false)
  assert.equal(itemCoincideCaratula('Aplicación SEACLIMATA 30 minutos:', 'Aplicación SE ACLIMATA 30 minutos:'), true)
  assert.equal(itemCoincideCaratula('SE ROTA ZONA DEAPLICACIÓN', 'SE ROTA ZONA DE APLICACIÓN.'), true)
  assert.equal(itemCoincideCaratula('Compliance / Evaluar adherencia', 'Compliance / Evaluar adherencia'), true)
  assert.equal(itemCoincideCaratula('no citar laboratorio', 'laboratorio'), false)
})

test('con ESQUEMAS: coincidencia sin realce; mezcla e indicación con etiqueta', () => {
  const vista = componerVistaOperativa({
    procedimientosEsquemas: ['Laboratorio', 'ECG'],
    avisosCalendar: [
      'Laboratorio',
      'Laboratorio — traer muestra en ayunas',
      'Remís a las 07:45',
      'No citar',
    ],
  })
  assert.equal(vista.origen, 'esquemas')
  assert.deepEqual(vista.procedimientos, ['Laboratorio', 'ECG'])
  assert.deepEqual(vista.enfatizados, [])
  assert.ok(vista.avisos.includes('Laboratorio — traer muestra en ayunas'))
  assert.ok(vista.avisos.includes('Remís a las 07:45'))
  assert.ok(vista.avisos.includes('No citar'))
  assert.ok(!vista.avisos.includes('Laboratorio'))
  assert.ok(vista.avisosEtiquetaCalendar.includes('Laboratorio — traer muestra en ayunas'))
  assert.ok(vista.avisosEtiquetaCalendar.includes('Remís a las 07:45'))
  assert.ok(!vista.avisosEtiquetaCalendar.includes('No citar'))
  assert.equal(esAlertaSistema('No citar'), true)
})

test('GZBO V16 y ZENITH Mes 6: trazas reales sin proc-enfatizado en coincidencias', () => {
  const gzbo = componerVistaOperativa({
    procedimientosEsquemas: [
      "EA´s (1º evaluar EA´s y documentar en la HC con horario)",
      'CONSULTA (medicación concomitante / Consejos de vida saludable / Examen físico / revisar formación sobre inyecciones)',
      'REFUERZO ESTILO DE VIDA SALUDABLE',
      'IWRS (dispensa)',
      'Compliance / Evaluar adherencia',
      'EN PAGINA 72 DEL PROTOCOLO ESTA LA ELECCION DE DOSIS DE IWRS QUE SE PRECISE',
    ],
    avisosCalendar: [
      "EA´s (1º evaluar EA´s y documentar en la HC con horario)",
      'REFUERZO ESTILO DE VIDA SALUDABLE',
      'Compliance / Evaluar adherencia',
      'Matriz protocolar no vinculada.',
    ],
  })
  assert.equal(gzbo.origen, 'esquemas')
  assert.deepEqual(gzbo.enfatizados, [])
  assert.ok(!gzbo.avisos.includes('Compliance / Evaluar adherencia'))
  assert.ok(gzbo.procedimientos.includes('Compliance / Evaluar adherencia'))
  assert.ok(!gzbo.avisosEtiquetaCalendar.includes('Matriz protocolar no vinculada.'))

  const zenith = componerVistaOperativa({
    procedimientosEsquemas: [
      'AES/ Endpoint',
      'LABO Y test de embarazo.',
      'Aplicación SE ACLIMATA 30 minutos:',
      'SE ROTA ZONA DE APLICACIÓN.',
    ],
    avisosCalendar: [
      'Aplicación SEACLIMATA 30 minutos:',
      'SE ROTA ZONA DEAPLICACIÓN',
      'Matriz protocolar no vinculada.',
    ],
  })
  assert.equal(zenith.origen, 'esquemas')
  assert.deepEqual(zenith.enfatizados, [])
  assert.ok(!zenith.avisos.includes('Aplicación SEACLIMATA 30 minutos:'))
  assert.ok(!zenith.avisos.includes('SE ROTA ZONA DEAPLICACIÓN'))
})

test('sin esquema: coincidencia completa sin realce; fuzzy sí realza; sin etiqueta Calendar', () => {
  const exacta = componerVistaOperativa({
    procedimientosCalendar: ['Laboratorio', 'ECG'],
    avisosCalendar: ['Laboratorio', 'Traer ayuno'],
  })
  assert.equal(exacta.origen, 'calendar')
  assert.ok(!exacta.enfatizados.includes('Laboratorio'))
  assert.deepEqual(exacta.avisosEtiquetaCalendar, [])
  assert.ok(exacta.avisos.includes('Traer ayuno'))

  const fuzzy = componerVistaOperativa({
    procedimientosCalendar: ['Laboratorio'],
    avisosCalendar: ['lab'],
  })
  assert.equal(fuzzy.origen, 'calendar')
  assert.ok(fuzzy.enfatizados.includes('Laboratorio') || fuzzy.avisos.includes('lab'))
})

test('EA´s con horario no vira a aviso si coincide con el procedimiento', () => {
  const eas = "EA´s (1º evaluar EA´s y documentar en la HC con horario)"
  const porEsquema = componerVistaOperativa({
    procedimientosEsquemas: [eas, 'Compliance / Evaluar adherencia', 'REFUERZO ESTILO DE VIDA SALUDABLE'],
    avisosCalendar: [eas, 'Compliance / Evaluar adherencia', 'REFUERZO ESTILO DE VIDA SALUDABLE'],
  })
  assert.deepEqual(porEsquema.enfatizados, [])
  assert.ok(!porEsquema.avisos.includes(eas))
  assert.ok(!porEsquema.avisos.includes('Compliance / Evaluar adherencia'))
  assert.ok(!porEsquema.avisos.includes('REFUERZO ESTILO DE VIDA SALUDABLE'))

  const porCalendar = componerVistaOperativa({
    procedimientosCalendar: [eas, 'Compliance / Evaluar adherencia', 'REFUERZO ESTILO DE VIDA SALUDABLE'],
    avisosCalendar: [eas, 'Compliance / Evaluar adherencia', 'REFUERZO ESTILO DE VIDA SALUDABLE'],
  })
  assert.deepEqual(porCalendar.enfatizados, [])
  assert.ok(!porCalendar.avisos.includes(eas))
  assert.ok(!porCalendar.avisos.includes('Compliance / Evaluar adherencia'))
})

test('AMBITION V5 RETEST conserva presentación calendar', () => {
  const vista = componerVistaOperativa({
    procedimientosCalendar: ['Laboratorio'],
    avisosCalendar: ['RETEST (según Calendar)', 'Hay que repetir hemograma'],
  })
  assert.equal(vista.origen, 'calendar')
  assert.ok(vista.procedimientos.includes('Laboratorio'))
  assert.ok(vista.avisos.some(a => /retest|repetir/i.test(a)))
  assert.deepEqual(vista.avisosEtiquetaCalendar, [])
})

test('filtrarAvisosCaratula sin enfatizar no marca coincidencias', () => {
  const filtrado = filtrarAvisosCaratula(
    ['Laboratorio'],
    ['laboratorio.', 'Laboratorio — traer muestra en ayunas'],
    { enfatizarCoincidencias: false },
  )
  assert.deepEqual(filtrado.enfatizados, [])
  assert.deepEqual(filtrado.avisos, ['Laboratorio — traer muestra en ayunas'])
  assert.deepEqual(filtrado.avisosEtiquetaCalendar, ['Laboratorio — traer muestra en ayunas'])
})
