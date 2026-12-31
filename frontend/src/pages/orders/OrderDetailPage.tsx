import {
  ArrowCounterClockwise,
  CalendarCheck,
  CheckCircle,
  Clock,
  Package,
  PencilSimple,
  Plus,
  Truck,
  UserCheck,
  Warning,
  WarningCircle,
  WhatsappLogo,
  XCircle,
} from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { useCallback, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Button } from '../../components/Button'
import { ButtonLink } from '../../components/ButtonLink'
import { ConfirmDialog } from '../../components/Dialog'
import { Flash } from '../../components/Flash'
import formStyles from '../../components/Form.module.css'
import { LoadState } from '../../components/LoadState'
import { MapsLink } from '../../components/MapsLink'
import { PageHeader } from '../../components/PageHeader'
import { ShortageDialog } from '../../components/ShortageDialog'
import { StatusBadge } from '../../components/StatusBadge'
import { ApiError } from '../../lib/api'
import { communeLabel, formatPhone } from '../../lib/customers'
import { flash } from '../../lib/flash'
import { formatCLP, formatDateTime, formatInteger, formatLongDate, formatWindow } from '../../lib/format'
import { locationUrl } from '../../lib/maps'
import {
  correctionText,
  getOrder,
  readShortages,
  setOrderPaid,
  STATUS_LABELS,
  transitionOrder,
  visibleAcceptance,
} from '../../lib/orders'
import type { OrderDetail, OrderEvent, OrderStatus, Shortage } from '../../lib/orders'
import { ordersListPath } from '../../lib/ordersList'
import { ordersChanged } from '../../lib/pendingOrders'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import styles from './OrderDetailPage.module.css'
import { OrderNotifications } from './OrderNotifications'

const STATUS_ICONS: Record<OrderStatus, Icon> = {
  PENDING: Clock,
  CONFIRMED: CalendarCheck,
  OUT_FOR_DELIVERY: Truck,
  RESCHEDULED: ArrowCounterClockwise,
  DELIVERED: Package,
  FINALIZED: CheckCircle,
  CANCELLED: XCircle,
}

/** Texto del botón para pasar al estado `to` desde `from`. */
function actionLabel(from: OrderStatus, to: OrderStatus): string {
  switch (to) {
    case 'CONFIRMED':
      return from === 'RESCHEDULED' ? 'Confirmar nueva entrega' : 'Confirmar pedido'
    case 'OUT_FOR_DELIVERY':
      return 'Salir a reparto'
    case 'DELIVERED':
      return 'Marcar entregado'
    case 'RESCHEDULED':
      return 'No se pudo entregar'
    case 'CANCELLED':
      return 'Cancelar pedido'
    default:
      return STATUS_LABELS[to]
  }
}

/** Al confirmar sin entrega acordada se abre el formulario con el foco en la fecha. */
const NEEDS_DELIVERY = 'Para confirmar el pedido, ingresa la fecha y la franja de entrega.'

const bagsText = (bags: number) => (bags === 1 ? '1 bolsa' : `${formatInteger(bags)} bolsas`)

function deliveryText(order: OrderDetail): string {
  if (!order.delivery_date) return 'Sin fecha de entrega'
  const window = formatWindow(order.window_from, order.window_to)
  return window ? `${formatLongDate(order.delivery_date)}, ${window}` : formatLongDate(order.delivery_date)
}

export function OrderDetailPage() {
  const { id = '' } = useParams()
  const load = useCallback(() => getOrder(id), [id])
  const order = useResource(load, id)
  return (
    <div className={listStyles.page}>
      <PageHeader
        title={
          <span className={styles.titleRow}>
            Pedido #{id}
            {order.data && <StatusBadge status={order.data.status} />}
          </span>
        }
        back={{ to: ordersListPath(), label: 'Pedidos' }}
        actions={
          order.data && order.data.editable_fields.includes('lines') ? (
            <ButtonLink to={`/pedidos/${id}/editar`} variant="secondary">
              <PencilSimple aria-hidden="true" />
              Editar pedido
            </ButtonLink>
          ) : undefined
        }
      />
      <Flash resetKey={order.data} />
      <LoadState resource={order}>{(data) => <Detail order={data} onChange={order.setData} />}</LoadState>
    </div>
  )
}

