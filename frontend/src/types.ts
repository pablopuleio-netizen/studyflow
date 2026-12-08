export type Procedure = {
  id: string
  name: string
  result_hint: string
  conditional: boolean
}

export type Alert = {
  level: 'info' | 'warning' | 'critical'
  message: string
}

export type Visit = {
  id: string
  date: string
  protocol: string
  participant_id: string
  participant_name: string
  visit: string
  physician: string
  modality: 'Presencial' | 'Telefónica' | 'No definida'
  status: 'Pendiente' | 'Revisada' | 'Lista para imprimir' | 'No lista para imprimir'
  window_status: string
  calendar_source: string
  procedures: Procedure[]
  alerts: Alert[]
  identifier_status?: string
  operational_modality?: string
  protocol_modality?: string
  matrix_linked?: boolean
  printable?: boolean
  operational_type?: string
  calendar_indications?: string[]
  visit_motivo?: string
  calendar_reference?: string
  jornada_id?: string
  jornada_orden?: number
  screening_estado?: string
  screening_detalle?: string
  screening_nacimiento?: string
  screening_telefono?: string
}

export type DayAgenda = {
  date: string
  visits: Visit[]
  coordination?: CoordinationItem[]
  last_sync?: string | null
  sync_status?: string
  errors?: string[]
  sync_interval_minutes?: number
}

export type CoordinationItem = {
  participant_id: string
  participant_name: string
  protocol: string
  visit: string
  phone: string
  address: string
  remis: 'si' | 'no' | 'no_informado'
  operational_modality: string
  physician: string
  logistics_notes: string
  contact_status: string
  screening?: string
}

