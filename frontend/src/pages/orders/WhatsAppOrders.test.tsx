import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { OrderDetail, OrderEvent } from '../../lib/orders'
import { listItem, makeOrder } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'

const fromWhatsApp = (fields: Partial<OrderDetail> = {}) => makeOrder({ source: 'WHATSAPP', ...fields })
const ACCEPTED = { acceptance: 'CURRENT', accepted_at: '2027-01-03T13:15:00Z' } as const
const LABELS = /Cliente aceptó|Sin aceptar|Aceptó otra versión/

describe('lista de pedidos hechos por WhatsApp', () => {
  it('marca el origen y, en Pendiente o Confirmado, si el cliente aceptó', async () => {
    const orders = [
      fromWhatsApp({ id: 1 }),
      fromWhatsApp({ id: 2, status: 'CONFIRMED', ...ACCEPTED }),
      fromWhatsApp({ id: 3, acceptance: 'OUTDATED' }),
      fromWhatsApp({ id: 4, status: 'OUT_FOR_DELIVERY', ...ACCEPTED }),
      makeOrder({ id: 5 }),
    ]
    mockBackend('authenticated', { 'GET /api/orders/': () => orders.map(listItem) })
    renderApp('/pedidos')

    const rows = within(await screen.findByRole('table', { name: 'Pedidos' })).getAllByRole('row').slice(1)
    expect(rows.map((row) => within(row).queryByText(LABELS)?.textContent)).toEqual([
      'Sin aceptar',
      'Cliente aceptó',
      'Aceptó otra versión',
      undefined,
      undefined,
    ])
    expect(rows.map((row) => Boolean(within(row).queryByText('WhatsApp')))).toEqual([true, true, true, true, false])
  })

  it('filtra los hechos por WhatsApp y conserva el filtro en la dirección', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/orders/': () => [] })
    const { user } = renderApp('/pedidos?estado=PENDING')
    await user.click(await screen.findByRole('checkbox', { name: 'Solo hechos por WhatsApp' }))

    await waitFor(() => expect(currentPath()).toBe('/pedidos?estado=PENDING&origen=whatsapp'))
    await waitFor(() =>
      expect(backend.requests.map((request) => request.url)).toContain('/api/orders/?status=PENDING&source=whatsapp'),
    )
    await user.click(await screen.findByRole('button', { name: 'Quitar filtros' }))
    expect(currentPath()).toBe('/pedidos')
    expect(screen.getByRole('checkbox', { name: 'Solo hechos por WhatsApp' })).not.toBeChecked()
  })
})

function openOrder(order: OrderDetail) {
  mockBackend('authenticated', {
    [`GET /api/orders/${order.id}/`]: () => order,
    [`POST /api/orders/${order.id}/transition/`]: () => ({ ...order, status: 'CONFIRMED', allowed_transitions: [] }),
  })
  return renderApp(`/pedidos/${order.id}`)
}

describe('detalle de un pedido hecho por WhatsApp', () => {
  it('muestra cuándo lo aceptó, y confirmar no advierte nada', async () => {
    const { user } = openOrder(fromWhatsApp(ACCEPTED))
    expect(
      await screen.findByText(/^Hecho por el cliente en WhatsApp\. Aceptó el resumen el 3 ene 2027, 10:15\.$/),
    ).toBeVisible()

    await user.click(screen.getByRole('button', { name: 'Confirmar pedido' }))
    expect(within(await screen.findByRole('dialog')).queryByText(/aún no acepta|cambió después/)).not.toBeInTheDocument()
  })

  it.each([
    ['NONE', 'El cliente aún no acepta el resumen de este pedido.'],
    ['OUTDATED', 'El pedido cambió después de que el cliente lo aceptó. Avísale del cambio antes de confirmar.'],
  ] as const)('sin aceptación vigente (%s) lo advierte al confirmar y permite seguir', async (acceptance, warning) => {
    const { user } = openOrder(fromWhatsApp({ acceptance }))
    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(warning)).toBeVisible()
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar pedido' }))
    expect(await screen.findByText('El pedido quedó Confirmado.')).toBeVisible()
  })

  it('confirmado y cambiado después: pide avisarle', async () => {
    openOrder(fromWhatsApp({ status: 'CONFIRMED', acceptance: 'OUTDATED', allowed_transitions: [] }))
    expect(await screen.findByText(/lo aceptó\. Avísale del cambio\.$/)).toBeVisible()
  })

  it('desde En reparto solo dice el origen, y un pedido del administrador no dice nada', async () => {
    const { unmount } = openOrder(fromWhatsApp({ status: 'OUT_FOR_DELIVERY', allowed_transitions: [] }))
    expect(await screen.findByText('Hecho por el cliente en WhatsApp.')).toBeVisible()
    unmount()

    openOrder(makeOrder())
    await screen.findByRole('button', { name: 'Confirmar pedido' })
    expect(screen.queryByText(/Hecho por el cliente/)).not.toBeInTheDocument()
  })

  it('el historial muestra la corrección, con lo que cambió, y la aceptación', async () => {
    const event = (id: number, fields: Partial<OrderEvent>): OrderEvent => ({
      id,
      kind: 'CUSTOMER_ACCEPTED',
      from_status: null,
      to_status: null,
      detail: {},
      created_at: '2027-01-03T13:15:00Z',
      ...fields,
    })
    const line = (product_id: number, product: string, quantity: number) => ({ product_id, product, quantity })
    openOrder(
      fromWhatsApp({
        events: [
          event(1, {
            kind: 'CUSTOMER_CORRECTED',
            detail: {
              before: {
                lines: [line(1, 'Pellet Sur 15 kg', 10), line(2, 'Roble 15 kg', 2)],
                delivery_date: '2027-01-08',
                window_from: '18:00',
                window_to: '21:00',
              },
              after: {
                lines: [line(1, 'Pellet Sur 15 kg', 15), line(3, 'Andes 18 kg', 1)],
                delivery_date: '2027-01-09',
                window_from: '09:00',
                window_to: '12:00',
              },
            },
          }),
          event(2, {}),
        ],
      }),
    )
    const history = await screen.findByRole('list', { name: 'Historial' })
    const [corrected, accepted] = within(history).getAllByRole('listitem')
    expect(corrected).toHaveTextContent(
      'El cliente corrigió el pedidoPellet Sur 15 kg: de 10 a 15 bolsas; agregó 1 bolsa de Andes 18 kg; quitó Roble 15 kg; ' +
        'entrega: de vie, 8 ene, 18:00–21:00 a sáb, 9 ene, 09:00–12:00',
    )
    expect(accepted).toHaveTextContent('El cliente aceptó el pedido')
  })
})
