/** Análisis local por oraciones. El fragmento no se envía a StudyFlow ni a un servicio externo. */

const INCERTIDUMBRE = /posiblemente|probable|no se puede descartar|dudoso|hipot[eé]tic|en caso de que|si fuera/i
const HISTORICO = /visita anterior|visita previa|anteriormente|previamente|ya cerrado|de una visita anterior/
const ACTUAL = /\bhoy\b|el actual|esta visita|en esta visita|actualmente/
const PREGUNTA = /\?|pregunt[oó]|consult[oó] si|si el |si era |si fue |si hab[ií]a /
const MESES = { enero: '01', febrero: '02', marzo: '03', abril: '04', mayo: '05', junio: '06', julio: '07', agosto: '08', septiembre: '09', setiembre: '09', octubre: '10', noviembre: '11', diciembre: '12' }
const PROCEDIMIENTOS = ['signos vitales', 'electrocardiograma', 'cuestionarios', 'consentimiento', 'laboratorio', 'ecg']

function ver(entrada) {
  return [horarios(entrada), electrocardiograma(entrada), eventosAdversos(entrada), laboratorio(entrada)].map(item => ({
    ...resultadoMinimo(item),
    fragmento: fragmento(entrada.evolucion, item.regla),
  }))
}

function analizar(entrada) {
  return ver(entrada).map(resultadoMinimo)
}

function fragmento(texto, regla) {
  const origen = texto || ''
  const pista = { horarios: /\d{1,2}[:.h]\s*\d{2}/i, ecg: /electrocardiograma|ecg/i, eventos_adversos: /eventos adversos|antecedente/i, laboratorio: /laboratorio/i }[regla]
  const hallazgo = origen.match(pista || /$/)
  if (!hallazgo) return ''
  const inicio = Math.max(0, hallazgo.index - 12)
  return origen.slice(inicio, hallazgo.index + hallazgo[0].length + 12)
}

function resultadoMinimo(item) {
  return {
    regla: item.regla,
    clasificacion: item.clasificacion,
    visita: item.visita || null,
    formulario: item.formulario || null,
    campo: item.campo || null,
    motivo: item.motivo,
  }
}

function oraciones(texto) {
  return (texto || '').split(/(?<=[.!?;])\s+/).map(item => item.trim()).filter(Boolean)
}

function esHistorica(oracion) {
  return HISTORICO.test(oracion) && !ACTUAL.test(oracion)
}

function esPregunta(oracion) {
  return PREGUNTA.test(oracion)
}

function horarios(entrada) {
  const texto = entrada.evolucion || ''
  const menciones = []
  let fechaVigente = null
  for (const oracion of oraciones(texto)) {
    const fecha = fechaDe(oracion) || (/\bmismo d[ií]a\b/i.test(oracion) ? fechaVigente : null)
    if (fecha && !esHistorica(oracion)) fechaVigente = fecha
    if (esHistorica(oracion) || esPregunta(oracion)) continue
    for (const hora of horasDe(oracion)) {
      const procedimiento = procedimientoCercano(oracion, hora.indice)
      menciones.push({ hora: hora.valor, procedimiento, fecha, oracion })
    }
  }
  if (!menciones.length) {
    const hayHora = horasDe(texto).length > 0
    return base('horarios', hayHora ? 'no_evaluable' : 'sin_datos', hayHora ? 'la hora no está ligada a un procedimiento actual' : 'la evolución no documenta un horario de procedimiento', null, null)
  }
  const ligadas = menciones.filter(item => item.procedimiento)
  if (!ligadas.length) return base('horarios', 'no_evaluable', 'la hora no está ligada a un procedimiento', null, null)
  let coincidentes = 0
  for (const mencion of ligadas) {
    const registrado = (entrada.procedimientos || []).find(item => mismoProcedimiento(item.nombre, mencion.procedimiento))
    if (!registrado) return base('horarios', 'sin_datos', 'no hay un procedimiento estructurado para comparar', mencion.procedimiento, null)
    if (!mencion.fecha || !registrado.fecha) return base('horarios', 'sin_datos', 'falta la fecha para comparar la hora', mencion.procedimiento, registrado.campo)
    if (mencion.fecha !== registrado.fecha || mencion.hora !== normalizarHora(registrado.hora)) {
      return base('horarios', 'posible_contradiccion', 'la fecha u hora del procedimiento no coincide', mencion.procedimiento, registrado.campo)
    }
    coincidentes += 1
  }
  return base('horarios', 'coincidente', coincidentes > 1 ? 'las fechas y horas mencionadas coinciden' : 'la fecha y la hora coinciden', ligadas[0].procedimiento, null)
}

