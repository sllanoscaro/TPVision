import { CheckCircle, Phone, XCircle } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/Dialog'
import { MapsLink } from '../../components/MapsLink'
import { Tag } from '../../components/StatusBadge'
import { formatPhone } from '../../lib/customers'
import { recordOutcome } from '../../lib/dispatch'
import type { RouteDetail, RouteStop } from '../../lib/dispatch'
import { formatCLP, formatInteger, formatKmPerLiter } from '../../lib/format'
import { locationUrl } from '../../lib/maps'
import type { Feedback } from './RouteDetailPage'
import styles from './Routes.module.css'
import { costText, differenceText, kmText, stopDetails, windowText } from './routeFormat'
import { RouteMapsLinks } from './routeText'

type Props = Feedback & {
  route: RouteDetail
  onChange: (route: RouteDetail) => void
  /** La ruta se acaba de iniciar en esta pantalla: el foco va a "Avance del reparto" al montarse. */
  focusProgress?: boolean
}

const isDone = (stop: RouteStop) => stop.state === 'DELIVERED' || stop.state === 'NOT_DELIVERED'

/**
 * Ruta En curso (marcar cada parada) o Terminada (resumen). La siguiente
 * parada pendiente va primero y destacada; las completadas se agrupan al final.
 */
export function ActiveRoute({ route, onChange, announce, fail, focusProgress = false }: Props) {
  const canRecord = route.allowed_actions.includes('record_outcome')
  const [working, setWorking] = useState<number | null>(null)
  const [missed, setMissed] = useState<RouteStop | null>(null)
  // El efecto de abajo también corre al montarse, cuando el título del avance ya existe.
  const focusTarget = useRef<string | null>(focusProgress ? 'route-progress-title' : null)

  useEffect(() => {
    if (!focusTarget.current) return
    document.getElementById(focusTarget.current)?.focus()
    focusTarget.current = null
  })

  const pending = route.stops.filter((stop) => stop.state === 'PENDING')
  const done = route.stops.filter(isDone)
  const delivered = done.filter((stop) => stop.state === 'DELIVERED').length
  const finished = route.status === 'FINISHED'

  const mark = async (stop: RouteStop, wasDelivered: boolean) => {
    setMissed(null)
    if (working !== null) return
    setWorking(stop.order_id)
    try {
      const next = await recordOutcome(route.date, stop.order_id, wasDelivered)
      const following = next.stops.find((item) => item.state === 'PENDING')
      focusTarget.current = following ? `stop-${following.order_id}-title` : 'route-progress-title'
      onChange(next)
      announce(
        (wasDelivered
          ? `${stop.customer_name}: entregado.`
          : `${stop.customer_name}: no se pudo entregar; el pedido quedó Reprogramado.`) +
          (next.status === 'FINISHED' ? ' Se completaron todas las paradas y la ruta terminó.' : ''),
      )
    } catch (failure) {
      fail(failure)
    } finally {
      setWorking(null)
    }
  }

  const points = route.origin ? [...pending, route.origin] : []
  const stopNumbers = [...pending.map((stop) => stop.position), null]

  return (
    <div className={styles.detail}>
      <section className={styles.block} aria-labelledby="route-progress-title">
        <h2 id="route-progress-title" className={styles.blockTitle} tabIndex={-1}>
          {finished ? 'Resumen del reparto' : 'Avance del reparto'}
        </h2>
        <div className={styles.load}>
          <div className={styles.loadRow}>
            <label htmlFor="route-progress">Paradas completadas</label>
            <span id="route-progress-text">
              {formatInteger(done.length)} de {formatInteger(route.stops.length)} · {formatInteger(delivered)}{' '}
              {delivered === 1 ? 'entregada' : 'entregadas'}
            </span>
          </div>
          <progress
            id="route-progress"
            className={styles.meter}
            max={Math.max(route.stops.length, 1)}
            value={done.length}
            aria-describedby="route-progress-text"
          />
        </div>
        {!finished && pending.length > 0 && points.length > 0 && (
          <RouteMapsLinks points={points} stopNumbers={stopNumbers} fromCurrentLocation />
        )}
        <dl className={styles.facts}>
          <div>
            <dt>Vehículo</dt>
            <dd>{route.vehicle?.name ?? 'Sin vehículo'}</dd>
          </div>
          <div>
            <dt>Kilómetros</dt>
            <dd>{kmText(route)}</dd>
          </div>
          {route.km_per_liter !== null && (
            <div>
              <dt>Rendimiento</dt>
              <dd>{formatKmPerLiter(route.km_per_liter)}</dd>
            </div>
          )}
          {route.diesel_price !== null && (
            <div>
              <dt>Diésel</dt>
              <dd>{formatCLP(route.diesel_price)} por litro</dd>
            </div>
          )}
          <div>
            <dt>{finished ? 'Costo' : 'Costo estimado'}</dt>
            <dd>{costText(route)}</dd>
          </div>
          <div>
            <dt>Cobrado en despacho</dt>
            <dd>{formatCLP(route.collected)}</dd>
          </div>
          <div>
            <dt>Diferencia</dt>
            <dd className={route.difference !== null && route.difference < 0 ? styles.danger : undefined}>
              {differenceText(route.difference)}
            </dd>
          </div>
        </dl>
      </section>

      {pending.length > 0 && (
        <section className={styles.block} aria-labelledby="route-pending-title">
          <h2 id="route-pending-title" className={styles.blockTitle}>
            Pendientes · {formatInteger(pending.length)}
          </h2>
          <ol className={styles.stops}>
            {pending.map((stop, index) => (
              <li
                key={stop.order_id}
                className={`${styles.stop} ${index === 0 ? styles.nextStop : ''}`}
                aria-labelledby={`stop-${stop.order_id}-title`}
              >
                <div className={styles.stopHeader}>
                  <span className={styles.position} aria-hidden="true">
                    {stop.position}
                  </span>
                  <h3 id={`stop-${stop.order_id}-title`} className={styles.stopTitle} tabIndex={-1}>
                    <span className="visually-hidden">Parada {stop.position}:</span>{' '}
                    {stop.customer_name}
                  </h3>
                  {index === 0 && <Tag tone="primary">Siguiente</Tag>}
                </div>
                <p>{windowText(stop)}</p>
                <p className={styles.muted}>{stopDetails(stop)}</p>
                <div className={styles.stopActions}>
                  <MapsLink href={locationUrl(stop.latitude, stop.longitude)} />
                  <a className={styles.phoneLink} href={`tel:${stop.customer_phone}`}>
                    <Phone aria-hidden="true" />
                    {formatPhone(stop.customer_phone)}
                  </a>
                </div>
                {canRecord && (
                  <div className={styles.outcome}>
                    <Button
                      busy={working === stop.order_id}
                      busyLabel="Guardando…"
                      disabled={working !== null}
                      onClick={() => void mark(stop, true)}
                    >
                      <CheckCircle aria-hidden="true" />
                      Entregado<span className="visually-hidden">: {stop.customer_name}</span>
                    </Button>
                    <Button variant="secondary" disabled={working !== null} onClick={() => setMissed(stop)}>
                      <XCircle aria-hidden="true" />
                      No se pudo entregar<span className="visually-hidden">: {stop.customer_name}</span>
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ol>
        </section>
      )}

      {done.length > 0 && (
        <section className={styles.block} aria-labelledby="route-done-title">
          <h2 id="route-done-title" className={styles.blockTitle}>
            Completadas · {formatInteger(done.length)}
          </h2>
          <ol className={styles.stops}>
            {done.map((stop) => (
              <li key={stop.order_id} className={`${styles.stop} ${styles.doneStop}`} aria-labelledby={`stop-${stop.order_id}-title`}>
                <div className={styles.stopHeader}>
                  <span className={styles.position} aria-hidden="true">
                    {stop.position}
                  </span>
                  <h3 id={`stop-${stop.order_id}-title`} className={styles.stopTitle} tabIndex={-1}>
                    <span className="visually-hidden">Parada {stop.position}:</span>{' '}
                    {stop.customer_name}
                  </h3>
                  {stop.state === 'DELIVERED' ? (
                    <Tag tone="success" icon={CheckCircle}>
                      Entregado
                    </Tag>
                  ) : (
                    <Tag tone="warning" icon={XCircle}>
                      No entregado
                    </Tag>
                  )}
                </div>
                <p className={styles.muted}>{stopDetails(stop)}</p>
              </li>
            ))}
          </ol>
        </section>
      )}

      <ConfirmDialog
        open={missed !== null}
        tone="danger"
        title={missed ? `¿No se pudo entregar a ${missed.customer_name}?` : ''}
        confirmLabel="No se pudo entregar"
        onConfirm={() => missed && void mark(missed, false)}
        onCancel={() => setMissed(null)}
      >
        <p>El pedido pasará a Reprogramado y no se sumará a lo cobrado en esta ruta. Podrás darle una nueva fecha desde el pedido.</p>
      </ConfirmDialog>
    </div>
  )
}
