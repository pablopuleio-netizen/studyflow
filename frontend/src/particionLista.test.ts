import { describe, expect, it } from 'vitest'
import { partirMedido, type VisitaDia } from './Caratulas'

function visita(parcial: Partial<VisitaDia> & Pick<VisitaDia, 'medico' | 'protocolo' | 'visita' | 'participante'>): VisitaDia {
  return {
    indicaciones: [],
    alertas: [],
    horarioCalendario: '',
    modalidad: parcial.modalidad || 'Presencial',
    ...parcial,
  }
}

describe('partirMedido', () => {
  const medicos = { 'Dra. A': 20, 'Dr. B': 20, Telefónicas: 24 }
  const protocolos = { ZENITH: 16, AMBITION: 16, GZBO: 16 }

  it('continúa el siguiente protocolo en la misma hoja si entra encabezado + primera visita', () => {
    const filas = [
      visita({ medico: 'Dra. A', protocolo: 'ZENITH', visita: 'V1', participante: 'Z1' }),
      visita({ medico: 'Dra. A', protocolo: 'ZENITH', visita: 'V2', participante: 'Z2' }),
      visita({ medico: 'Dra. A', protocolo: 'AMBITION', visita: 'V3', participante: 'A1' }),
    ]
    // util: cabe ZENITH completo y todavía AMBITION encabezado+visita
    const altos = [80, 80, 80]
    const paginas = partirMedido(filas, medicos, protocolos, altos, 20 + 16 + 80 + 80 + 16 + 80)
    expect(paginas).toHaveLength(1)
    expect(paginas[0].map(v => v.participante)).toEqual(['Z1', 'Z2', 'A1'])
  })

  it('no fuerza salto al cambiar de médico si aún hay espacio', () => {
    const filas = [
      visita({ medico: 'Dra. A', protocolo: 'ZENITH', visita: 'V1', participante: 'Z1' }),
      visita({ medico: 'Dr. B', protocolo: 'GZBO', visita: 'V2', participante: 'G1' }),
    ]
    const altos = [70, 70]
    const paginas = partirMedido(filas, medicos, protocolos, altos, 20 + 16 + 70 + 20 + 16 + 70)
    expect(paginas).toHaveLength(1)
    expect(paginas[0].map(v => `${v.medico}|${v.protocolo}`)).toEqual(['Dra. A|ZENITH', 'Dr. B|GZBO'])
  })

  it('pasa encabezado + primera visita juntos si el bloque no entra al pie', () => {
    const filas = [
      visita({ medico: 'Dra. A', protocolo: 'ZENITH', visita: 'V1', participante: 'Z1' }),
      visita({ medico: 'Dra. A', protocolo: 'ZENITH', visita: 'V2', participante: 'Z2' }),
      visita({ medico: 'Dra. A', protocolo: 'AMBITION', visita: 'V3', participante: 'A1' }),
    ]
    const altos = [100, 100, 100]
    // Tras dos ZENITH (20+16+100+100=236) queda poco para AMBITION (16+100=116)
    const util = 236 + 50
    const paginas = partirMedido(filas, medicos, protocolos, altos, util)
    expect(paginas).toHaveLength(2)
    expect(paginas[0].map(v => v.participante)).toEqual(['Z1', 'Z2'])
    expect(paginas[1].map(v => v.participante)).toEqual(['A1'])
  })

  it('refleja el nuevo total de páginas', () => {
    const filas = [
      visita({ medico: 'Dra. A', protocolo: 'ZENITH', visita: 'V1', participante: 'Z1' }),
      visita({ medico: 'Dr. B', protocolo: 'GZBO', visita: 'V1', participante: 'G1' }),
      visita({ medico: 'Dr. B', protocolo: 'AMBITION', visita: 'V1', participante: 'A1', modalidad: 'Telefónica' }),
    ]
    const altos = [60, 60, 60]
    // Antes: 2 páginas forzadas por médico + telefónica posible en 3ª.
    // Ahora: empaca si cabe.
    const util = 20 + 16 + 60 + 20 + 16 + 60 + 24 + 20 + 16 + 60
    const paginas = partirMedido(filas, medicos, protocolos, altos, util)
    expect(paginas.length).toBe(1)
  })
})