function electrocardiograma(entrada) {
  const texto = entrada.evolucion || ''
  if (!/electrocardiograma|\becg\b/i.test(texto)) return base('ecg', 'no_evaluable', 'la evolución no afirma un resultado de ECG', null, null)
  if (/sin ecg|no se (tom[oó]|realiz[oó]|hizo)( el)? ecg/i.test(texto)) return base('ecg', 'no_evaluable', 'la evolución indica que el ECG no se evaluó', null, null)
  const dichos = []
  let huboIncertidumbre = false
  let tema = false
  for (const oracion of oraciones(texto)) {
    const menciona = /electrocardiograma|\becg\b/i.test(oracion)
    if (menciona) tema = true
    else if (tema && /el actual|esta visita|resultado/i.test(oracion)) tema = true
    else tema = false
    if (!tema) continue
    if (esPregunta(oracion) || esHistorica(oracion) || INCERTIDUMBRE.test(oracion) || /sin cambios significativos|dentro de l[ií]mites|alterado/i.test(oracion)) {
      huboIncertidumbre = true
      continue
    }
    const dicho = resultadoEcg(oracion)
    if (dicho) dichos.push(dicho)
  }
  const unicos = [...new Set(dichos)]
  if (unicos.length > 1) return base('ecg', 'no_evaluable', 'el texto afirma resultados actuales distintos', 'resultado', null)
  if (!unicos.length) return base('ecg', 'no_evaluable', huboIncertidumbre ? 'la frase no equivale a un resultado actual' : 'no hay una afirmación explícita de normal o anormal', 'resultado', entrada.ecg && entrada.ecg.campo)
  if (!entrada.ecg || !entrada.ecg.resultado) return base('ecg', 'sin_datos', 'no hay resultado estructurado', 'resultado', null)
  const igual = unicos[0] === entrada.ecg.resultado
  return base('ecg', igual ? 'coincidente' : 'posible_contradiccion', igual ? 'el texto y el resultado coinciden' : 'el texto contradice el resultado estructurado', 'resultado', entrada.ecg.campo)
}

function resultadoEcg(oracion) {
  const actual = oracion.replace(/ecg anterior[^.;]*/ig, ' ').replace(/electrocardiograma anterior[^.;]*/ig, ' ')
  if (/anormal/i.test(actual)) return 'anormal'
  if (/\bnormal\b/i.test(actual)) return 'normal'
  return null
}

function eventosAdversos(entrada) {
  const texto = entrada.evolucion || ''
  const niega = oraciones(texto).some(oracion => !esHistorica(oracion) && !esPregunta(oracion) && niegaEventos(oracion))
  if (!niega) return base('eventos_adversos', 'no_evaluable', /antecedente/i.test(texto) ? 'un antecedente no es un evento adverso nuevo' : 'la evolución no niega eventos adversos', null, null)
  if (!Object.prototype.hasOwnProperty.call(entrada, 'eventos') || !Array.isArray(entrada.eventos)) return base('eventos_adversos', 'sin_datos', 'no hay listado de eventos para el período', 'eventos', null)
  const eventos = entrada.eventos.filter(item => item.tipo === 'evento' && item.enPeriodo)
  if (eventos.length) return base('eventos_adversos', 'posible_contradiccion', 'la evolución niega eventos y el formulario registra uno en el período', 'eventos', eventos[0].campo)
  return base('eventos_adversos', 'coincidente', 'la negación coincide con la ausencia de eventos en el período', 'eventos', null)
}

function niegaEventos(oracion) {
  return /no (presenta|present[oó]|refiere|refiri[oó]|refieren|se observaron|se observ[oó]|se registra\w*|hay)( nuevos)? eventos adversos|niega( nuevos)? eventos adversos|sin eventos adversos|no present[oó] nuevos eventos adversos/i.test(oracion)
}

function laboratorio(entrada) {
  const afirmaciones = []
  const negaciones = []
  let tema = false
  for (const oracion of oraciones(entrada.evolucion || '')) {
    const menciona = /laboratorio|informe/i.test(oracion)
    if (menciona) tema = true
    else if (!(tema && /^(no |sin |el informe|la muestra)/i.test(oracion))) tema = false
    if (!tema || esHistorica(oracion) || esPregunta(oracion)) continue
    if (/pendiente de revisi[oó]n|sin decir si/i.test(oracion) && !/realizado|validado|disponible|recibido|solicitado/i.test(oracion)) continue
    for (const nivel of nivelesLaboratorio(oracion)) afirmaciones.push(nivel)
    for (const nivel of nivelesNegados(oracion)) negaciones.push(nivel)
  }
  const niveles = [...new Set(afirmaciones)]
  const negados = [...new Set(negaciones)].filter(nivel => !niveles.includes(nivel))
  if (!niveles.length && !negados.length) return base('laboratorio', 'no_evaluable', 'la evolución no afirma un estado de laboratorio', null, null)
  if (!entrada.laboratorio) return base('laboratorio', 'sin_datos', 'no hay estado estructurado de laboratorio', (niveles[0] || negados[0]), null)
  const mapa = {
    solicitado: entrada.laboratorio.solicitado,
    realizado: entrada.laboratorio.realizado,
    informe: entrada.laboratorio.informeDisponible,
    revisado: entrada.laboratorio.revisado,
    validado: entrada.laboratorio.validado,
  }
  for (const nivel of niveles) {
    if (mapa[nivel] === false) return base('laboratorio', 'posible_contradiccion', 'el estado afirmado no coincide con el estructurado', nivel, entrada.laboratorio.campo)
  }
  for (const nivel of negados) {
    if (mapa[nivel] === true) return base('laboratorio', 'posible_contradiccion', 'el texto niega un estado que el registro marca presente', nivel, entrada.laboratorio.campo)
  }
  for (const nivel of [...niveles, ...negados]) {
    if (typeof mapa[nivel] !== 'boolean') return base('laboratorio', 'sin_datos', 'el estado estructurado no informa ese nivel', nivel, entrada.laboratorio.campo)
  }
  return base('laboratorio', 'coincidente', 'el estado afirmado coincide, sin inferir un estado superior', niveles[0] || negados[0], entrada.laboratorio.campo)
}

