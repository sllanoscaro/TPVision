import { ApiError, apiRequest, query } from './api'
import type { Commune, Customer } from './customers'
import type { UsualSchedule } from './delivery'
import { bagsText, formatInteger } from './format'
import type { LocationInput, Located } from './geo'

export type OrderStatus =
  | 'PENDING'
  | 'CONFIRMED'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'FINALIZED'
  | 'CANCELLED'
  | 'RESCHEDULED'

/** En el orden del ciclo del pedido (chips de filtro). */
export const ORDER_STATUSES: OrderStatus[] = [
  'PENDING',
  'CONFIRMED',
  'OUT_FOR_DELIVERY',
  'RESCHEDULED',
  'DELIVERED',
  'FINALIZED',
  'CANCELLED',
]

export const STATUS_LABELS: Record<OrderStatus, string> = {
  PENDING: 'Pendiente',
  CONFIRMED: 'Confirmado',
  OUT_FOR_DELIVERY: 'En reparto',
  DELIVERED: 'Entregado',
  FINALIZED: 'Finalizado',
  CANCELLED: 'Cancelado',
  RESCHEDULED: 'Reprogramado',
}

/** Campos editables que informa el backend según el estado. */
export type EditableField =
  | 'lines'
  | 'add_bags'
  | 'address'
  | 'commune'
  | 'delivery_date'
  | 'window_from'
  | 'window_to'
  | 'delivery_fee'
  | 'adjustment'

export type OrderCustomer = UsualSchedule & { id: number; name: string; phone: string; is_active: boolean }

/** Datos del cliente que necesita un pedido (incluye su horario habitual). */
export function toOrderCustomer(customer: Customer): OrderCustomer {
  return {
    id: customer.id,
    name: customer.name,
    phone: customer.phone,
    is_active: customer.is_active,
    weekday_from: customer.weekday_from,
    weekday_to: customer.weekday_to,
    weekend_from: customer.weekend_from,
    weekend_to: customer.weekend_to,
  }
}

export type Order = Located & {
  id: number
  customer: OrderCustomer
  address: string
  commune: Commune
  delivery_date: string | null
  window_from: string | null
  window_to: string | null
  delivery_fee: number
  adjustment: number
  is_paid: boolean
  status: OrderStatus
  created_at: string
  delivered_at: string | null
  subtotal: number
  bags: number
  total: number
  allowed_transitions: OrderStatus[]
  editable_fields: EditableField[]
}

export type OrderLine = {
  id: number
  product: number
  product_label: string
  quantity: number
  unit_price: number
  line_total: number
}

/** Bolsas que faltan de un producto para una operación (409 `insufficient_stock`). */
export type Shortage = {
  product_id: number
  /** "Pellet Sur 15 kg" */
  product: string
  /** Bolsas que la operación reserva o saca de bodega. */
  requested: number
  /** Disponible antes de la operación (puede ser negativo). */
  available: number
  missing: number
}

export type OrderEvent = {
  id: number
  kind: 'STATUS_CHANGE' | 'BAGS_ADDED' | 'STOCK_SHORTAGE'
  from_status: OrderStatus | null
  to_status: OrderStatus | null
  detail: {
    bags?: number
    lines?: { product: string; added: number; quantity: number }[]
    /** STOCK_SHORTAGE: se confirmó o se guardó un cambio con stock insuficiente. */
    action?: 'confirm' | 'edit'
    shortages?: Shortage[]
  }
  created_at: string
}

export type OrderDetail = Order & { lines: OrderLine[]; events: OrderEvent[] }

export type LineInput = { product: number; quantity: number }

export type OrderInput = {
  customer: number
  lines: LineInput[]
  address: string
  commune: Commune
  delivery_date: string | null
  window_from: string | null
  window_to: string | null
  delivery_fee: number
  adjustment: number
} & LocationInput

/**
 * Al editar: la ubicación nueva pasa también a ser la dirección habitual del
 * cliente. `allow_shortage` guarda aunque falte stock (después de un 409
 * `insufficient_stock`).
 */
export type OrderChanges = Partial<Omit<OrderInput, 'customer'>> & { update_customer_address?: true; allow_shortage?: true }

export type OrderFilters = { status?: OrderStatus[]; from?: string; to?: string; customer?: number; product?: number }

const URL = '/api/orders/'

export function listOrders(filters: OrderFilters = {}) {
  return apiRequest<Order[]>(
    URL +
      query({
        status: filters.status?.join(','),
        from: filters.from,
        to: filters.to,
        customer: filters.customer,
        product: filters.product,
      }),
  )
}

export function getOrder(id: number | string) {
  return apiRequest<OrderDetail>(`${URL}${id}/`)
}

export function createOrder(input: OrderInput) {
  return apiRequest<OrderDetail>(URL, { method: 'POST', body: input })
}

export function updateOrder(id: number, changes: OrderChanges) {
  return apiRequest<OrderDetail>(`${URL}${id}/`, { method: 'PATCH', body: changes })
}

/** Con `allowShortage`, confirma aunque falte stock (después de un 409 `insufficient_stock`). */
export function transitionOrder(id: number, to: OrderStatus, { allowShortage = false }: { allowShortage?: boolean } = {}) {
  const body = allowShortage ? { to, allow_shortage: true } : { to }
  return apiRequest<OrderDetail>(`${URL}${id}/transition/`, { method: 'POST', body })
}

/** Los faltantes de un rechazo por stock insuficiente; `null` si el error es otro. */
export function readShortages(failure: unknown): Shortage[] | null {
  if (!(failure instanceof ApiError) || failure.status !== 409 || failure.code !== 'insufficient_stock') return null
  const shortages = (failure.body as { shortages?: unknown } | null)?.shortages
  return Array.isArray(shortages) ? (shortages as Shortage[]) : []
}

export function setOrderPaid(id: number, isPaid: boolean) {
  return apiRequest<OrderDetail>(`${URL}${id}/payment/`, { method: 'POST', body: { is_paid: isPaid } })
}

const FEE_URL = '/api/settings/delivery-fee/'

export function getDeliveryFee() {
  return apiRequest<{ delivery_fee: number }>(FEE_URL)
}

export function setDeliveryFee(deliveryFee: number) {
  return apiRequest<{ delivery_fee: number }>(FEE_URL, { method: 'PUT', body: { delivery_fee: deliveryFee } })
}

/** "Pellet Sur 15 kg: pides 20 y hay 12 disponibles. Faltan 8." */
export function shortageText(item: Shortage, action: 'confirm' | 'edit'): string {
  const asked = action === 'confirm' ? `pides ${formatInteger(item.requested)}` : `agregas ${bagsText(item.requested)}`
  const available =
    item.available <= 0
      ? 'no hay disponibles'
      : item.available === 1
        ? 'hay 1 disponible'
        : `hay ${formatInteger(item.available)} disponibles`
  const missing = item.missing === 1 ? 'Falta 1' : `Faltan ${formatInteger(item.missing)}`
  return `${item.product}: ${asked} y ${available}. ${missing}.`
}
