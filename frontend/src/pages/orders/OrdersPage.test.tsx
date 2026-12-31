import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { listItem, makeCustomer, makeOrder, makeProduct } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRequest } from '../../test/renderApp'

const juan = makeCustomer({ id: 2, name: 'Juan Soto' })
const orders = [
  listItem(makeOrder({ id: 124, status: 'CONFIRMED', delivery_date: '2026-12-17', is_paid: true })),
  listItem(
    makeOrder({
      id: 125,
      status: 'PENDING',
      customer: { ...makeOrder().customer, id: juan.id, name: juan.name },
      commune: 'PLC',
      delivery_date: null,
      window_from: null,
      window_to: null,
      bags: 1,
      total: 6500,
    }),
  ),
]

/** Simula los filtros del backend: estado (lista) y rango de fechas de entrega. */
function filterOrders({ url }: FakeRequest) {
  const status = url.searchParams.get('status')?.split(',')
  const from = url.searchParams.get('from')
  const to = url.searchParams.get('to')
  return orders.filter(
    (order) =>
      (!status || status.includes(order.status)) &&
      (!from || (order.delivery_date !== null && order.delivery_date >= from)) &&
      (!to || (order.delivery_date !== null && order.delivery_date <= to)),
  )
}

const orderRequests = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests
    .map((request) => request.url)
    // Sin el contador del menú, que se consulta en todas las pantallas.
    .filter((url) => url.startsWith('/api/orders/') && url !== '/api/orders/whatsapp-pending/')

