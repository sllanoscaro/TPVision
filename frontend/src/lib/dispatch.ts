import { ApiError, apiRequest, query } from './api'
import type { Commune } from './customers'
import type { OrderStatus } from './orders'

// --- Vehículos ----------------------------------------------------------------

export type Vehicle = {
  id: number
  name: string
  capacity_kg: number
  /** Decimal como texto, por ejemplo "10.00". */
  km_per_liter: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export type VehicleInput = Pick<Vehicle, 'name' | 'capacity_kg' | 'km_per_liter'> & { is_active?: boolean }

const VEHICLES_URL = '/api/vehicles/'

export function listVehicles(params: { active?: boolean } = {}) {
  return dispatchRequest<Vehicle[]>(VEHICLES_URL + query({ active: params.active }))
}

export function createVehicle(input: VehicleInput) {
  return dispatchRequest<Vehicle>(VEHICLES_URL, { method: 'POST', body: input })
}

export function updateVehicle(id: number, changes: Partial<VehicleInput>) {
  return dispatchRequest<Vehicle>(`${VEHICLES_URL}${id}/`, { method: 'PATCH', body: changes })
}

/** Rechaza con `DispatchConflict` (`vehicle_used`) si el vehículo ya se usó en rutas. */
export function deleteVehicle(id: number) {
  return dispatchRequest<void>(`${VEHICLES_URL}${id}/`, { method: 'DELETE' })
}

// --- Configuración --------------------------------------------------------------

export type DispatchSettings = {
  origin_address: string
  origin_commune: Commune | ''
  origin_formatted: string
  origin_latitude: string | null
  origin_longitude: string | null
  origin_located: boolean
  diesel_price: number | null
  updated_at: string
}

/** Los campos que no se envían no cambian. Un origen nuevo exige `location_token`. */
export type DispatchSettingsInput = {
  origin_address?: string
  origin_commune?: Commune
  location_token?: string
  diesel_price?: number
}

const SETTINGS_URL = '/api/settings/dispatch/'

export function getDispatchSettings() {
  return dispatchRequest<DispatchSettings>(SETTINGS_URL)
}

export function saveDispatchSettings(input: DispatchSettingsInput) {
  return dispatchRequest<DispatchSettings>(SETTINGS_URL, { method: 'PUT', body: input })
}

/** Falta algo para poder generar rutas y calcular su costo. */
export function missingSetup(settings: DispatchSettings): ('origin' | 'diesel_price')[] {
  const missing: ('origin' | 'diesel_price')[] = []
  if (!settings.origin_located) missing.push('origin')
  if (settings.diesel_price === null) missing.push('diesel_price')
  return missing
}

// --- Rutas ------------------------------------------------------------------------

export type RouteStatus = 'DRAFT' | 'IN_PROGRESS' | 'FINISHED'

export const ROUTE_STATUS_LABELS: Record<RouteStatus, string> = {
  DRAFT: 'Borrador',
  IN_PROGRESS: 'En curso',
  FINISHED: 'Terminada',
}

export type RouteVehicle = Pick<Vehicle, 'id' | 'name' | 'capacity_kg' | 'is_active'> & { km_per_liter: number }

export type RouteSummary = {
  /** AAAA-MM-DD: identifica la ruta (una por día). */
  date: string
  status: RouteStatus
  vehicle: RouteVehicle | null
  stop_count: number
  pending_count: number
  delivered_count: number
  /** null mientras los km están pendientes (Google no respondió). */
  distance_m: number | null
  km_per_liter: number | null
  diesel_price: number | null
  cost: number | null
  collected: number
  difference: number | null
}

/** PLANNED en Borrador; en reparto PENDING, y al cerrar DELIVERED o NOT_DELIVERED. */
export type StopState = 'PLANNED' | 'PENDING' | 'DELIVERED' | 'NOT_DELIVERED'

export type RouteOrder = {
  order_id: number
  customer_name: string
  address: string
  commune: Commune
  /** "HH:MM" */
  window_from: string | null
  window_to: string | null
}

export type RouteStop = RouteOrder & {
  position: number
  customer_phone: string
  latitude: string
  longitude: string
  bags: number
  weight_kg: number
  delivery_fee: number
  order_status: OrderStatus
  state: StopState
  /** Su franja se solapa con la de otra parada que va antes o después. */
  window_warning: boolean
}

export type RouteAction =
  | 'change_vehicle'
  | 'reorder'
  | 'add_stops'
  | 'remove_stop'
  | 'regenerate'
  | 'retry_distance'
  | 'start'
  | 'record_outcome'

export type RouteDetail = RouteSummary & {
  origin: { latitude: string; longitude: string; address: string } | null
  load_kg: number
  capacity_kg: number | null
  over_capacity: boolean
  excess_kg: number | null
  suggested_vehicle_id: number | null
  stops: RouteStop[]
  /** Confirmados de la fecha, ubicados, que no están en la ruta. */
  outside_orders: RouteOrder[]
  /** Confirmados de la fecha con ubicación pendiente: no pueden entrar. */
  unlocated_orders: RouteOrder[]
  start_blocker: { code: RouteConflictCode; message: string } | null
  allowed_actions: RouteAction[]
  started_at: string | null
  finished_at: string | null
}

const ROUTES_URL = '/api/routes/'
const routeUrl = (date: string) => `${ROUTES_URL}${date}/`

export function listRoutes() {
  return dispatchRequest<RouteSummary[]>(ROUTES_URL)
}

/** Lee la ruta; si sus km están pendientes, el backend vuelve a intentar calcularlos. */
export function getRoute(date: string) {
  return dispatchRequest<RouteDetail>(routeUrl(date))
}

/** Rechaza con `route_exists` (con `date`), `no_orders` u `origin_required`. */
export function generateRoute(date: string) {
  return dispatchRequest<RouteDetail>(ROUTES_URL, { method: 'POST', body: { date } })
}

export function setRouteVehicle(date: string, vehicle: number) {
  return dispatchRequest<RouteDetail>(routeUrl(date), { method: 'PATCH', body: { vehicle } })
}

export function reorderStops(date: string, orderIds: number[]) {
  return dispatchRequest<RouteDetail>(routeUrl(date), { method: 'PATCH', body: { stop_order: orderIds } })
}

export function addStops(date: string, orderIds: number[]) {
  return dispatchRequest<RouteDetail>(`${routeUrl(date)}stops/`, { method: 'POST', body: { order_ids: orderIds } })
}

export function removeStop(date: string, orderId: number) {
  return dispatchRequest<RouteDetail>(`${routeUrl(date)}stops/${orderId}/`, { method: 'DELETE' })
}

export function regenerateRoute(date: string) {
  return dispatchRequest<RouteDetail>(`${routeUrl(date)}regenerate/`, { method: 'POST' })
}

export function startRoute(date: string) {
  return dispatchRequest<RouteDetail>(`${routeUrl(date)}start/`, { method: 'POST' })
}

export function recordOutcome(date: string, orderId: number, delivered: boolean) {
  return dispatchRequest<RouteDetail>(`${routeUrl(date)}stops/${orderId}/outcome/`, {
    method: 'POST',
    body: { delivered },
  })
}

// --- Conflictos (409) ---------------------------------------------------------------

/** Reglas que el backend rechaza con 409, cada una con un mensaje en español. */
export type RouteConflictCode =
  | 'origin_required'
  | 'route_exists'
  | 'no_orders'
  | 'not_draft'
  | 'not_in_progress'
  | 'vehicle_not_found'
  | 'vehicle_inactive'
  | 'capacity_exceeded'
  | 'stale_stops'
  | 'order_not_eligible'
  | 'order_unlocated'
  | 'stop_not_found'
  | 'no_stops'
  | 'no_vehicle'
  | 'over_capacity'
  | 'km_pending'
  | 'vehicle_used'

/**
 * El backend rechazó la acción por una regla de despacho (409). `code` dice
 * cuál; si es una transición de pedido rechazada, trae el código del pedido.
 * Sigue siendo un `ApiError`, así que los formularios lo muestran igual.
 */
export class DispatchConflict extends ApiError {
  readonly code: RouteConflictCode | (string & {})
  /** Con `route_exists`: la fecha de la ruta que ya existe. */
  readonly date?: string

  constructor(error: ApiError) {
    super(error.status, error.message, { code: error.code, fieldErrors: error.fieldErrors, body: error.body })
    this.name = 'DispatchConflict'
    this.code = error.code ?? 'conflict'
    const date = (error.body as { date?: unknown } | null)?.date
    if (typeof date === 'string') this.date = date
  }
}

type Init = Parameters<typeof apiRequest>[1]

async function dispatchRequest<T>(url: string, init?: Init): Promise<T> {
  try {
    return await apiRequest<T>(url, init)
  } catch (failure) {
    if (failure instanceof ApiError && failure.status === 409) throw new DispatchConflict(failure)
    throw failure
  }
}
