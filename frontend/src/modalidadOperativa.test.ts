import { describe, expect, it } from 'vitest'
import { esModalidadTelefonica, resolverModalidadLista, tituloEmpiezaConTelefonicaProtocolo } from './modalidadOperativa'

describe('modalidadOperativa', () => {
  it('reconoce TELEFONICA pegada al protocolo al inicio del título', () => {
    expect(tituloEmpiezaConTelefonicaProtocolo('TELEFONICAAMBITION BUCCERI JORGE', 'AMBITION')).toBe(true)
    expect(tituloEmpiezaConTelefonicaProtocolo('TELEFÓNICA AMBITION BUCCERI', 'AMBITION')).toBe(true)
    expect(tituloEmpiezaConTelefonicaProtocolo('AMBITION TELEFONICA BUCCERI', 'AMBITION')).toBe(false)
    expect(tituloEmpiezaConTelefonicaProtocolo('TELEFONICAAMBITION BUCCERI', 'GZBO')).toBe(false)
  })

  it('resuelve etiqueta, modalidad y orden con la misma regla', () => {
    const ambition = resolverModalidadLista({
      modality: 'No definida',
      protocol: 'AMBITION',
      participant_name: 'TELEFONICAAMBITION BUCCERI JORGE',
    })
    expect(ambition).toBe('Telefónica')
    expect(esModalidadTelefonica(ambition)).toBe(true)

    expect(resolverModalidadLista({
      modality: 'Sin definir',
      protocol: 'AMBITION',
      participant_name: 'BUCCERI JORGE AMBITION V7',
    })).toBe('Sin definir')

    expect(resolverModalidadLista({
      operational_modality: 'Presencial',
      protocol: 'AMBITION',
      participant_name: 'TELEFONICAAMBITION BUCCERI',
    })).toBe('Presencial')

    expect(resolverModalidadLista({
      modality: 'Sin definir',
      seccionGuia: 'TELEFONICAS / seguimiento',
      protocol: 'AMBITION',
      participant_name: 'BUCCERI JORGE',
    })).toBe('Telefónica')
  })

  it('manda telefónicas al final respecto de la misma resolución', () => {
    const filas = [
      { id: 'p1', modalidad: resolverModalidadLista({ modality: 'Presencial', participant_name: 'A', protocol: 'X' }) },
      { id: 't1', modalidad: resolverModalidadLista({ modality: 'No definida', participant_name: 'TELEFONICAAMBITION B', protocol: 'AMBITION' }) },
      { id: 'p2', modalidad: resolverModalidadLista({ modality: 'Presencial', participant_name: 'C', protocol: 'Y' }) },
    ]
    const orden = [
      ...filas.filter(f => !esModalidadTelefonica(f.modalidad)),
      ...filas.filter(f => esModalidadTelefonica(f.modalidad)),
    ].map(f => f.id)
    expect(orden).toEqual(['p1', 'p2', 't1'])
  })
})
