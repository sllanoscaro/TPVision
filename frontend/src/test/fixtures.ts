import type { RouteDetail, RouteStop, RouteSummary, RouteVehicle } from '../lib/dispatch'
import type { Customer } from '../lib/customers'
import type { Forecast } from '../lib/forecast'
import type { Order, OrderDetail } from '../lib/orders'
import type { Product } from '../lib/products'

export function makeCustomer(fields: Partial<Customer> = {}): Customer {
  return {
    id: 1,
    name: 'María José Pérez',
    phone: '+56912345678',
    address: 'Av. Alemania 0123',
    commune: 'TEMUCO',
    weekday_from: '18:00:00',
    weekday_to: '21:00:00',
    weekend_from: null,
    weekend_to: null,
    is_active: true,
    needs_review: false,
    latitude: '-38.735912',
    longitude: '-72.610123',
    formatted_address: 'Av. Alemania 0123, Temuco, Araucanía',
    location_status: 'LOCATED',
    shipment_notices: { status: 'UNSET', changed_at: null, source: '' },
    created_at: '2026-12-01T12:00:00Z',
    updated_at: '2026-12-01T12:00:00Z',
    ...fields,
  }
}

export function makeProduct(fields: Partial<Product> = {}): Product {
  return {
    id: 1,
    brand: 'Pellet Sur',
    weight_kg: 15,
    unit_price: 4500,
    label: 'Pellet Sur 15 kg',
    is_active: true,
    created_at: '2026-12-01T12:00:00Z',
    updated_at: '2026-12-01T12:00:00Z',
    ...fields,
  }
}

export function makeOrder(fields: Partial<OrderDetail> = {}): OrderDetail {
  const customer = makeCustomer()
  const order: OrderDetail = {
    id: 124,
    source: 'ADMIN',
    acceptance: 'NONE',
    accepted_at: null,
    customer: {
      id: customer.id,
      name: customer.name,
      phone: customer.phone,
      is_active: true,
      weekday_from: customer.weekday_from,
      weekday_to: customer.weekday_to,
      weekend_from: customer.weekend_from,
      weekend_to: customer.weekend_to,
    },
    address: customer.address,
    commune: 'TEMUCO',
    latitude: customer.latitude,
    longitude: customer.longitude,
    formatted_address: customer.formatted_address,
    location_status: customer.location_status,
    delivery_date: '2026-12-17',
    window_from: '18:00:00',
    window_to: '21:00:00',
    delivery_fee: 2000,
    adjustment: 0,
    is_paid: false,
    status: 'PENDING',
    created_at: '2026-12-10T15:00:00Z',
    delivered_at: null,
    subtotal: 45000,
    bags: 10,
    total: 47000,
    allowed_transitions: ['CONFIRMED', 'CANCELLED'],
    editable_fields: ['lines', 'address', 'commune', 'delivery_date', 'window_from', 'window_to', 'delivery_fee', 'adjustment'],
    lines: [{ id: 1, product: 1, product_label: 'Pellet Sur 15 kg', quantity: 10, unit_price: 4500, line_total: 45000 }],
    events: [{ id: 1, kind: 'STATUS_CHANGE', from_status: null, to_status: 'PENDING', detail: {}, created_at: '2026-12-10T15:00:00Z' }],
    ...fields,
  }
  return order
}

/** Pedido como lo entrega la lista (sin líneas ni historial). */
export function listItem(order: OrderDetail): Order {
  const { lines: _lines, events: _events, ...item } = order
  return item
}

/** Parada de una ruta (Temuco, franja de mañana, 10 bolsas de 15 kg). */
export function makeStop(fields: Partial<RouteStop> = {}): RouteStop {
  return {
    order_id: 201,
    customer_name: 'María José Pérez',
    address: 'Av. Alemania 0123',
    commune: 'TEMUCO',
    window_from: '10:00',
    window_to: '13:00',
    position: 1,
    customer_phone: '+56912345678',
    latitude: '-38.735912',
    longitude: '-72.610123',
    bags: 10,
    weight_kg: 150,
    delivery_fee: 2000,
    order_status: 'CONFIRMED',
    state: 'PLANNED',
    window_warning: false,
    ...fields,
  }
}

export const KIA: RouteVehicle = { id: 1, name: 'Kia Sorento', capacity_kg: 450, km_per_liter: 10, is_active: true }

/** Ruta en Borrador del 12 de diciembre con dos paradas, lista para iniciar. */
export function makeRoute(fields: Partial<RouteDetail> = {}): RouteDetail {
  const stops = fields.stops ?? [
    makeStop(),
    makeStop({
      order_id: 202,
      customer_name: 'Juan Soto',
      address: 'Los Aromos 45',
      commune: 'PLC',
      window_from: '18:00',
      window_to: '21:00',
      position: 2,
      latitude: '-38.766900',
      longitude: '-72.597300',
      bags: 4,
      weight_kg: 72,
    }),
  ]
  return {
    date: '2026-12-12',
    status: 'DRAFT',
    vehicle: KIA,
    stop_count: stops.length,
    pending_count: stops.length,
    delivered_count: 0,
    distance_m: 38400,
    km_per_liter: 10,
    diesel_price: 1000,
    cost: 3840,
    collected: 0,
    difference: -3840,
    origin: { latitude: '-38.739000', longitude: '-72.630000', address: 'Av. Pablo Neruda 01020' },
    load_kg: stops.reduce((sum, stop) => sum + stop.weight_kg, 0),
    capacity_kg: 450,
    over_capacity: false,
    excess_kg: null,
    suggested_vehicle_id: 1,
    stops,
    outside_orders: [],
    unlocated_orders: [],
    start_blocker: null,
    allowed_actions: ['change_vehicle', 'reorder', 'add_stops', 'remove_stop', 'regenerate', 'start'],
    started_at: null,
    finished_at: null,
    ...fields,
  }
}

/** Resumen de la lista de rutas. */
export function routeSummary(route: RouteDetail): RouteSummary {
  const { date, status, vehicle, stop_count, pending_count, delivered_count, distance_m, km_per_liter, diesel_price, cost, collected, difference } = route
  return { date, status, vehicle, stop_count, pending_count, delivered_count, distance_m, km_per_liter, diesel_price, cost, collected, difference }
}

/** Proyección con ambos criterios (año anterior sin factor y ritmo reciente), hoy 12 de diciembre de 2026. */
export function makeForecast(fields: Partial<Forecast> = {}): Forecast {
  return {
    window: { from: '2026-12-12', to: '2027-01-10' },
    projection: 600,
    range: { low: 150, high: 600 },
    committed: { bags: 80, orders: 5 },
    estimate: { bags: 600, method: 'last_year' },
    last_year: { bags: 600, sold: 600, from: '2025-12-13', to: '2026-01-11', growth_factor: null },
    recent: { bags: 150, sold: 210, from: '2026-10-31', to: '2026-12-11' },
    stock: { in_warehouse: 250, difference: 350, stale: false },
    ...fields,
  }
}
