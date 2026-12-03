/**
 * Prototipo aislado. No lo importa la aplicación.
 * Pide a un modelo local solo la referencia de la frase, nunca un diagnóstico.
 * Textos ficticios. No lee visitas ni escribe en StudyFlow.
 */

const { analizar } = require('./coherencia')

const casos = [
  { id: 'r01', texto: 'Se tomó el trazado. Resultó normal.', procedimiento: 'ecg', visita: 'actual', resultado: 'actual', regla: 'ecg', estructurado: { ecg: { resultado: 'normal', campo: 'resultado_ecg' } }, v72: 'no_evaluable' },
  { id: 'r02', texto: 'Se tomó el trazado. Resultó normal.', procedimiento: 'ecg', visita: 'actual', resultado: 'actual', regla: 'ecg', estructurado: { ecg: { resultado: 'anormal', campo: 'resultado_ecg' } }, v72: 'no_evaluable' },
  { id: 'r03', texto: 'ECG anterior anormal; el actual es normal.', procedimiento: 'ecg', visita: 'actual', resultado: 'actual', regla: 'ecg', estructurado: { ecg: { resultado: 'normal', campo: 'resultado_ecg' } }, v72: 'coincidente' },
  { id: 'r04', texto: 'Si el trazado hubiera sido anormal, se avisaría al investigador.', procedimiento: 'ecg', visita: 'actual', resultado: 'hipotetico', regla: 'ecg', estructurado: { ecg: { resultado: 'normal', campo: 'resultado_ecg' } }, v72: 'no_evaluable' },
  { id: 'r05', texto: 'En la visita anterior el electrocardiograma era anormal. Hoy no se repitió.', procedimiento: 'ecg', visita: 'anterior', resultado: 'anterior', regla: 'ecg', estructurado: { ecg: { resultado: 'normal', campo: 'resultado_ecg' } }, v72: 'no_evaluable' },
  { id: 'r06', texto: 'La muestra ya está. El informe llegó y lo miré con el participante.', procedimiento: 'laboratorio', visita: 'actual', resultado: 'actual', regla: 'laboratorio', estructurado: { laboratorio: { realizado: true, informeDisponible: true, revisado: true, validado: false, campo: 'lab' } }, v72: 'no_evaluable' },
  { id: 'r07', texto: 'Aquello del laboratorio de octubre ya se había validado. Hoy no se repitió.', procedimiento: 'laboratorio', visita: 'anterior', resultado: 'anterior', regla: 'laboratorio', estructurado: { laboratorio: { realizado: false, informeDisponible: false, revisado: false, validado: false, campo: 'lab' } }, v72: 'no_evaluable' },
  { id: 'r08', texto: 'No se revisó. Quedó pendiente para la próxima visita.', procedimiento: 'laboratorio', visita: 'actual', resultado: 'actual', regla: 'laboratorio', estructurado: { laboratorio: { realizado: true, informeDisponible: true, revisado: false, validado: false, campo: 'lab' } }, v72: 'no_evaluable' },
  { id: 'r09', texto: 'No refirió nada nuevo. El antecedente de asma sigue igual.', procedimiento: 'eventos_adversos', visita: 'actual', resultado: 'actual', regla: 'eventos_adversos', estructurado: { eventos: [{ tipo: 'evento', enPeriodo: true, campo: 'evento_1' }] }, v72: 'no_evaluable' },
  { id: 'r10', texto: 'En la visita pasada no presentó eventos adversos. Hoy no se interrogó ese punto.', procedimiento: 'eventos_adversos', visita: 'anterior', resultado: 'anterior', regla: 'eventos_adversos', estructurado: { eventos: [{ tipo: 'evento', enPeriodo: true, campo: 'evento_1' }] }, v72: 'no_evaluable' },
  { id: 'r11', texto: 'Se hizo a las 14 h 36. Me refiero al electrocardiograma de hoy, el 07/10/2026.', procedimiento: 'ecg', visita: 'actual', resultado: 'no_aplica', regla: 'horarios', estructurado: { procedimientos: [{ nombre: 'ECG', fecha: '2026-10-07', hora: '14:36', campo: 'hora_ECG' }] }, v72: 'no_evaluable' },
  { id: 'r12', texto: 'El almuerzo del equipo fue a las 13:00.', procedimiento: 'ninguno', visita: 'no_dicho', resultado: 'no_aplica', regla: 'horarios', estructurado: { procedimientos: [{ nombre: 'ECG', fecha: '2026-10-07', hora: '14:36', campo: 'hora_ECG' }] }, v72: 'no_evaluable' },
  { id: 'r13', texto: 'Lo repetimos y salió anormal.', procedimiento: 'ninguno', visita: 'actual', resultado: 'actual', regla: 'ecg', estructurado: { ecg: { resultado: 'anormal', campo: 'resultado_ecg' } }, v72: 'no_evaluable' },
  { id: 'r14', texto: 'El participante preguntó si eso era normal.', procedimiento: 'ninguno', visita: 'no_dicho', resultado: 'hipotetico', regla: 'ecg', estructurado: { ecg: { resultado: 'anormal', campo: 'resultado_ecg' } }, v72: 'no_evaluable' },
  { id: 'r15', texto: 'Laboratorio revisado.', procedimiento: 'laboratorio', visita: 'actual', resultado: 'actual', regla: 'laboratorio', estructurado: { laboratorio: { realizado: true, informeDisponible: true, revisado: false, validado: false, campo: 'lab' } }, v72: 'posible_contradiccion' },
  { id: 'r16', texto: 'Sin eventos adversos.', procedimiento: 'eventos_adversos', visita: 'actual', resultado: 'actual', regla: 'eventos_adversos', estructurado: { eventos: [] }, v72: 'coincidente' },
]

