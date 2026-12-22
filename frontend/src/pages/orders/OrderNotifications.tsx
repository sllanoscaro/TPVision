import { ArrowClockwise, ChatText } from '@phosphor-icons/react'
import { Button } from '../../components/Button'
import { Tag } from '../../components/StatusBadge'
import { formatDateTime } from '../../lib/format'
import type { OrderDetail } from '../../lib/orders'
import { useResource } from '../../lib/useResource'
import { DELIVERY_LABELS, DELIVERY_STYLE, listOrderNotifications, noticeTitle } from '../../lib/whatsapp'
import type { OrderNotification } from '../../lib/whatsapp'
import styles from './OrderDetailPage.module.css'

/**
 * Avisos de WhatsApp del pedido, del más reciente al más antiguo. Se cargan
 * aparte del detalle: si fallan, el resto del pedido sigue disponible. Se
 * recargan cuando el pedido cambia de estado (un cambio puede crear un aviso).
 */
export function OrderNotifications({ order }: { order: OrderDetail }) {
  const notices = useResource(() => listOrderNotifications(order.id), `${order.id}:${order.status}:${order.events.length}`)
  const list = notices.data ?? []
  const simulated = list.some((notice) => notice.simulated)

  return (
    <section className={styles.card} aria-labelledby="order-notices">
      <div className={styles.cardHeader}>
        <h2 id="order-notices" className={styles.cardTitle}>
          Avisos de WhatsApp
        </h2>
        {notices.data !== undefined && (
          <Button variant="ghost" onClick={notices.reload} busy={notices.refreshing} busyLabel="Actualizando…">
            <ArrowClockwise aria-hidden="true" />
            Actualizar
          </Button>
        )}
      </div>
      {notices.status === 'error' ? (
        <div className={styles.noticeProblem} role="alert">
          <p>No se pudieron cargar los avisos.</p>
          <Button variant="secondary" onClick={notices.reload}>
            <ArrowClockwise aria-hidden="true" />
            Reintentar
          </Button>
        </div>
      ) : notices.data === undefined ? (
        <p className={styles.muted} role="status">
          Cargando avisos…
        </p>
      ) : list.length === 0 ? (
        <p className={styles.muted}>Este pedido aún no tiene avisos.</p>
      ) : (
        <>
          {simulated && <p className={styles.muted}>Envío simulado: no salió de este equipo.</p>}
          <ol className={styles.timeline} aria-labelledby="order-notices">
            {list.map((notice) => (
              <NoticeItem key={notice.id} notice={notice} />
            ))}
          </ol>
        </>
      )}
    </section>
  )
}

function NoticeItem({ notice }: { notice: OrderNotification }) {
  const { icon, tone } = DELIVERY_STYLE[notice.status]
  return (
    <li className={styles.event}>
      <span className={styles.eventIcon}>
        <ChatText weight="bold" aria-hidden="true" />
      </span>
      <div className={styles.eventBody}>
        <span className={styles.noticeHead}>
          <span className={styles.eventTitle}>{noticeTitle(notice)}</span>
          <Tag tone={tone} icon={icon}>
            {DELIVERY_LABELS[notice.status]}
          </Tag>
        </span>
        {notice.status === 'FAILED' && notice.error_reason && (
          <span className={styles.noticeReason}>{notice.error_reason}</span>
        )}
        <time className={styles.eventTime} dateTime={notice.created_at}>
          {formatDateTime(notice.created_at)}
        </time>
      </div>
    </li>
  )
}
