import { ArrowCounterClockwise, CalendarCheck, CheckCircle, Clock, HourglassMedium, Package, Truck, UserCheck, Warning, XCircle } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { STATUS_LABELS } from '../lib/orders'
import type { Acceptance, OrderStatus } from '../lib/orders'
import styles from './StatusBadge.module.css'

type Tone = 'neutral' | 'info' | 'primary' | 'warning' | 'success' | 'danger'

/** El icono y el texto dicen el estado; el color solo lo refuerza. */
const STATUS_STYLE: Record<OrderStatus, { icon: Icon; tone: Tone }> = {
  PENDING: { icon: Clock, tone: 'neutral' },
  CONFIRMED: { icon: CalendarCheck, tone: 'info' },
  OUT_FOR_DELIVERY: { icon: Truck, tone: 'primary' },
  RESCHEDULED: { icon: ArrowCounterClockwise, tone: 'warning' },
  DELIVERED: { icon: Package, tone: 'success' },
  FINALIZED: { icon: CheckCircle, tone: 'success' },
  CANCELLED: { icon: XCircle, tone: 'danger' },
}

export function StatusBadge({ status }: { status: OrderStatus }) {
  const { icon: StatusIcon, tone } = STATUS_STYLE[status]
  return (
    <span className={`${styles.badge} ${styles[tone]}`}>
      <StatusIcon weight="bold" aria-hidden="true" />
      {STATUS_LABELS[status]}
    </span>
  )
}

const ACCEPTANCE_STYLE: Record<Acceptance, { icon: Icon; tone: Tone; label: string }> = {
  CURRENT: { icon: UserCheck, tone: 'success', label: 'Cliente aceptó' },
  NONE: { icon: HourglassMedium, tone: 'neutral', label: 'Sin aceptar' },
  OUTDATED: { icon: Warning, tone: 'warning', label: 'Aceptó otra versión' },
}

/** Si el cliente aceptó el resumen de su pedido hecho por WhatsApp. */
export function AcceptanceBadge({ acceptance }: { acceptance: Acceptance }) {
  const { icon, tone, label } = ACCEPTANCE_STYLE[acceptance]
  return (
    <Tag tone={tone} icon={icon}>
      {label}
    </Tag>
  )
}

/** Insignia genérica (por ejemplo "Desactivado" o "Pagado"). */
export function Tag({ tone = 'neutral', icon: TagIcon, children }: { tone?: Tone; icon?: Icon; children: string }) {
  return (
    <span className={`${styles.badge} ${styles[tone]}`}>
      {TagIcon && <TagIcon weight="bold" aria-hidden="true" />}
      {children}
    </span>
  )
}