describe('lista de pedidos', () => {
  it('muestra cliente, comuna, entrega, bolsas, total, pago y estado de cada pedido', async () => {
    mockBackend('authenticated', { 'GET /api/orders/': filterOrders })
    renderApp('/pedidos')

    const table = await screen.findByRole('table', { name: 'Pedidos' })
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['María José PérezPedido #124', 'Temuco jue, 17 dic, 18:00–21:00', '10 bolsas', '$47.000Pagado', 'Confirmado'],
      ['Juan SotoPedido #125', 'Padre Las Casas Sin fecha', '1 bolsa', '$6.500Sin pagar', 'Pendiente'],
    ])
    expect(within(table).getByRole('link', { name: 'María José Pérez' })).toHaveAttribute('href', '/pedidos/124')
    expect(screen.getByRole('link', { name: 'Nuevo pedido' })).toHaveAttribute('href', '/pedidos/nuevo')
  })

  it('filtra por estado con chips que indican si están elegidos', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/orders/': filterOrders })
    const { user } = renderApp('/pedidos')
    await screen.findByRole('table')
    const all = screen.getByRole('button', { name: 'Todos' })
    expect(all).toHaveAttribute('aria-pressed', 'true')

    await user.click(screen.getByRole('button', { name: 'Confirmado' }))

    expect(await screen.findByText('1 pedido')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmado' })).toHaveAttribute('aria-pressed', 'true')
    expect(all).toHaveAttribute('aria-pressed', 'false')
    expect(orderRequests(backend).at(-1)).toBe('/api/orders/?status=CONFIRMED')

    await user.click(screen.getByRole('button', { name: 'Pendiente' }))
    await waitFor(() => expect(orderRequests(backend).at(-1)).toBe('/api/orders/?status=PENDING%2CCONFIRMED'))
    expect(currentPath()).toBe('/pedidos?estado=PENDING%2CCONFIRMED')

    await user.click(all)
    await waitFor(() => expect(orderRequests(backend).at(-1)).toBe('/api/orders/'))
  })

  it('filtra por rango de fechas de entrega', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/orders/': filterOrders })
    const { user } = renderApp('/pedidos')
    await screen.findByRole('table')
    const dates = screen.getByRole('group', { name: 'Fecha de entrega' })

    await user.type(within(dates).getByLabelText('Desde'), '2026-12-17')
    await user.type(within(dates).getByLabelText('Hasta'), '2026-12-17')

    expect(await screen.findByText('1 pedido')).toBeInTheDocument()
    expect(orderRequests(backend).at(-1)).toBe('/api/orders/?from=2026-12-17&to=2026-12-17')
  })

  it('los filtros se conservan al volver desde el detalle', async () => {
    mockBackend('authenticated', {
      'GET /api/orders/': filterOrders,
      'GET /api/orders/124/': () => makeOrder({ id: 124, status: 'CONFIRMED' }),
    })
    const { user } = renderApp('/pedidos')
    await screen.findByRole('table')
    await user.click(screen.getByRole('button', { name: 'Confirmado' }))
    await user.type(within(screen.getByRole('group', { name: 'Fecha de entrega' })).getByLabelText('Desde'), '2026-12-01')
    await user.click(await screen.findByRole('link', { name: 'María José Pérez' }))
    expect(currentPath()).toBe('/pedidos/124')

    await user.click(within(await screen.findByRole('main')).getByRole('link', { name: 'Pedidos' }))

    expect(currentPath()).toBe('/pedidos?estado=CONFIRMED&desde=2026-12-01')
    expect(await screen.findByText('1 pedido')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmado' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(screen.getByRole('group', { name: 'Fecha de entrega' })).getByLabelText('Desde')).toHaveValue('2026-12-01')
  })

  it('sin pedidos, explica qué hacer', async () => {
    mockBackend('authenticated', { 'GET /api/orders/': () => [] })
    renderApp('/pedidos')

    expect(await screen.findByRole('heading', { name: 'Aún no hay pedidos' })).toBeInTheDocument()
  })

  it('si los filtros no dejan pedidos, ofrece quitarlos', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/orders/': filterOrders })
    const { user } = renderApp('/pedidos?estado=CANCELLED')

    expect(await screen.findByRole('heading', { name: 'No hay pedidos con estos filtros' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Quitar filtros' }))

    expect(await screen.findByText('2 pedidos')).toBeInTheDocument()
    expect(currentPath()).toBe('/pedidos')
    expect(orderRequests(backend)).toEqual(['/api/orders/?status=CANCELLED', '/api/orders/'])
  })
})

describe('filtro por producto', () => {
  const sur = makeProduct({ id: 3, label: 'Pellet Sur 15 kg' })
  const viejo = makeProduct({ id: 4, brand: 'Pellet Viejo', label: 'Pellet Viejo 15 kg', is_active: false })

  it('la dirección con estado y producto muestra los filtros aplicados', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/orders/': filterOrders,
      'GET /api/products/': () => [sur, viejo],
    })
    renderApp('/pedidos?estado=CONFIRMED,RESCHEDULED&producto=3')

    const select = await screen.findByRole('combobox', { name: 'Producto' })
    await waitFor(() => expect(select).toHaveDisplayValue('Pellet Sur 15 kg'))
    expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Todos',
      'Pellet Sur 15 kg',
      'Pellet Viejo 15 kg (desactivado)',
    ])
    expect(screen.getByRole('button', { name: 'Confirmado' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Reprogramado' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Pendiente' })).toHaveAttribute('aria-pressed', 'false')
    expect(orderRequests(backend)).toEqual(['/api/orders/?status=CONFIRMED%2CRESCHEDULED&product=3'])
  })

  it('elegir un producto filtra, se conserva en la dirección y se quita con los demás filtros', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/orders/': ({ url }) => (url.searchParams.get('product') === '4' ? [] : filterOrders({ url } as FakeRequest)),
      'GET /api/products/': () => [sur, viejo],
    })
    const { user } = renderApp('/pedidos')
    await screen.findByRole('table')

    await user.selectOptions(screen.getByRole('combobox', { name: 'Producto' }), 'Pellet Viejo 15 kg (desactivado)')

    expect(await screen.findByRole('heading', { name: 'No hay pedidos con estos filtros' })).toBeInTheDocument()
    expect(currentPath()).toBe('/pedidos?producto=4')
    expect(sessionStorage.getItem('tpvision:pedidos-filtros')).toBe('producto=4')
    await user.click(screen.getByRole('button', { name: 'Quitar filtros' }))

    expect(await screen.findByText('2 pedidos')).toBeInTheDocument()
    expect(currentPath()).toBe('/pedidos')
    expect(orderRequests(backend)).toEqual(['/api/orders/', '/api/orders/?product=4', '/api/orders/'])
  })
})

describe('cargo por despacho', () => {
  it('muestra el valor actual y guarda uno nuevo', async () => {
    let fee = 2000
    const backend = mockBackend('authenticated', {
      'GET /api/orders/': () => [],
      'GET /api/settings/delivery-fee/': () => ({ delivery_fee: fee }),
      'PUT /api/settings/delivery-fee/': ({ body }) => {
        fee = (body as { delivery_fee: number }).delivery_fee
        return { delivery_fee: fee }
      },
    })
    const { user } = renderApp('/pedidos')

    await user.click(await screen.findByRole('button', { name: 'Despacho' }))
    const dialog = screen.getByRole('dialog', { name: 'Cargo por despacho' })
    const input = await within(dialog).findByRole('textbox', { name: 'Cargo por pedido ($)' })
    expect(input).toHaveValue('2000')
    expect(input).toHaveFocus()
    expect(input).toHaveAccessibleDescription('Se aplica a los pedidos nuevos. Los pedidos ya registrados conservan su cargo.')

    await user.clear(input)
    await user.type(input, '2.500')
    await user.click(within(dialog).getByRole('button', { name: 'Guardar cargo' }))

    expect(await screen.findByText('El cargo por despacho quedó en $2.500 para los pedidos nuevos.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(backend.requests.find((request) => request.method === 'PUT')?.body).toEqual({ delivery_fee: 2500 })
  })

  it('rechaza un cargo negativo o con decimales', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/orders/': () => [],
      'GET /api/settings/delivery-fee/': () => ({ delivery_fee: 0 }),
    })
    const { user } = renderApp('/pedidos')
    await user.click(await screen.findByRole('button', { name: 'Despacho' }))
    const input = await screen.findByRole('textbox', { name: 'Cargo por pedido ($)' })

    await user.clear(input)
    await user.type(input, '-100')
    await user.click(screen.getByRole('button', { name: 'Guardar cargo' }))

    expect(input).toHaveAccessibleDescription(/El cargo debe ser un número entero de pesos, 0 o mayor/)
    expect(backend.requests.filter((request) => request.method === 'PUT')).toEqual([])
  })
})

