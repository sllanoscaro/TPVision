import { communeLabel } from '../../lib/customers'
import type { RouteOrder, RouteStop, RouteSummary } from '../../lib/dispatch'
import { formatCLP, formatInteger, formatKm, formatWeight, formatWindow } from '../../lib/format'

export const stopsText = (count: number) => (count === 1 ? '1 parada' : `${formatInteger(count)} paradas`)

/** "38,4 km", o pendiente si Google aún no los calculó. */
export const kmText = (route: Pick<RouteSummary, 'distance_m'>) =>
  route.distance_m === null ? 'Km pendientes' : formatKm(route.distance_m)

/** Costo de combustible, o por qué todavía no se puede calcular. */
export function costText(route: Pick<RouteSummary, 'cost' | 'distance_m' | 'vehicle' | 'diesel_price'>): string {
  if (route.cost !== null) return formatCLP(route.cost)
  if (route.distance_m === null) return 'Pendiente'
  if (!route.vehicle) return 'Sin vehículo'
  return 'Sin precio del diésel'
}

/** Diferencia entre lo cobrado y el costo, con signo y texto (no solo color). */
export function differenceText(difference: number | null): string {
  if (difference === null) return 'Pendiente'
  if (difference > 0) return `+${formatCLP(difference)} a favor`
  if (difference < 0) return `${formatCLP(difference)} en contra`
  return `${formatCLP(0)}, sin diferencia`
}

/** "10:00–13:00", o "Sin franja". */
export const windowText = (stop: Pick<RouteOrder, 'window_from' | 'window_to'>) =>
  formatWindow(stop.window_from, stop.window_to) || 'Sin franja'

export const bagsText = (bags: number) => (bags === 1 ? '1 bolsa' : `${formatInteger(bags)} bolsas`)

/** Dirección, comuna, bolsas y peso de una parada. */
export const stopDetails = (stop: RouteStop) =>
  `${stop.address}, ${communeLabel(stop.commune)} · ${bagsText(stop.bags)} · ${formatWeight(stop.weight_kg)}`
