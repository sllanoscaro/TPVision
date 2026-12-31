import { CheckCircle, Checks, Check, Clock, WarningCircle } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { apiRequest } from './api'
import type { OrderStatus } from './orders'

/** Estado de entrega de un aviso. "Enviando" llega como PENDING desde la API. */
export type DeliveryStatus = 'PENDING' | 'SENT' | 'DELIVERED' | 'READ' | 'FAILED'

export type OrderNotification = {
  id: number
  kind: 'ORDER_STATUS' | 'ORDER_SUMMARY'
  /** Estado del pedido que originó el aviso; vacío en un resumen. */
  to_status: OrderStatus | ''
  /** Solo en un resumen: la versión del pedido que recibió el cliente. */
  version: number | null
  template: string
  status: DeliveryStatus
  /** Motivo legible si falló; vacío en otro caso. */
  error_reason: string
  /** Enviado por el emisor simulado (entorno local), sin salir hacia Meta. */
  simulated: boolean
  created_at: string
  sent_at: string | null
}

export type WhatsAppContact = { admin_phone: string; updated_at: string }

export const DELIVERY_LABELS: Record<DeliveryStatus, string> = {
  PENDING: 'Pendiente',
  SENT: 'Enviado',
  DELIVERED: 'Entregado',
  READ: 'Leído',
  FAILED: 'Fallido',
}

type Tone = 'neutral' | 'info' | 'success' | 'danger'

/** El icono y el texto dicen el estado; el color solo lo refuerza. */
export const DELIVERY_STYLE: Record<DeliveryStatus, { icon: Icon; tone: Tone }> = {
  PENDING: { icon: Clock, tone: 'neutral' },
  SENT: { icon: Check, tone: 'info' },
  DELIVERED: { icon: Checks, tone: 'info' },
  READ: { icon: CheckCircle, tone: 'success' },
  FAILED: { icon: WarningCircle, tone: 'danger' },
}

/** Título de cada aviso según el estado del pedido que lo originó. */
export const NOTICE_TITLES: Partial<Record<OrderStatus, string>> = {
  CONFIRMED: 'Aviso de confirmación',
  OUT_FOR_DELIVERY: 'Aviso de reparto',
  DELIVERED: 'Aviso de entrega',
  RESCHEDULED: 'Aviso de reprogramación',
  CANCELLED: 'Aviso de cancelación',
}

export function noticeTitle(notification: OrderNotification): string {
  if (notification.kind === 'ORDER_SUMMARY') return `Resumen del pedido, versión ${notification.version ?? 1}`
  return (notification.to_status && NOTICE_TITLES[notification.to_status]) || 'Aviso'
}

export function listOrderNotifications(orderId: number) {
  return apiRequest<OrderNotification[]>(`/api/orders/${orderId}/notifications/`)
}

const CONTACT_URL = '/api/settings/whatsapp-contact/'

export function getWhatsAppContact() {
  return apiRequest<WhatsAppContact>(CONTACT_URL)
}

export function setWhatsAppContact(adminPhone: string) {
  return apiRequest<WhatsAppContact>(CONTACT_URL, { method: 'PUT', body: { admin_phone: adminPhone } })
}