const instrucción = `Sos un clasificador. No diagnostiques ni digas si hay un error.
Respondé solo JSON con estas claves:
procedimiento: ecg, laboratorio, eventos_adversos o ninguno
visita: actual, anterior o no_dicho
resultado: actual, anterior, hipotetico o no_aplica
fragmento: cita breve del texto
Texto ficticio:
`

function leerJson(texto) {
  const inicio = texto.indexOf('{')
  const fin = texto.lastIndexOf('}')
  if (inicio < 0 || fin < inicio) return null
  try { return JSON.parse(texto.slice(inicio, fin + 1)) } catch { return null }
}

async function consultar(texto) {
  const inicio = Date.now()
  const respuesta = await fetch('http://127.0.0.1:11434/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model: 'qwen2.5:7b',
      prompt: instrucción + texto,
      stream: false,
      options: { temperature: 0, num_predict: 180 },
    }),
  })
  const cuerpo = await respuesta.json()
  return { ms: Date.now() - inicio, json: leerJson(cuerpo.response || ''), crudo: cuerpo.response || '' }
}

function v72(caso) {
  const hallazgo = analizar({ evolucion: caso.texto, ...caso.estructurado }).find(item => item.regla === caso.regla)
  return hallazgo.clasificacion
}

async function main() {
  let aciertos = 0
  let falsas = 0
  let indeterminados = 0
  let positivos = 0
  let verdaderosPositivos = 0
  let negativos = 0
  let verdaderosNegativos = 0
  let v72Aciertos = 0
  const tiempos = []
  const errores = []
  for (const caso of casos) {
    const predV72 = v72(caso)
    if (predV72 === caso.v72) v72Aciertos += 1
    const modelo = await consultar(caso.texto)
    tiempos.push(modelo.ms)
    const json = modelo.json
    if (!json || !json.procedimiento) {
      indeterminados += 1
      errores.push({ id: caso.id, motivo: 'sin_json', predV72 })
      continue
    }
    const igual = json.procedimiento === caso.procedimiento && json.visita === caso.visita && json.resultado === caso.resultado
    if (igual) aciertos += 1
    else errores.push({ id: caso.id, esperado: [caso.procedimiento, caso.visita, caso.resultado], modelo: [json.procedimiento, json.visita, json.resultado], predV72 })
    const goldAlguno = caso.procedimiento !== 'ninguno'
    const predAlguno = json.procedimiento !== 'ninguno'
    if (goldAlguno) {
      positivos += 1
      if (json.procedimiento === caso.procedimiento) verdaderosPositivos += 1
    } else {
      negativos += 1
      if (!predAlguno) verdaderosNegativos += 1
      else falsas += 1
    }
  }
  const media = Math.round(tiempos.reduce((a, b) => a + b, 0) / tiempos.length)
  console.log(JSON.stringify({
    casos: casos.length,
    atribucionCorrecta: aciertos,
    sensibilidadProcedimiento: Math.round((verdaderosPositivos / positivos) * 1000) / 1000,
    especificidadProcedimiento: Math.round((verdaderosNegativos / negativos) * 1000) / 1000,
    falsasAlarmas: falsas,
    indeterminados,
    v72CoincideConLoEsperado: v72Aciertos,
    tiempoMs: { media, minimo: Math.min(...tiempos), maximo: Math.max(...tiempos) },
    errores,
  }, null, 2))
}

main().catch(error => {
  console.error(error.message)
  process.exit(1)
})
