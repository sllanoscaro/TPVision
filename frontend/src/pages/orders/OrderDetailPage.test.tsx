import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { OrderDetail, OrderStatus } from '../../lib/orders'
import { makeOrder } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'

/** Misma tabla que el backend (que es quien decide). */
const TRANSITIONS: Record<OrderStatus, OrderStatus[]> = {
  PENDING: ['CONFIRMED', 'CANCELLED'],
  CONFIRMED: ['OUT_FOR_DELIVERY', 'CANCELLED'],
  OUT_FOR_DELIVERY: ['DELIVERED', 'RESCHEDULED'],
  RESCHEDULED: ['CONFIRMED'],
  DELIVERED: [],
  FINALIZED: [],
  CANCELLED: [],
}

function withStatus(order: OrderDetail, status: OrderStatus): OrderDetail {
  return { ...order, status, allowed_transitions: TRANSITIONS[status], editable_fields: status === 'PENDING' ? order.editable_fields : [] }
}

/** Backend de un pedido que avanza de estado y registra el historial. */
function orderBackend(initial: OrderDetail) {
  let order = initial
  let eventId = 10
  const event = (from: OrderStatus, to: OrderStatus) => ({
    id: eventId++,
    kind: 'STATUS_CHANGE' as const,
    from_status: from,
    to_status: to,
    detail: {},
    created_at: '2026-12-11T21:05:00Z',
  })
  const change = (to: OrderStatus) => {
    order = { ...withStatus(order, to), events: [...order.events, event(order.status, to)] }
  }
  const finalizeIfDone = () => {
    if (order.status === 'DELIVERED' && order.is_paid) change('FINALIZED')
  }
  const backend = mockBackend('authenticated', {
    [`GET /api/orders/${order.id}/`]: () => order,
    [`POST /api/orders/${order.id}/transition/`]: ({ body }) => {
      const to = (body as { to: OrderStatus }).to
      if (to === 'CANCELLED' && order.is_paid)
        return [409, { detail: 'El pedido está pagado: primero desmarca el pago para cancelarlo.', code: 'paid' }]
      change(to)
      if (to === 'DELIVERED') order = { ...order, delivered_at: '2026-12-11T21:05:00Z' }
      finalizeIfDone()
      return order
    },
    [`POST /api/orders/${order.id}/payment/`]: ({ body }) => {
      order = { ...order, is_paid: (body as { is_paid: boolean }).is_paid }
      finalizeIfDone()
      return order
    },
  })
  return { backend, current: () => order }
}

const actions = () => screen.getByRole('region', { name: 'Estado y pago' })
const actionButtons = () =>
  within(actions())
    .queryAllByRole('button')
    .map((button) => button.textContent)
const transitions = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.url.endsWith('/transition/')).map((request) => request.body)

