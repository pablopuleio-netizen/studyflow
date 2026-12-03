const ADDRESS = /\b(?:calles?|avda|av\.?|avenidas?|pasajes?|pje\.?|barrios?|boulevard|bv\.?|pisos?|dptos?|deptos?|departamentos?|localidades|esquinas?|alturas?|nro|n[°º])\b(?:\s+[\wáéíóúñ.]+){0,6}(?:\s+\d{1,5})?/gi
const PHONE = /(?:\b(?:tel(?:efono|éfono)?|whatsapp|cel(?:ular)?)\b\s*[:.-]?\s*)?\+?\d[\d\s().-]{6,}\d/gi
const EMAIL = /\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b/g
const URL = /\b(?:https?:\/\/|www\.)\S+/gi
const TRANSFER = /\b(?:remis|traslado|taxi|uber|remiser[ií]a)\b[^.)|]*/gi
const EMPTY_PARENS = /\(\s*\)|\[\s*\]/g

export function sanitizeMedicalText(value) {
  if (!value) return ''
  let text = String(value)
  text = text.replace(/\([^)]*\)/g, ' ')
  text = text.replace(ADDRESS, ' ').replace(PHONE, ' ').replace(EMAIL, ' ').replace(URL, ' ').replace(TRANSFER, ' ')
  text = text.replace(EMPTY_PARENS, ' ')
  return text.replace(/\s+/g, ' ').replace(/\s+([,.;])/g, '$1').trim().replace(/^[,.;\-/\s]+|[,.;\-/\s]+$/g, '')
}

export function pendingLabels(visit) {
  const labels = []
  const alerts = (visit.alerts || []).map(item => item.message || '').join(' ')
  if (!visit.matrix_linked) labels.push('Matriz pendiente.')
  if (visit.identifier_status !== 'confirmado' || !visit.participant_id) labels.push('Participante pendiente de validar.')
  if (!visit.visit || /pendiente|no identificada|actividad operativa/i.test(visit.visit)) labels.push('Visita pendiente.')
  if (/reconsent/i.test(alerts)) labels.push('Reconsentimiento indicado.')
  if (/modalidad/i.test(alerts)) labels.push('Discrepancia de modalidad.')
  if ((visit.alerts || []).length && labels.length < 5) labels.push('Alerta operativa.')
  return labels
}

export function medicalListText(visit) {
  return [
    sanitizeMedicalText(visit.participant_name),
    visit.protocol,
    sanitizeMedicalText(visit.visit),
    sanitizeMedicalText(visit.physician),
    visit.operational_modality || visit.modality,
  ].join(' ')
}

export function medicalDetailText(visit) {
  return [
    medicalListText(visit),
    visit.protocol_modality || '',
    pendingLabels(visit).join(' '),
  ].join(' ')
}

export function containsLogistics(value) {
  return /\b(?:calle|avenida|av\.|barrio|piso|dpto|depto|domicilio|tel(?:efono)?|whatsapp)\b|\+?\d[\d\s.-]{6,}\d/i.test(value || '')
}
