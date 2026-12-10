import type { Customer } from '../lib/customers'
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
