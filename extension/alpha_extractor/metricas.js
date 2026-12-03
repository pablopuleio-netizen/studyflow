const { analizar } = require('./coherencia')
const { casos } = require('./' + (process.argv[2] || 'eval-casos'))

const porRegla = {}
for (const caso of casos) {
  const pred = analizar({ ...caso, evolucion: caso.texto }).find(item => item.regla === caso.regla).clasificacion
  const grupo = porRegla[caso.regla] || (porRegla[caso.regla] = { tp: 0, fp: 0, fn: 0, tn: 0, indeterminados: 0, n: 0 })
  grupo.n += 1
  const positivo = caso.esperado === 'posible_contradiccion'
  const alerta = pred === 'posible_contradiccion'
  if (pred === 'sin_datos' || caso.esperado === 'sin_datos') {
    grupo.indeterminados += 1
    if (positivo && !alerta) grupo.fn += 1
    if (alerta && !positivo) grupo.fp += 1
    continue
  }
  if (positivo && alerta) grupo.tp += 1
  else if (positivo && !alerta) grupo.fn += 1
  else if (!positivo && alerta) grupo.fp += 1
  else grupo.tn += 1
}

function razon(parte, total) {
  if (!total) return null
  return Math.round((parte / total) * 1000) / 1000
}

const salida = {}
for (const [regla, grupo] of Object.entries(porRegla)) {
  salida[regla] = {
    ...grupo,
    sensibilidad: razon(grupo.tp, grupo.tp + grupo.fn),
    especificidad: razon(grupo.tn, grupo.tn + grupo.fp),
    precision: razon(grupo.tp, grupo.tp + grupo.fp),
  }
}
console.log(JSON.stringify({ casos: casos.length, salida }, null, 2))
