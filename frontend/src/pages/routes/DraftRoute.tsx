import { ArrowClockwise, ArrowDown, ArrowsClockwise, ArrowUp, GearSix, PencilSimple, Plus, Truck, Warning, X } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '../../components/Button'
import { ButtonLink } from '../../components/ButtonLink'
import { ConfirmDialog } from '../../components/Dialog'
import { Field } from '../../components/Field'
import formStyles from '../../components/Form.module.css'
import { MapsLink } from '../../components/MapsLink'
import {
  addStops,
  DispatchConflict,
  getRoute,
  regenerateRoute,
  removeStop,
  reorderStops,
  setRouteVehicle,
  startRoute,
} from '../../lib/dispatch'
import type { RouteAction, RouteDetail, RouteStop, Vehicle } from '../../lib/dispatch'
import { formatInteger, formatKm, formatWeight } from '../../lib/format'
import { locationUrl } from '../../lib/maps'
import type { Feedback } from './RouteDetailPage'
import styles from './Routes.module.css'
import { costText, stopDetails, stopsText, windowText } from './routeFormat'
import { RouteMapsLinks } from './routeText'

type Props = Feedback & {
  route: RouteDetail
  /** Vehículos activos. */
  vehicles: Vehicle[]
  onChange: (route: RouteDetail) => void
  onReload: () => void
}

/**
 * Paradas consecutivas con la misma franja. La clave ("10:00–13:00#0", la
 * primera vez que aparece esa franja) no depende de las posiciones, así que al
 * mover una parada React reubica los nodos existentes en vez de recrear el grupo.
 */
function groupByWindow(stops: RouteStop[]) {
  const groups: { key: string; label: string; stops: RouteStop[] }[] = []
  const seen = new Map<string, number>()
  for (const stop of stops) {
    const label = windowText(stop)
    const last = groups.at(-1)
    if (last && last.label === label) {
      last.stops.push(stop)
      continue
    }
    const occurrence = seen.get(label) ?? 0
    seen.set(label, occurrence + 1)
    groups.push({ key: `${label}#${occurrence}`, label, stops: [stop] })
  }
  return groups
}

const ordersText = (count: number, what: string) => (count === 1 ? `1 pedido ${what}` : `${count} pedidos ${what}`)