type Pending = OrderStatus | null

function Detail({ order, onChange }: { order: OrderDetail; onChange: (order: OrderDetail) => void }) {
  const navigate = useNavigate()
  const [pending, setPending] = useState<Pending>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [problem, setProblem] = useState('')
  /** Faltantes de un intento de confirmar sin stock suficiente. */
  const [shortages, setShortages] = useState<Shortage[] | null>(null)
  const actionsHeading = useRef<HTMLHeadingElement>(null)

  const transitions = order.allowed_transitions
  const forward = transitions.filter((status) => status !== 'CANCELLED')
  const [primary, ...secondary] = forward
  const canCancel = transitions.includes('CANCELLED')
  const hasDelivery = Boolean(order.delivery_date && order.window_from && order.window_to)
  const acceptance = visibleAcceptance(order)
  const paymentLocked = order.status === 'CANCELLED' || order.status === 'FINALIZED'
  const editPath = `/pedidos/${order.id}/editar`

  const afterAction = (updated: OrderDetail, text: string) => {
    onChange(updated)
    ordersChanged()
    setMessage(text)
    // El botón usado puede desaparecer: el foco vuelve al bloque de acciones.
    requestAnimationFrame(() => actionsHeading.current?.focus())
  }

  const fail = (failure: unknown) => {
    const missing = readShortages(failure)
    if (missing) {
      setShortages(missing)
      return
    }
    if (failure instanceof ApiError && failure.code === 'delivery_required') {
      navigate(editPath, flash(NEEDS_DELIVERY, { focus: 'order-delivery_date' }))
      return
    }
    setProblem(failure instanceof ApiError ? failure.message : 'No se pudo conectar con el servidor. Inténtalo de nuevo.')
  }

  const move = async (to: OrderStatus, allowShortage = false) => {
    setPending(null)
    setShortages(null)
    setBusy(true)
    setMessage('')
    setProblem('')
    try {
      const updated = await transitionOrder(order.id, to, { allowShortage })
      const finalized = to === 'DELIVERED' && updated.status === 'FINALIZED'
      const short = allowShortage && updated.events.at(-1)?.kind === 'STOCK_SHORTAGE'
      afterAction(
        updated,
        finalized
          ? 'El pedido quedó Entregado y, como ya estaba pagado, pasó a Finalizado.'
          : short
            ? `El pedido quedó ${STATUS_LABELS[updated.status]} con stock insuficiente: el historial registra el faltante.`
            : `El pedido quedó ${STATUS_LABELS[updated.status]}.`,
      )
    } catch (failure) {
      fail(failure)
    } finally {
      setBusy(false)
    }
  }

  /** Las transiciones que no se deshacen, o que requieren revisar algo, piden confirmación. */
  const start = (to: OrderStatus) => {
    if (to === 'CONFIRMED' && !hasDelivery) {
      navigate(editPath, flash(NEEDS_DELIVERY, { focus: 'order-delivery_date' }))
      return
    }
    if (to === 'CONFIRMED' || to === 'DELIVERED' || to === 'CANCELLED') setPending(to)
    else void move(to)
  }

  const togglePaid = async (isPaid: boolean) => {
    setBusy(true)
    setMessage('')
    setProblem('')
    try {
      const updated = await setOrderPaid(order.id, isPaid)
      afterAction(
        updated,
        updated.status === 'FINALIZED' && order.status !== 'FINALIZED'
          ? 'El pedido quedó pagado y, como ya estaba entregado, pasó a Finalizado.'
          : isPaid
            ? 'El pedido quedó marcado como pagado.'
            : 'El pedido quedó sin pagar.',
      )
    } catch (failure) {
      fail(failure)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={styles.layout}>
      <div className={styles.main}>
        <section className={styles.card} aria-labelledby="order-actions">
          <h2 id="order-actions" ref={actionsHeading} tabIndex={-1} className={styles.cardTitle}>
            Estado y pago
          </h2>
          {order.source === 'WHATSAPP' && <WhatsAppOrigin order={order} />}
          <p role="status" className={styles.muted}>
            {message}
          </p>
          <p role="alert" className={styles.alert}>
            {problem}
          </p>

          <label className={formStyles.checkbox}>
            <input
              type="checkbox"
              checked={order.is_paid}
              disabled={paymentLocked || busy}
              aria-describedby={paymentLocked ? 'order-paid-hint' : undefined}
              onChange={(event) => void togglePaid(event.target.checked)}
            />
            Pagado
          </label>
          {paymentLocked && (
            <p id="order-paid-hint" className={formStyles.hint}>
              El pedido está {STATUS_LABELS[order.status].toLowerCase()}: su pago ya no se puede cambiar.
            </p>
          )}

          {forward.length === 0 && !canCancel ? (
            <p className={styles.muted}>
              {order.status === 'DELIVERED'
                ? 'Entregado. Cuando quede pagado pasará solo a Finalizado.'
                : `El pedido está ${STATUS_LABELS[order.status].toLowerCase()} y ya no cambia de estado.`}
            </p>
          ) : (
            <div className={styles.actions}>
              {primary && (
                <Button busy={busy} onClick={() => start(primary)}>
                  {actionLabel(order.status, primary)}
                </Button>
              )}
              {secondary.map((status) => (
                <Button key={status} variant="secondary" busy={busy} onClick={() => start(status)}>
                  {actionLabel(order.status, status)}
                </Button>
              ))}
              {order.editable_fields.includes('add_bags') && (
                <ButtonLink to={editPath} variant="secondary">
                  <Plus weight="bold" aria-hidden="true" />
                  Agregar bolsas
                </ButtonLink>
              )}
              {order.status === 'RESCHEDULED' && (
                <ButtonLink to={editPath} variant="secondary">
                  <PencilSimple aria-hidden="true" />
                  Cambiar fecha y franja
                </ButtonLink>
              )}
            </div>
          )}

          {canCancel && (
            <div className={styles.danger}>
              <Button
                variant="danger"
                busy={busy}
                disabled={order.is_paid}
                aria-describedby={order.is_paid ? 'order-cancel-hint' : undefined}
                onClick={() => start('CANCELLED')}
              >
                <XCircle aria-hidden="true" />
                Cancelar pedido
              </Button>
              {order.is_paid && (
                <p id="order-cancel-hint" className={formStyles.hint}>
                  El pedido está pagado: para cancelarlo, primero desmarca el pago.
                </p>
              )}
            </div>
          )}
        </section>

        <section className={styles.card} aria-labelledby="order-lines">
          <h2 id="order-lines" className={styles.cardTitle}>
            Productos · {bagsText(order.bags)}
          </h2>
          <ul className={styles.lines}>
            {order.lines.map((line) => (
              <li key={line.id} className={styles.lineRow}>
                <span>
                  {formatInteger(line.quantity)} × {line.product_label}{' '}
                  <span className={styles.muted}>({formatCLP(line.unit_price)} c/u)</span>
                </span>
                <span>{formatCLP(line.line_total)}</span>
              </li>
            ))}
          </ul>
          <dl className={styles.amounts}>
            <Amount label="Subtotal">{formatCLP(order.subtotal)}</Amount>
            <Amount label="Despacho">{formatCLP(order.delivery_fee)}</Amount>
            {order.adjustment !== 0 && <Amount label="Ajuste">{formatCLP(order.adjustment)}</Amount>}
            <Amount label="Total" total>
              {formatCLP(order.total)}
            </Amount>
          </dl>
        </section>
      </div>

      <div className={styles.side}>
        <section className={styles.card} aria-labelledby="order-delivery">
          <h2 id="order-delivery" className={styles.cardTitle}>
            Cliente y entrega
          </h2>
          <dl className={styles.facts}>
            <div>
              <dt>Cliente</dt>
              <dd>
                <Link to={`/clientes/${order.customer.id}`}>{order.customer.name}</Link>
              </dd>
            </div>
            <div>
              <dt>Celular</dt>
              <dd>
                <a href={`tel:${order.customer.phone}`}>{formatPhone(order.customer.phone)}</a>
              </dd>
            </div>
            <div>
              <dt>Dirección</dt>
              <dd className={styles.address}>
                <span>
                  {order.address}, {communeLabel(order.commune)}
                </span>
                <OrderLocation order={order} editPath={editPath} />
              </dd>
            </div>
            <div>
              <dt>Entrega</dt>
              <dd>{deliveryText(order)}</dd>
            </div>
            {order.delivered_at && (
              <div>
                <dt>Entregado</dt>
                <dd>
                  <time dateTime={order.delivered_at}>{formatDateTime(order.delivered_at)}</time>
                </dd>
              </div>
            )}
          </dl>
        </section>

        <section className={styles.card} aria-labelledby="order-history">
          <h2 id="order-history" className={styles.cardTitle}>
            Historial
          </h2>
          <ol className={styles.timeline} aria-labelledby="order-history">
            {order.events.map((event) => (
              <HistoryItem key={event.id} event={event} />
            ))}
          </ol>
        </section>

        <OrderNotifications order={order} />
      </div>

      <ConfirmDialog
        open={pending === 'CONFIRMED'}
        title={`¿Confirmar el pedido #${order.id}?`}
        confirmLabel={actionLabel(order.status, 'CONFIRMED')}
        onConfirm={() => void move('CONFIRMED')}
        onCancel={() => setPending(null)}
      >
        <p>
          {order.status === 'RESCHEDULED'
            ? `Sus ${bagsText(order.bags)} siguen reservadas del stock.`
            : `Se reservarán ${bagsText(order.bags)} del stock.`}
        </p>
        <p>Entrega acordada: {deliveryText(order)}.</p>
        {order.status === 'PENDING' && acceptance && acceptance !== 'CURRENT' && (
          <p className={styles.warning}>
            <WarningCircle weight="bold" aria-hidden="true" />
            {acceptance === 'OUTDATED' ? OUTDATED_BEFORE_CONFIRMING : 'El cliente aún no acepta el resumen de este pedido.'}
          </p>
        )}
      </ConfirmDialog>
      <ShortageDialog
        shortages={shortages}
        action="confirm"
        onProceed={() => void move('CONFIRMED', true)}
        onCancel={() => setShortages(null)}
      />
      <ConfirmDialog
        open={pending === 'DELIVERED'}
        title={`¿Marcar el pedido #${order.id} como entregado?`}
        confirmLabel="Marcar entregado"
        onConfirm={() => void move('DELIVERED')}
        onCancel={() => setPending(null)}
      >
        <p>Se guarda la fecha y hora de entrega, y el pedido ya no se puede editar ni volver atrás.</p>
        {order.is_paid && <p>Como ya está pagado, quedará Finalizado.</p>}
      </ConfirmDialog>
      <ConfirmDialog
        open={pending === 'CANCELLED'}
        tone="danger"
        title={`¿Cancelar el pedido #${order.id}?`}
        confirmLabel="Cancelar pedido"
        cancelLabel="No cancelar"
        onConfirm={() => void move('CANCELLED')}
        onCancel={() => setPending(null)}
      >
        <p>Cancelado es un estado final: el pedido se conserva en el historial, pero ya no se puede retomar.</p>
      </ConfirmDialog>
    </div>
  )
}

const OUTDATED = 'El pedido cambió después de que el cliente lo aceptó.'
const OUTDATED_BEFORE_CONFIRMING = `${OUTDATED} Avísale del cambio antes de confirmar.`

/** Origen del pedido y si el cliente aceptó el resumen, mientras importa saberlo. */
function WhatsAppOrigin({ order }: { order: OrderDetail }) {
  const acceptance = visibleAcceptance(order)
  return (
    <>
      <p className={styles.origin}>
        <WhatsappLogo aria-hidden="true" />
        <span>
          Hecho por el cliente en WhatsApp.
          {acceptance === 'CURRENT' && order.accepted_at && ` Aceptó el resumen el ${formatDateTime(order.accepted_at)}.`}
          {acceptance === 'NONE' && ' Aún no acepta el resumen.'}
        </span>
      </p>
      {acceptance === 'OUTDATED' && (
        <p className={styles.warning}>
          <WarningCircle weight="bold" aria-hidden="true" />
          {order.status === 'PENDING' ? OUTDATED_BEFORE_CONFIRMING : `${OUTDATED} Avísale del cambio.`}
        </p>
      )}
    </>
  )
}

/** Enlace a Google Maps del pedido ubicado, o el aviso de ubicación pendiente con el acceso para corregirla. */
function OrderLocation({ order, editPath }: { order: OrderDetail; editPath: string }) {
  if (order.location_status === 'LOCATED' && order.latitude && order.longitude)
    return <MapsLink href={locationUrl(order.latitude, order.longitude)} />
  const canFix = order.editable_fields.includes('address')
  return (
    <span className={styles.pendingLocation}>
      <span className={styles.warning}>
        <WarningCircle weight="bold" aria-hidden="true" />
        Ubicación pendiente: el pedido no entrará en una ruta hasta corregir la dirección.
      </span>
      {canFix && (
        <ButtonLink to={editPath} state={{ focus: 'order-location' }} variant="secondary">
          <PencilSimple aria-hidden="true" />
          Corregir la dirección
        </ButtonLink>
      )}
    </span>
  )
}

function Amount({ label, total = false, children }: { label: string; total?: boolean; children: ReactNode }) {
  return (
    <div className={`${styles.amountRow} ${total ? styles.totalRow : ''}`}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/** "8 bolsas de Pellet Sur 15 kg y 1 bolsa de Pellet Andes 18 kg" */
function shortageList(shortages: Shortage[]): string {
  const items = shortages.map((item) => `${bagsText(item.missing)} de ${item.product}`)
  return items.length > 1 ? `${items.slice(0, -1).join(', ')} y ${items.at(-1)}` : (items[0] ?? '')
}

function eventText(event: OrderEvent): { title: string; detail?: string; icon: Icon } {
  if (event.kind === 'STOCK_SHORTAGE') {
    const shortages = event.detail.shortages ?? []
    const one = shortages.length === 1 && shortages[0].missing === 1
    const verb = event.detail.action === 'edit' ? 'Guardado' : 'Confirmado'
    return {
      title: `${verb} con stock insuficiente: ${one ? 'falta' : 'faltan'} ${shortageList(shortages)}`,
      icon: Warning,
    }
  }
  if (event.kind === 'BAGS_ADDED') {
    const bags = event.detail.bags ?? 0
    const lines = (event.detail.lines ?? [])
      .map((line) =>
        line.added === line.quantity
          ? `${formatInteger(line.added)} × ${line.product} (nuevo)`
          : `+${formatInteger(line.added)} ${line.product} (ahora ${formatInteger(line.quantity)})`,
      )
      .join('; ')
    return { title: `${bags === 1 ? 'Se agregó' : 'Se agregaron'} ${bagsText(bags)} en reparto`, detail: lines || undefined, icon: Plus }
  }
  if (event.kind === 'CUSTOMER_ACCEPTED') return { title: 'El cliente aceptó el pedido', icon: UserCheck }
  if (event.kind === 'CUSTOMER_CORRECTED') {
    const { before, after } = event.detail
    return {
      title: 'El cliente corrigió el pedido',
      detail: before && after ? correctionText(before, after) : undefined,
      icon: PencilSimple,
    }
  }
  const to = event.to_status
  if (!to) return { title: 'Cambio de estado', icon: Clock }
  if (!event.from_status) return { title: `Pedido registrado como ${STATUS_LABELS[to]}`, icon: STATUS_ICONS[to] }
  return { title: `De ${STATUS_LABELS[event.from_status]} a ${STATUS_LABELS[to]}`, icon: STATUS_ICONS[to] }
}

function HistoryItem({ event }: { event: OrderEvent }) {
  const { title, detail, icon: EventIcon } = eventText(event)
  return (
    <li className={styles.event}>
      <span className={styles.eventIcon}>
        <EventIcon weight="bold" aria-hidden="true" />
      </span>
      <div className={styles.eventBody}>
        <span className={styles.eventTitle}>{title}</span>
        {detail && <span className={styles.muted}>{detail}</span>}
        <time className={styles.eventTime} dateTime={event.created_at}>
          {formatDateTime(event.created_at)}
        </time>
      </div>
    </li>
  )
}
