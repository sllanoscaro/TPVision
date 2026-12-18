import { apiRequest, query } from './api'
import type { UsualSchedule } from './delivery'
import type { LocationInput, Located } from './geo'

export type Commune = 'TEMUCO' | 'PLC'

export const COMMUNES: { value: Commune; label: string }[] = [
  { value: 'TEMUCO', label: 'Temuco' },
  { value: 'PLC', label: 'Padre Las Casas' },
]

export function communeLabel(value: Commune): string {
  return COMMUNES.find((commune) => commune.value === value)?.label ?? value
}

export type Customer = UsualSchedule & Located & {
  id: number
  name: string
  /** Siempre +569XXXXXXXX. */
  phone: string
  address: string
  commune: Commune
  is_active: boolean
  created_at: string
  updated_at: string
}

export type CustomerInput = Pick<Customer, 'name' | 'phone' | 'address' | 'commune' | keyof UsualSchedule> & {
  is_active?: boolean
} & Partial<LocationInput>

/** Cliente dueño de un celular repetido (respuesta 400 de alta o edición). */
export type DuplicateOf = { id: number; name: string; is_active: boolean }

const URL = '/api/customers/'

export function listCustomers(params: { q?: string; includeInactive?: boolean; locationPending?: boolean } = {}) {
  return apiRequest<Customer[]>(
    URL +
      query({
        q: params.q?.trim(),
        include_inactive: params.includeInactive,
        location: params.locationPending ? 'pending' : undefined,
      }),
  )
}

export function getCustomer(id: number | string) {
  return apiRequest<Customer>(`${URL}${id}/`)
}

export function createCustomer(input: CustomerInput) {
  return apiRequest<Customer>(URL, { method: 'POST', body: input })
}

export function updateCustomer(id: number, changes: Partial<CustomerInput>) {
  return apiRequest<Customer>(`${URL}${id}/`, { method: 'PATCH', body: changes })
}

export function deleteCustomer(id: number) {
  return apiRequest<void>(`${URL}${id}/`, { method: 'DELETE' })
}

/** "+56912345678" → "+56 9 1234 5678" */
export function formatPhone(phone: string): string {
  const match = phone.match(/^\+56(9)(\d{4})(\d{4})$/)
  return match ? `+56 ${match[1]} ${match[2]} ${match[3]}` : phone
}

/**
 * Misma regla que el backend (que es quien decide): 9 dígitos que empiezan con
 * 9, con o sin +56, espacios, guiones o paréntesis.
 */
export function isChileanMobile(text: string): boolean {
  let digits = text.replace(/\D/g, '')
  if (digits.length === 11 && digits.startsWith('56')) digits = digits.slice(2)
  return digits.length === 9 && digits.startsWith('9')
}
