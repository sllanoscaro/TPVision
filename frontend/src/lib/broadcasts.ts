import { apiRequest, query } from './api'
import type { Commune } from './customers'
import type { ShipmentMovement } from './inventory'

/** Aviso de un cargamento, o invitación a recibir esos avisos. */
export type BroadcastTarget = { kind: 'SHIPMENT'; shipment: number } | { kind: 'INVITATION' }

/** Vacío si no se filtra. Las fechas son las del último pedido, "AAAA-MM-DD". */
export type BroadcastFilters = { commune: string; product: string; last_order_from: string; last_order_to: string }

/** Por qué un cliente que cumple los filtros queda fuera. */
export type ExclusionReason = 'UNSET' | 'GRANTED' | 'WITHDRAWN' | 'ALREADY_SENT' | 'LIMITED'

export type BroadcastPreview = {
  /** Mensaje con los datos del primer destinatario (o un nombre de ejemplo). */
  text: string
  button: string
  recipients: { id: number; name: string; commune: Commune }[]
  excluded: Partial<Record<ExclusionReason, number>>
}

export type BroadcastResult = {
  id: number
  created_at: string
  total: number
  reached: number
  on_the_way: number
  failed: number
  /** Enviado por el emisor simulado (entorno local), sin salir hacia Meta. */
  simulated: boolean
  failures: { id: number; customer: number | null; name: string; reason: string }[]
}

export type BroadcastHistory = { shipment: ShipmentMovement | null; results: BroadcastResult[] }

const URL = '/api/whatsapp/broadcasts/'

/** Envíos anteriores del cargamento o de la invitación, del más reciente al más antiguo. */
export function listBroadcasts(target: BroadcastTarget) {
  return apiRequest<BroadcastHistory>(URL + query(target))
}

export function previewBroadcast(target: BroadcastTarget, filters: BroadcastFilters) {
  return apiRequest<BroadcastPreview>(`${URL}preview/${query({ ...target, ...filters })}`)
}

/** Envía a los clientes que mostró la vista previa. `skipped`: los que ya no podían recibirlo. */
export function sendBroadcast(target: BroadcastTarget, filters: BroadcastFilters, customers: number[]) {
  const used = Object.fromEntries(Object.entries(filters).filter(([, value]) => value))
  return apiRequest<{ id: number; created: number; skipped: number }>(URL, {
    method: 'POST',
    body: { ...target, ...used, customers },
  })
}

/** "1 cliente" · "12 clientes" */
export const customersText = (n: number) => (n === 1 ? '1 cliente' : `${n} clientes`)
