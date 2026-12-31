import { flattenErrors, FORM_ERRORS, request, ServerUnavailableError } from './api'
import type { FieldErrors } from './api'
import type { Commune } from './customers'

/**
 * API pública del formulario de pedido. No usa la sesión ni cookies: solo el
 * token del enlace que el cliente recibió por WhatsApp.
 */

export type PublicProduct = {
  id: number
  label: string
  unit_price: number
  /** Bolsas que ya tiene el pedido que se corrige. */
  quantity: number | null
}

export type PublicForm = {
  /** Pedido que se corrige, o null si es uno nuevo. */
  order_id: number | null
  /** El número no está registrado: se piden nombre, dirección y comuna. */
  new_customer: boolean
  products: PublicProduct[]
  delivery_fee: number
  adjustment: number
  first_date: string
  last_date: string
  windows: { id: string; title: string }[]
  date: string
  window: string
}

type Common = { contact_url: string; correction: boolean }

/** Situación del enlace. */
export type LinkState =
  | (Common & { status: 'open'; form: PublicForm })
  | (Common & { status: 'used'; order: { id: number; total: number } | null; can_order_again: boolean })
  | (Common & { status: 'expired' | 'unavailable' | 'changed' | 'closed' })
  | { status: 'unknown'; contact_url: string }

export type PublicOrderInput = {
  quantities: Record<string, string>
  date: string
  window: string
  name?: string
  address?: string
  commune?: Commune | ''
  notices?: boolean
}

export type SubmitResult = { state: LinkState } | { errors: FieldErrors }

export const PUBLIC_ORDER_PATH = '/pedir'

const URL = '/api/order-form/'
const REJECTED = 'No se pudo enviar. Revisa los datos e inténtalo de nuevo.'

async function call(token: string, url: string, method = 'GET', body?: unknown): Promise<{ status: number; data: unknown }> {
  const response = await request(url, {
    method,
    credentials: 'omit',
    cache: 'no-store',
    headers: { 'X-Order-Token': token, ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  return { status: response.status, data: await response.json().catch(() => null) }
}

function asState(data: unknown): LinkState {
  if (data && typeof data === 'object' && 'status' in data) return data as LinkState
  // No es una respuesta de TPVision (por ejemplo, la de un proxy).
  throw new ServerUnavailableError(data)
}

export async function getLinkState(token: string): Promise<LinkState> {
  return asState((await call(token, URL)).data)
}

export async function submitOrder(token: string, input: PublicOrderInput): Promise<SubmitResult> {
  const { status, data } = await call(token, URL, 'POST', input)
  const limit = status === 409 && data !== null && typeof data === 'object' && 'detail' in data
  if (status === 400 || limit) {
    const errors = limit ? { [FORM_ERRORS]: [String(data.detail)] } : flattenErrors(data)
    return { errors: Object.keys(errors).length > 0 ? errors : { [FORM_ERRORS]: [REJECTED] } }
  }
  return { state: asState(data) }
}

/** Otro enlace, después de un pedido enviado. Devuelve el token, o la situación si ya no se puede. */
export async function anotherOrder(token: string): Promise<{ token: string } | { state: LinkState }> {
  const { status, data } = await call(token, `${URL}another/`, 'POST')
  if (status === 201) return { token: (data as { token: string }).token }
  return { state: asState(data) }
}