function nivelesNegados(oracion) {
  const niveles = []
  if (/no se revis|no fue revis|sin constancia de revis|no consta revis/i.test(oracion)) niveles.push('revisado')
  if (/no se valid|no fue valid|sin constancia de valid/i.test(oracion)) niveles.push('validado')
  if (/no se recibi|no fue recibido|no est[aá] disponible|sin informe/i.test(oracion)) niveles.push('informe')
  if (/no se realiz|no fue realizado|no realizado|a[uú]n no realizado|todav[ií]a no realizado/i.test(oracion)) niveles.push('realizado')
  return niveles
}

function nivelesLaboratorio(oracion) {
  const niveles = []
  if (afirmado(oracion, 'validado|validada|validaci[oó]n')) niveles.push('validado')
  if (afirmado(oracion, 'revisado|revisada|revisi[oó]n')) niveles.push('revisado')
  if (afirmado(oracion, 'recibido|recibida|se recibi[oó]') || afirmadoDisponible(oracion)) niveles.push('informe')
  if (afirmado(oracion, 'realizado|realizada|realizaci[oó]n')) niveles.push('realizado')
  if (afirmado(oracion, 'solicitado|solicitada|solicitud|solicit[oó]')) niveles.push('solicitado')
  return niveles
}

function afirmadoDisponible(oracion) {
  return /informe/i.test(oracion) && afirmado(oracion, 'disponible|disponibles')
}

function afirmado(oracion, termino) {
  const expresion = new RegExp(termino, 'ig')
  let hallazgo = false
  let coincidencia
  while ((coincidencia = expresion.exec(oracion))) {
    const antes = oracion.slice(Math.max(0, coincidencia.index - 48), coincidencia.index)
    if (/\b(no|nunca|sin|pendiente(?:\s+de)?)\b[^.]{0,40}$/i.test(antes)) continue
    hallazgo = true
  }
  return hallazgo
}

function horasDe(oracion) {
  const ocupado = []
  const halladas = []
  const patrones = [/(\d{1,2}):(\d{2})/g, /(\d{1,2})\.(\d{2})\s*hs\b/gi, /(\d{1,2})\s*h\s*(\d{2})\b/gi]
  for (const patron of patrones) {
    patron.lastIndex = 0
    let coincidencia
    while ((coincidencia = patron.exec(oracion))) {
      const desde = coincidencia.index
      const hasta = desde + coincidencia[0].length
      if (ocupado.some(tramo => desde < tramo.hasta && hasta > tramo.desde)) continue
      ocupado.push({ desde, hasta })
      halladas.push({ valor: normalizarHora(`${coincidencia[1]}:${coincidencia[2]}`), indice: desde })
    }
  }
  return halladas
}

function fechaDe(oracion) {
  const barra = oracion.match(/(\d{1,2})\/(\d{1,2})\/(\d{4})/)
  if (barra) return `${barra[3]}-${barra[2].padStart(2, '0')}-${barra[1].padStart(2, '0')}`
  const iso = oracion.match(/(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`
  const escrita = oracion.match(/(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})/i)
  if (escrita && MESES[escrita[2].toLowerCase()]) return `${escrita[3]}-${MESES[escrita[2].toLowerCase()]}-${escrita[1].padStart(2, '0')}`
  return null
}

function procedimientoCercano(oracion, indice) {
  const previo = oracion.slice(Math.max(0, indice - 80), indice).toLowerCase()
  let elegido = null
  let posicion = -1
  for (const nombre of PROCEDIMIENTOS) {
    const donde = previo.lastIndexOf(nombre)
    if (donde > posicion) {
      posicion = donde
      elegido = nombre
    }
  }
  return elegido
}

function mismoProcedimiento(registrado, mencionado) {
  const nombre = (registrado || '').toLowerCase()
  if (mencionado === 'ecg' || mencionado === 'electrocardiograma') return nombre.includes('ecg') || nombre.includes('electro')
  return nombre.includes(mencionado.slice(0, 6))
}

function normalizarHora(hora) {
  const [h, m] = String(hora).split(':')
  return `${h.padStart(2, '0')}:${m}`
}

function base(regla, clasificacion, motivo, formulario, campo) {
  return { regla, clasificacion, motivo, formulario, campo }
}

if (typeof module !== 'undefined') module.exports = { analizar, ver, resultadoMinimo }
