import { ArrowSquareOut, CheckCircle, MapTrifold, NotePencil, Truck } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import buttonStyles from '../../components/Button.module.css'
import { Tag } from '../../components/StatusBadge'
import { ROUTE_STATUS_LABELS } from '../../lib/dispatch'
import type { RouteStatus } from '../../lib/dispatch'
import { routeLinks } from '../../lib/maps'
import type { LatLng } from '../../lib/maps'
import styles from './Routes.module.css'

const STATUS_STYLE: Record<RouteStatus, { icon: Icon; tone: 'neutral' | 'primary' | 'success' }> = {
  DRAFT: { icon: NotePencil, tone: 'neutral' },
  IN_PROGRESS: { icon: Truck, tone: 'primary' },
  FINISHED: { icon: CheckCircle, tone: 'success' },
}

/** Estado de la ruta con icono y texto (el color solo lo refuerza). */
export function RouteStatusBadge({ status }: { status: RouteStatus }) {
  const { icon, tone } = STATUS_STYLE[status]
  return (
    <Tag tone={tone} icon={icon}>
      {ROUTE_STATUS_LABELS[status]}
    </Tag>
  )
}

/**
 * Botones para abrir la ruta en Google Maps, uno por tramo si las paradas no
 * caben en un enlace. `stopNumbers[i]` es el número de parada de `points[i]`
 * (null para el origen).
 */
export function RouteMapsLinks({
  points,
  stopNumbers,
  fromCurrentLocation = false,
}: {
  points: LatLng[]
  stopNumbers: (number | null)[]
  fromCurrentLocation?: boolean
}) {
  const links = routeLinks(points, { fromCurrentLocation })
  if (links.length === 0) return null
  return (
    <div className={styles.mapsLinks}>
      {links.map((link, index) => {
        // El primer tramo en curso parte en la ubicación del teléfono: incluye points[start].
        const first = index === 0 && fromCurrentLocation ? link.start : link.start + 1
        const covered = stopNumbers.slice(first, link.end + 1).filter((value): value is number => value !== null)
        const range =
          covered.length === 0
            ? 'vuelta al origen'
            : covered.length === 1
              ? `parada ${covered[0]}`
              : `paradas ${covered[0]} a ${covered.at(-1)}`
        return (
          <a
            key={link.url}
            href={link.url}
            target="_blank"
            rel="noopener noreferrer"
            className={`${buttonStyles.button} ${index === 0 ? buttonStyles.primary : buttonStyles.secondary} ${buttonStyles.block}`}
          >
            <MapTrifold aria-hidden="true" />
            {links.length === 1 ? 'Abrir en Google Maps' : `Abrir tramo ${index + 1} en Google Maps, ${range}`}
            <ArrowSquareOut aria-hidden="true" /> <span className="visually-hidden">(abre Google Maps)</span>
          </a>
        )
      })}
      {links.length > 1 && (
        <p className={styles.muted}>Cada tramo empieza donde terminó el anterior; el último vuelve al origen.</p>
      )}
      <p className={styles.muted}>
        Ábrelo en la app de Google Maps: en el navegador del teléfono, sin la app, Google Maps muestra solo algunas
        paradas.
      </p>
    </div>
  )
}