describe('contacto de la respuesta automática de WhatsApp', () => {
  const HINT =
    'Los clientes que escriban al número de avisos recibirán este número para hablar contigo. Déjalo vacío para no responderles.'

  function contactBackend(initial = '') {
    let phone = initial
    return mockBackend('authenticated', {
      'GET /api/orders/': () => [],
      'GET /api/settings/whatsapp-contact/': () => ({ admin_phone: phone, updated_at: '2026-12-22T15:00:00Z' }),
      'PUT /api/settings/whatsapp-contact/': ({ body }) => {
        const raw = (body as { admin_phone: string }).admin_phone
        const digits = raw.replace(/\D/g, '').replace(/^56/, '')
        phone = raw ? `+56${digits}` : ''
        return { admin_phone: phone, updated_at: '2026-12-22T15:01:00Z' }
      },
    })
  }

  it('guarda un celular válido y lo confirma', async () => {
    const backend = contactBackend()
    const { user } = renderApp('/pedidos')
    await user.click(await screen.findByRole('button', { name: 'WhatsApp' }))
    const dialog = screen.getByRole('dialog', { name: 'Avisos por WhatsApp' })
    const input = await within(dialog).findByRole('textbox', { name: 'Celular de contacto' })
    expect(input).toHaveValue('')
    expect(input).toHaveFocus()
    expect(input).toHaveAttribute('type', 'tel')
    expect(input).toHaveAttribute('autocomplete', 'tel')
    expect(input).toHaveAccessibleDescription(HINT)

    await user.type(input, '9 1234 5678')
    await user.click(within(dialog).getByRole('button', { name: 'Guardar contacto' }))

    expect(
      await screen.findByText('La respuesta automática de WhatsApp entregará el contacto +56 9 1234 5678.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(backend.requests.find((request) => request.method === 'PUT')?.body).toEqual({ admin_phone: '9 1234 5678' })
  })

  it('rechaza un teléfono que no es celular, con el error junto al campo y el foco en el resumen', async () => {
    const backend = contactBackend()
    const { user } = renderApp('/pedidos')
    await user.click(await screen.findByRole('button', { name: 'WhatsApp' }))
    const input = await screen.findByRole('textbox', { name: 'Celular de contacto' })

    await user.type(input, '45 221 3344')
    await user.click(screen.getByRole('button', { name: 'Guardar contacto' }))

    expect(input).toHaveAccessibleDescription(/El celular no es válido\. Escribe un celular chileno, por ejemplo 9 1234 5678\./)
    expect(input).toHaveAttribute('aria-invalid', 'true')
    const summary = screen.getByRole('alert')
    await waitFor(() => expect(summary).toHaveFocus())
    expect(within(summary).getByRole('link', { name: /El celular no es válido/ })).toHaveAttribute('href', '#admin-phone')
    expect(backend.requests.filter((request) => request.method === 'PUT')).toEqual([])
  })

  it('muestra el contacto actual y guardarlo vacío desactiva la respuesta', async () => {
    const backend = contactBackend('+56987654321')
    const { user } = renderApp('/pedidos')
    await user.click(await screen.findByRole('button', { name: 'WhatsApp' }))
    const input = await screen.findByRole('textbox', { name: 'Celular de contacto' })
    expect(input).toHaveValue('+56 9 8765 4321')

    await user.clear(input)
    await user.click(screen.getByRole('button', { name: 'Guardar contacto' }))

    expect(await screen.findByText('La respuesta automática de WhatsApp quedó desactivada.')).toBeInTheDocument()
    expect(backend.requests.find((request) => request.method === 'PUT')?.body).toEqual({ admin_phone: '' })
  })
})
