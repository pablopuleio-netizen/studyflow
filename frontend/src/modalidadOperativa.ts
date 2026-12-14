/** Una sola resolución de modalidad para etiqueta, lista e impresión. */

export type ModalidadLista = 'Telefónica' | 'Presencial' | 'Sin definir'

function plegado(texto: string) {
  return (texto || '')
    .toLocaleUpperCase('es')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

function escapeRegExp(texto: string) {
  return texto.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** TELEFONICA / TELEFÓNICA pegada (o con espacios) al protocolo al inicio del título. */
export function tituloEmpiezaConTelefonicaProtocolo(titulo: string, protocolo: string) {
  const nombre = (titulo || '').trim()
  const proto = (protocolo || '').trim()
  if (!nombre || !proto) return false
  const nombreFold = plegado(nombre)
  const protoFold = plegado(proto)
  const protoCompacto = protoFold.replace(/[^A-Z0-9]+/g, '')
  if (!protoCompacto) return false
  const protoTokens = escapeRegExp(protoFold).replace(/\s+/g, '\\s*')
  if (new RegExp(`^TELEFONICA\\s*${protoTokens}\\b`, 'i').test(nombreFold)) return true
  return new RegExp(`^TELEFONICA${escapeRegExp(protoCompacto)}`, 'i').test(nombreFold.replace(/[^A-Z0-9]+/g, ''))
}

export function resolverModalidadLista(input: {
  modality?: string
  operational_modality?: string
  protocol_modality?: string
  protocol?: string
  participant_name?: string
  seccionGuia?: string
}): ModalidadLista {
  const declarado = [
    input.operational_modality,
    input.modality,
    input.protocol_modality,
    input.seccionGuia,
  ].map(valor => (valor || '').trim()).filter(Boolean).join(' ')
  if (/telef/i.test(declarado)) return 'Telefónica'
  if (/presencial/i.test(declarado)) return 'Presencial'
  if (tituloEmpiezaConTelefonicaProtocolo(input.participant_name || '', input.protocol || '')) {
    return 'Telefónica'
  }
  return 'Sin definir'
}

export function esModalidadTelefonica(modalidad?: string) {
  return /telef/i.test(modalidad || '')
}