describe('detalle del pedido', () => {
  it('muestra cliente, entrega, productos, montos e historial', async () => {
    orderBackend(makeOrder({ id: 124, adjustment: -1000, total: 46000 }))
    renderApp('/pedidos/124')

    const delivery = await screen.findByRole('region', { name: 'Cliente y entrega' })
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Pedido #124Pendiente')
    expect(within(delivery).getByRole('link', { name: 'María José Pérez' })).toHaveAttribute('href', '/clientes/1')
    expect(within(delivery).getByRole('link', { name: '+56 9 1234 5678' })).toHaveAttribute('href', 'tel:+56912345678')
    expect(delivery).toHaveTextContent('Av. Alemania 0123, Temuco')
    expect(delivery).toHaveTextContent('jueves, 17 de diciembre de 2026, 18:00–21:00')

    const lines = screen.getByRole('region', { name: 'Productos · 10 bolsas' })
    expect(lines).toHaveTextContent('10 × Pellet Sur 15 kg ($4.500 c/u)$45.000')
    expect(lines).toHaveTextContent('Subtotal$45.000Despacho$2.000Ajuste-$1.000Total$46.000')

    const history = screen.getByRole('list', { name: 'Historial' })
    expect(within(history).getByRole('listitem')).toHaveTextContent('Pedido registrado como Pendiente10 dic 2026, 12:00')
    expect(screen.getByRole('link', { name: 'Editar pedido' })).toHaveAttribute('href', '/pedidos/124/editar')
  })

  it('pendiente: confirmar es la acción primaria, avisa la reserva de stock y actualiza el estado', async () => {
    const { backend } = orderBackend(makeOrder({ id: 124 }))
    const { user } = renderApp('/pedidos/124')

    await screen.findByRole('region', { name: 'Estado y pago' })
    expect(actionButtons()).toEqual(['Confirmar pedido', 'Cancelar pedido'])

    await user.click(screen.getByRole('button', { name: 'Confirmar pedido' }))
    const dialog = screen.getByRole('dialog', { name: '¿Confirmar el pedido #124?' })
    expect(dialog).toHaveAccessibleDescription(
      'Se reservarán 10 bolsas del stock. Entrega acordada: jueves, 17 de diciembre de 2026, 18:00–21:00.',
    )
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar pedido' }))

    expect(await within(actions()).findByText('El pedido quedó Confirmado.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Confirmado')
    expect(actionButtons()).toEqual(['Salir a reparto', 'Cancelar pedido'])
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Estado y pago' })).toHaveFocus())
    expect(screen.getByRole('list', { name: 'Historial' })).toHaveTextContent('De Pendiente a Confirmado')
    expect(transitions(backend)).toEqual([{ to: 'CONFIRMED' }])
  })

  it('sin fecha ni franja, confirmar lleva a completar la entrega', async () => {
    const order = makeOrder({ id: 124, delivery_date: null, window_from: null, window_to: null })
    const { backend } = orderBackend(order)
    backend.routes['GET /api/products/'] = () => []
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))

    expect(currentPath()).toBe('/pedidos/124/editar')
    expect(await screen.findByText('Para confirmar el pedido, ingresa la fecha y la franja de entrega.')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByLabelText('Fecha de entrega')).toHaveFocus())
    expect(transitions(backend)).toEqual([])
  })

  it('en reparto: entregar pide confirmación; también se puede reprogramar o agregar bolsas', async () => {
    const order = withStatus(makeOrder({ id: 124 }), 'OUT_FOR_DELIVERY')
    const { backend } = orderBackend({ ...order, editable_fields: ['add_bags'] })
    const { user } = renderApp('/pedidos/124')

    await screen.findByRole('region', { name: 'Estado y pago' })
    expect(actionButtons()).toEqual(['Marcar entregado', 'No se pudo entregar'])
    expect(within(actions()).getByRole('link', { name: 'Agregar bolsas' })).toHaveAttribute('href', '/pedidos/124/editar')
    expect(screen.queryByRole('link', { name: 'Editar pedido' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Marcar entregado' }))
    const dialog = screen.getByRole('dialog', { name: '¿Marcar el pedido #124 como entregado?' })
    await user.click(within(dialog).getByRole('button', { name: 'Volver' }))
    expect(transitions(backend)).toEqual([])

    await user.click(screen.getByRole('button', { name: 'Marcar entregado' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Marcar entregado' }))

    expect(await within(actions()).findByText('El pedido quedó Entregado.')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Cliente y entrega' })).toHaveTextContent('Entregado11 dic 2026, 18:05')
    expect(actionButtons()).toEqual([])
    expect(actions()).toHaveTextContent('Cuando quede pagado pasará solo a Finalizado.')
  })

  it('"No se pudo entregar" reprograma sin confirmación y ofrece cambiar la fecha', async () => {
    const order = withStatus(makeOrder({ id: 124 }), 'OUT_FOR_DELIVERY')
    orderBackend(order)
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('button', { name: 'No se pudo entregar' }))

    expect(await within(actions()).findByText('El pedido quedó Reprogramado.')).toBeInTheDocument()
    expect(actionButtons()).toEqual(['Confirmar nueva entrega'])
    expect(within(actions()).getByRole('link', { name: 'Cambiar fecha y franja' })).toHaveAttribute(
      'href',
      '/pedidos/124/editar',
    )
  })

  it('marcar pagado un pedido entregado lo finaliza y bloquea el pago', async () => {
    const order = withStatus(makeOrder({ id: 124, delivered_at: '2026-12-11T21:05:00Z' }), 'DELIVERED')
    const { backend } = orderBackend(order)
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('checkbox', { name: 'Pagado' }))

    expect(
      await within(actions()).findByText('El pedido quedó pagado y, como ya estaba entregado, pasó a Finalizado.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Finalizado')
    const paid = screen.getByRole('checkbox', { name: 'Pagado' })
    expect(paid).toBeChecked()
    expect(paid).toBeDisabled()
    expect(paid).toHaveAccessibleDescription('El pedido está finalizado: su pago ya no se puede cambiar.')
    expect(backend.requests.find((request) => request.url.endsWith('/payment/'))?.body).toEqual({ is_paid: true })
  })

  it('un pedido pagado no se puede cancelar hasta desmarcar el pago', async () => {
    orderBackend(withStatus(makeOrder({ id: 124, is_paid: true }), 'CONFIRMED'))
    const { user } = renderApp('/pedidos/124')

    const cancel = await screen.findByRole('button', { name: 'Cancelar pedido' })
    expect(cancel).toBeDisabled()
    expect(cancel).toHaveAccessibleDescription('El pedido está pagado: para cancelarlo, primero desmarca el pago.')

    await user.click(screen.getByRole('checkbox', { name: 'Pagado' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancelar pedido' })).toBeEnabled())
  })

  it('cancelar pide confirmación, con el foco en la opción segura', async () => {
    const { backend } = orderBackend(makeOrder({ id: 124 }))
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('button', { name: 'Cancelar pedido' }))
    const dialog = screen.getByRole('dialog', { name: '¿Cancelar el pedido #124?' })
    expect(within(dialog).getByRole('button', { name: 'No cancelar' })).toHaveFocus()
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar pedido' }))

    expect(await within(actions()).findByText('El pedido quedó Cancelado.')).toBeInTheDocument()
    expect(actionButtons()).toEqual([])
    expect(actions()).toHaveTextContent('El pedido está cancelado y ya no cambia de estado.')
    expect(screen.getByRole('checkbox', { name: 'Pagado' })).toBeDisabled()
    expect(transitions(backend)).toEqual([{ to: 'CANCELLED' }])
  })

  it('si el backend rechaza la acción, muestra el motivo', async () => {
    const { backend } = orderBackend(makeOrder({ id: 124 }))
    backend.routes['POST /api/orders/124/transition/'] = () => [
      409,
      { detail: 'La transición no está permitida: no se puede pasar de Cancelado a Confirmado.', code: 'transition_not_allowed' },
    ]
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Confirmar pedido' }))

    expect(await within(actions()).findByRole('alert')).toHaveTextContent(
      'La transición no está permitida: no se puede pasar de Cancelado a Confirmado.',
    )
  })

  it('el historial muestra las bolsas agregadas en reparto', async () => {
    const order = makeOrder({
      id: 124,
      events: [
        { id: 1, kind: 'STATUS_CHANGE', from_status: null, to_status: 'PENDING', detail: {}, created_at: '2026-12-10T15:00:00Z' },
        {
          id: 2,
          kind: 'BAGS_ADDED',
          from_status: null,
          to_status: null,
          detail: {
            bags: 3,
            lines: [
              { product: 'Pellet Sur 15 kg', added: 2, quantity: 12 },
              { product: 'Pellet Norte 18 kg', added: 1, quantity: 1 },
            ],
          },
          created_at: '2026-12-11T20:00:00Z',
        },
      ],
    })
    orderBackend(order)
    renderApp('/pedidos/124')

    const items = within(await screen.findByRole('list', { name: 'Historial' })).getAllByRole('listitem')
    expect(items[1]).toHaveTextContent(
      'Se agregaron 3 bolsas en reparto+2 Pellet Sur 15 kg (ahora 12); 1 × Pellet Norte 18 kg (nuevo)11 dic 2026, 17:00',
    )
    expect(within(items[1]).getByText('11 dic 2026, 17:00')).toHaveAttribute('datetime', '2026-12-11T20:00:00Z')
  })

  it('el aviso de la pantalla anterior se quita tras la siguiente acción', async () => {
    orderBackend(makeOrder({ id: 124 }))
    const { user } = renderApp({ pathname: '/pedidos/124', state: { flash: 'Pedido #124 registrado para María José Pérez.' } })

    expect(await screen.findByText('Pedido #124 registrado para María José Pérez.')).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Confirmar pedido' }))

    expect(await within(actions()).findByText('El pedido quedó Confirmado.')).toBeInTheDocument()
    expect(screen.queryByText('Pedido #124 registrado para María José Pérez.')).not.toBeInTheDocument()
  })

  it('sin stock suficiente, avisa los faltantes y permite confirmar igual', async () => {
    const shortage = { product_id: 1, product: 'Pellet Sur 15 kg', requested: 10, available: 2, missing: 8 }
    let order = makeOrder({ id: 124 })
    const backend = mockBackend('authenticated', {
      'GET /api/orders/124/': () => order,
      'POST /api/orders/124/transition/': ({ body }) => {
        if (!(body as { allow_shortage?: boolean }).allow_shortage)
          return [
            409,
            {
              detail: 'No hay stock suficiente para confirmar: faltan 8 bolsas de Pellet Sur 15 kg.',
              code: 'insufficient_stock',
              shortages: [shortage],
            },
          ]
        order = {
          ...withStatus(order, 'CONFIRMED'),
          events: [
            ...order.events,
            { id: 2, kind: 'STATUS_CHANGE', from_status: 'PENDING', to_status: 'CONFIRMED', detail: {}, created_at: '2026-12-11T21:05:00Z' },
            {
              id: 3,
              kind: 'STOCK_SHORTAGE',
              from_status: null,
              to_status: null,
              detail: { action: 'confirm', shortages: [shortage] },
              created_at: '2026-12-11T21:05:00Z',
            },
          ],
        }
        return order
      },
    })
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Confirmar pedido' }))

    const warning = await screen.findByRole('dialog', { name: 'No hay stock suficiente' })
    expect(warning).toHaveTextContent('Pellet Sur 15 kg: pides 10 y hay 2 disponibles. Faltan 8.')
    expect(within(warning).getByRole('button', { name: 'Volver' })).toHaveFocus()
    expect(screen.getAllByRole('heading', { level: 1 })[0]).toHaveTextContent('Pendiente')
    await user.click(within(warning).getByRole('button', { name: 'Confirmar igual' }))

    expect(
      await within(actions()).findByText('El pedido quedó Confirmado con stock insuficiente: el historial registra el faltante.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const items = within(screen.getByRole('list', { name: 'Historial' })).getAllByRole('listitem')
    expect(items.at(-1)).toHaveTextContent('Confirmado con stock insuficiente: faltan 8 bolsas de Pellet Sur 15 kg')
    expect(transitions(backend)).toEqual([{ to: 'CONFIRMED' }, { to: 'CONFIRMED', allow_shortage: true }])
  })

  it('volver del aviso de stock deja el pedido sin confirmar', async () => {
    const shortage = { product_id: 1, product: 'Pellet Sur 15 kg', requested: 10, available: 0, missing: 10 }
    const backend = mockBackend('authenticated', {
      'GET /api/orders/124/': () => makeOrder({ id: 124 }),
      'POST /api/orders/124/transition/': () => [409, { detail: 'No hay stock.', code: 'insufficient_stock', shortages: [shortage] }],
    })
    const { user } = renderApp('/pedidos/124')

    await user.click(await screen.findByRole('button', { name: 'Confirmar pedido' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Confirmar pedido' }))
    await user.click(await screen.findByRole('button', { name: 'Volver' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Pendiente')
    expect(within(actions()).queryByRole('alert')).toBeEmptyDOMElement()
    expect(transitions(backend)).toHaveLength(1)
  })

  it('el historial muestra un cambio guardado con stock insuficiente', async () => {
    orderBackend(
      makeOrder({
        id: 124,
        events: [
          { id: 1, kind: 'STATUS_CHANGE', from_status: null, to_status: 'PENDING', detail: {}, created_at: '2026-12-10T15:00:00Z' },
          {
            id: 2,
            kind: 'STOCK_SHORTAGE',
            from_status: null,
            to_status: null,
            detail: {
              action: 'edit',
              shortages: [
                { product_id: 1, product: 'Pellet Sur 15 kg', requested: 5, available: 3, missing: 2 },
                { product_id: 2, product: 'Pellet Andes 18 kg', requested: 1, available: 0, missing: 1 },
              ],
            },
            created_at: '2026-12-11T20:00:00Z',
          },
        ],
      }),
    )
    renderApp('/pedidos/124')

    const items = within(await screen.findByRole('list', { name: 'Historial' })).getAllByRole('listitem')
    expect(items[1]).toHaveTextContent(
      'Guardado con stock insuficiente: faltan 2 bolsas de Pellet Sur 15 kg y 1 bolsa de Pellet Andes 18 kg11 dic 2026, 17:00',
    )
  })
})