/** Ruta en Borrador: vehículo, carga, km y costo, paradas reordenables e inicio del reparto. */
export function DraftRoute({ route, vehicles, onChange, onReload, announce, fail }: Props) {
  const can = (action: RouteAction) => route.allowed_actions.includes(action)
  const [working, setWorking] = useState<string | null>(null)
  const [confirming, setConfirming] = useState<'regenerate' | 'start' | null>(null)
  // Id del control que recibe el foco cuando la ruta se actualiza (p. ej., la parada movida).
  const focusTarget = useRef<string | null>(null)

  useEffect(() => {
    if (!focusTarget.current) return
    document.getElementById(focusTarget.current)?.focus()
    focusTarget.current = null
  })

  /** Ejecuta una acción si no hay otra en curso; devuelve la ruta actualizada o null. */
  const run = async (name: string, action: () => Promise<RouteDetail>, success: (next: RouteDetail) => string) => {
    if (working) return null
    setWorking(name)
    try {
      const next = await action()
      const text = success(next)
      onChange(next)
      announce(text)
      return next
    } catch (failure) {
      fail(failure)
      // La ruta cambió en otra pestaña o ya no está en Borrador: se vuelve a leer.
      if (failure instanceof DispatchConflict && ['stale_stops', 'not_draft', 'stop_not_found'].includes(failure.code))
        onReload()
      return null
    } finally {
      setWorking(null)
    }
  }

  const move = (stop: RouteStop, direction: 'up' | 'down') => {
    const ids = route.stops.map((item) => item.order_id)
    const from = stop.position - 1
    const to = direction === 'up' ? from - 1 : from + 1
    ;[ids[from], ids[to]] = [ids[to], ids[from]]
    void run('reorder', () => reorderStops(route.date, ids), (next) => {
      const moved = next.stops.find((item) => item.order_id === stop.order_id)
      if (!moved) return 'Se guardó el orden de las paradas.'
      // El foco sigue a la parada; si llegó a un extremo, va al otro botón.
      const atEdge = direction === 'up' ? moved.position === 1 : moved.position === next.stops.length
      const button = atEdge ? (direction === 'up' ? 'down' : 'up') : direction
      focusTarget.current = `stop-${stop.order_id}-${button}`
      return `${stop.customer_name} ahora es la parada ${moved.position}.`
    })
  }

  const remove = (stop: RouteStop) =>
    void run('remove', () => removeStop(route.date, stop.order_id), (next) => {
      const neighbor = next.stops[Math.min(stop.position - 1, next.stops.length - 1)]
      focusTarget.current = neighbor ? `stop-${neighbor.order_id}-title` : 'route-stops-title'
      return `Se quitó a ${stop.customer_name} de la ruta: quedó entre los pedidos fuera de la ruta.`
    })

  const add = (orderIds: number[], names: string) =>
    void run('add', () => addStops(route.date, orderIds), (next) => {
      focusTarget.current = `stop-${orderIds[0]}-title`
      return `Se agregó ${names} al final de la ruta (${stopsText(next.stops.length)}).`
    })

  const retry = () =>
    void run('retry', () => getRoute(route.date), (next) =>
      next.distance_m === null
        ? 'Google sigue sin responder. Vuelve a intentarlo en un momento.'
        : `Se calcularon los kilómetros: ${formatKm(next.distance_m)}.`,
    )

  const regenerate = () => {
    setConfirming(null)
    void run('regenerate', () => regenerateRoute(route.date), (next) => {
      focusTarget.current = 'route-stops-title'
      return `Se regeneró la ruta con ${stopsText(next.stops.length)}.`
    })
  }

  const start = () => {
    setConfirming(null)
    void run('start', () => startRoute(route.date), () => {
      // La vista En curso reemplaza a esta: el foco va a su avance cuando aparece.
      requestAnimationFrame(() => document.getElementById('route-progress-title')?.focus())
      const moved = route.stops.length === 1 ? 'pasó a En reparto' : 'pasaron a En reparto'
      return `Comenzó el reparto: ${ordersText(route.stops.length, moved)}.`
    })
  }

  const chooseVehicle = (value: string) =>
    void run('vehicle', () => setRouteVehicle(route.date, Number(value)), (next) => `La ruta va en ${next.vehicle?.name}.`)

  const stopNumbers = [null, ...route.stops.map((stop) => stop.position), null]
  const points = route.origin ? [route.origin, ...route.stops, route.origin] : []

  return (
    <div className={styles.detail}>
      <section className={styles.block} aria-labelledby="route-summary-title">
        <h2 id="route-summary-title" className={styles.blockTitle}>
          Vehículo y carga
        </h2>
        <VehicleSelect route={route} vehicles={vehicles} disabled={!can('change_vehicle')} onChange={chooseVehicle} />
        <LoadMeter route={route} />
        {route.distance_m === null ? (
          <div className={styles.inline}>
            <p className={styles.warning}>
              <Warning weight="bold" aria-hidden="true" />
              Kilómetros y costo pendientes: Google no respondió.
            </p>
            {can('retry_distance') && (
              <Button variant="secondary" busy={working === 'retry'} busyLabel="Calculando…" onClick={retry}>
                <ArrowClockwise aria-hidden="true" />
                Reintentar
              </Button>
            )}
          </div>
        ) : (
          <p className={styles.figures}>
            {formatKm(route.distance_m)} · Costo estimado {costText(route)}
          </p>
        )}
      </section>

      {route.outside_orders.length > 0 && (
        <section className={styles.notice} aria-labelledby="outside-title">
          <h2 id="outside-title" className={styles.noticeTitle}>
            <Warning weight="bold" aria-hidden="true" />
            {ordersText(route.outside_orders.length, route.outside_orders.length === 1 ? 'confirmado fuera de la ruta' : 'confirmados fuera de la ruta')}
          </h2>
          <ul className={styles.noticeList}>
            {route.outside_orders.map((order) => (
              <li key={order.order_id} className={styles.noticeItem}>
                <span>
                  {order.customer_name} · {windowText(order)}
                </span>
                {can('add_stops') && (
                  <Button
                    variant="secondary"
                    aria-label={`Agregar al final: ${order.customer_name}`}
                    aria-disabled={working !== null || undefined}
                    onClick={() => add([order.order_id], order.customer_name)}
                  >
                    <Plus weight="bold" aria-hidden="true" />
                    Agregar al final
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {route.unlocated_orders.length > 0 && (
        <section className={styles.notice} aria-labelledby="unlocated-title">
          <h2 id="unlocated-title" className={styles.noticeTitle}>
            <Warning weight="bold" aria-hidden="true" />
            {ordersText(route.unlocated_orders.length, 'sin ubicación')}
          </h2>
          <p className={styles.muted}>No pueden entrar en la ruta hasta corregir su dirección.</p>
          <ul className={styles.noticeList}>
            {route.unlocated_orders.map((order) => (
              <li key={order.order_id} className={styles.noticeItem}>
                <span>
                  {order.customer_name} · {order.address}
                </span>
                <ButtonLink
                  to={`/pedidos/${order.order_id}/editar`}
                  state={{ focus: 'order-location' }}
                  variant="secondary"
                  aria-label={`Corregir la dirección de ${order.customer_name}`}
                >
                  <PencilSimple aria-hidden="true" />
                  Corregir la dirección
                </ButtonLink>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className={styles.block} aria-labelledby="route-stops-title">
        <h2 id="route-stops-title" className={styles.blockTitle} tabIndex={-1}>
          Paradas · {stopsText(route.stops.length)}
        </h2>
        {route.stops.length === 0 ? (
          <p className={styles.muted}>La ruta no tiene paradas. Agrega pedidos confirmados de la fecha o regenérala.</p>
        ) : (
          groupByWindow(route.stops).map((group) => (
            <div key={group.key} className={styles.group}>
              <h3 className={styles.groupTitle}>{group.label}</h3>
              <ol className={styles.stops}>
                {group.stops.map((stop) => (
                  <DraftStop
                    key={stop.order_id}
                    stop={stop}
                    last={stop.position === route.stops.length}
                    canReorder={can('reorder')}
                    canRemove={can('remove_stop')}
                    working={working !== null}
                    onMove={move}
                    onRemove={remove}
                  />
                ))}
              </ol>
            </div>
          ))
        )}
      </section>

      <section className={styles.block} aria-labelledby="route-actions-title">
        <h2 id="route-actions-title" className="visually-hidden">
          Acciones de la ruta
        </h2>
        {points.length > 0 && <RouteMapsLinks points={points} stopNumbers={stopNumbers} />}
        {can('regenerate') && (
          <Button variant="secondary" busy={working === 'regenerate'} busyLabel="Regenerando…" onClick={() => setConfirming('regenerate')}>
            <ArrowsClockwise aria-hidden="true" />
            Regenerar
          </Button>
        )}
        <div className={styles.startRow}>
          <Button
            block
            disabled={!can('start')}
            busy={working === 'start'}
            busyLabel="Iniciando…"
            aria-describedby={route.start_blocker ? 'route-start-blocker' : undefined}
            onClick={() => setConfirming('start')}
          >
            <Truck aria-hidden="true" />
            Iniciar reparto
          </Button>
          {route.start_blocker && (
            <p id="route-start-blocker" className={styles.warning}>
              <Warning weight="bold" aria-hidden="true" />
              {route.start_blocker.message}
            </p>
          )}
        </div>
      </section>

      <ConfirmDialog
        open={confirming === 'regenerate'}
        tone="danger"
        title="¿Regenerar la ruta?"
        confirmLabel="Regenerar ruta"
        cancelLabel="No regenerar"
        onConfirm={regenerate}
        onCancel={() => setConfirming(null)}
      >
        <p>
          Se vuelven a tomar los pedidos Confirmados de la fecha, se ordenan por franja y cercanía, y se sugiere el
          vehículo. <strong>Se perderán los ajustes manuales</strong>: el orden que cambiaste y las paradas que quitaste
          o agregaste.
        </p>
      </ConfirmDialog>
      <ConfirmDialog
        open={confirming === 'start'}
        title="¿Iniciar el reparto?"
        confirmLabel="Iniciar reparto"
        onConfirm={start}
        onCancel={() => setConfirming(null)}
      >
        <p>
          {route.stops.length === 1
            ? 'El pedido pasará a En reparto'
            : `Los ${formatInteger(route.stops.length)} pedidos pasarán a En reparto`}{' '}
          y el orden de las paradas quedará fijo.
        </p>
        {route.vehicle && <p>Vehículo: {route.vehicle.name}.</p>}
      </ConfirmDialog>
    </div>
  )
}

function VehicleSelect({
  route,
  vehicles,
  disabled,
  onChange,
}: {
  route: RouteDetail
  vehicles: Vehicle[]
  disabled: boolean
  onChange: (value: string) => void
}) {
  const current = route.vehicle
  const currentInactive = current && !vehicles.some((vehicle) => vehicle.id === current.id)
  if (vehicles.length === 0 && !current)
    return (
      <div className={styles.inline}>
        <p className={styles.warning}>
          <Warning weight="bold" aria-hidden="true" />
          No hay vehículos activos para la ruta.
        </p>
        <ButtonLink to="/rutas/configuracion" variant="secondary">
          <GearSix aria-hidden="true" />
          Agregar un vehículo
        </ButtonLink>
      </div>
    )
  const suggested = vehicles.find((vehicle) => vehicle.id === route.suggested_vehicle_id)
  return (
    <Field
      id="route-vehicle"
      label="Vehículo"
      hint={
        suggested
          ? `Sugerido: ${suggested.name}, el de menor capacidad que lleva la carga.`
          : 'Ningún vehículo activo lleva toda la carga.'
      }
    >
      {(control) => (
        <select
          {...control}
          className={`${control.className} ${formStyles.select}`}
          disabled={disabled}
          value={current ? String(current.id) : ''}
          onChange={(event) => onChange(event.target.value)}
        >
          {!current && <option value="">Elige un vehículo</option>}
          {currentInactive && <option value={String(current.id)}>{current.name} (desactivado)</option>}
          {vehicles.map((vehicle) => (
            <option key={vehicle.id} value={String(vehicle.id)}>
              {vehicle.name} · {formatWeight(vehicle.capacity_kg)}
              {vehicle.id === route.suggested_vehicle_id ? ' (sugerido)' : ''}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
}

/** `<meter>` de carga con el texto "222 / 450 kg"; al exceder, el aviso con los kg que sobran. */
function LoadMeter({ route }: { route: RouteDetail }) {
  const capacity = route.capacity_kg
  const load = route.load_kg
  return (
    <div className={styles.load}>
      {capacity ? (
        <>
          <div className={styles.loadRow}>
            <label htmlFor="route-load">Carga</label>
            <span id="route-load-text" className={route.over_capacity ? styles.danger : undefined}>
              {formatInteger(Math.round(load))} / {formatWeight(capacity)} · {Math.round((load / capacity) * 100)}%
            </span>
          </div>
          <meter
            id="route-load"
            className={styles.meter}
            min={0}
            max={capacity}
            high={capacity * 0.9}
            optimum={0}
            value={Math.min(load, capacity)}
            aria-describedby="route-load-text"
          >
            {formatInteger(Math.round(load))} de {formatWeight(capacity)}
          </meter>
        </>
      ) : (
        <p>Carga: {formatWeight(load)}</p>
      )}
      {route.over_capacity && route.excess_kg !== null && (
        <p className={styles.dangerNote}>
          <Warning weight="bold" aria-hidden="true" />
          Excede en {formatWeight(route.excess_kg)}
          {route.vehicle ? ` la capacidad de ${route.vehicle.name}` : ''}. Revisa las cantidades o quita pedidos.
        </p>
      )}
    </div>
  )
}

function DraftStop({
  stop,
  last,
  canReorder,
  canRemove,
  working,
  onMove,
  onRemove,
}: {
  stop: RouteStop
  last: boolean
  canReorder: boolean
  canRemove: boolean
  working: boolean
  onMove: (stop: RouteStop, direction: 'up' | 'down') => void
  onRemove: (stop: RouteStop) => void
}) {
  const name = `parada ${stop.position}, ${stop.customer_name}`
  // Mientras se guarda otro cambio, los botones siguen enfocables (aria-disabled) para no perder el foco.
  const guard = (action: () => void) => () => {
    if (!working) action()
  }
  return (
    <li className={styles.stop} aria-labelledby={`stop-${stop.order_id}-title`}>
      <div className={styles.stopHeader}>
        <span className={styles.position} aria-hidden="true">
          {stop.position}
        </span>
        <h4 id={`stop-${stop.order_id}-title`} className={styles.stopTitle} tabIndex={-1}>
          <span className="visually-hidden">Parada {stop.position}:</span>{' '}
          {stop.customer_name}
        </h4>
        {canReorder && (
          <span className={styles.reorder}>
            <Button
              id={`stop-${stop.order_id}-up`}
              variant="secondary"
              iconOnly
              aria-label={`Subir ${name}`}
              disabled={stop.position === 1}
              aria-disabled={working || undefined}
              onClick={guard(() => onMove(stop, 'up'))}
            >
              <ArrowUp weight="bold" aria-hidden="true" />
            </Button>
            <Button
              id={`stop-${stop.order_id}-down`}
              variant="secondary"
              iconOnly
              aria-label={`Bajar ${name}`}
              disabled={last}
              aria-disabled={working || undefined}
              onClick={guard(() => onMove(stop, 'down'))}
            >
              <ArrowDown weight="bold" aria-hidden="true" />
            </Button>
          </span>
        )}
      </div>
      {stop.window_warning && (
        <p className={styles.warning}>
          <Warning weight="bold" aria-hidden="true" />
          Fuera de franja: el orden no respeta las horas de entrega.
        </p>
      )}
      <p className={styles.muted}>{stopDetails(stop)}</p>
      <div className={styles.stopActions}>
        <MapsLink href={locationUrl(stop.latitude, stop.longitude)} />
        {canRemove && (
          <Button variant="ghost" aria-label={`Quitar ${name}`} aria-disabled={working || undefined} onClick={guard(() => onRemove(stop))}>
            <X aria-hidden="true" />
            Quitar
          </Button>
        )}
      </div>
    </li>
  )
}
