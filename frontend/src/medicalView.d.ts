export function sanitizeMedicalText(value: string | undefined): string
export function pendingLabels(visit: {
  alerts?: { message: string }[]
  matrix_linked?: boolean
  identifier_status?: string
  participant_id?: string
  visit?: string
}): string[]
export function medicalListText(visit: Record<string, unknown> & { participant_name?: string; protocol?: string; visit?: string; physician?: string; operational_modality?: string; modality?: string }): string
export function medicalDetailText(visit: Record<string, unknown>): string
export function containsLogistics(value: string): boolean
