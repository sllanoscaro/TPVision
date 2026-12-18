import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeCustomer, makeOrder, makeProduct } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRequest, FakeRoutes } from '../../test/renderApp'

const maria = makeCustomer({ id: 1, weekday_from: '18:00:00', weekday_to: '21:00:00', weekend_from: null, weekend_to: null })
const juan = makeCustomer({
  id: 2,
  name: 'Juan Soto',
  phone: '+56987654321',
  address: 'Los Aromos 45',
  commune: 'PLC',
  weekday_from: null,
  weekday_to: null,
  weekend_from: '10:00:00',
  weekend_to: '13:00:00',
})
const sur = makeProduct({ id: 1, label: 'Pellet Sur 15 kg', unit_price: 4500 })
const norte = makeProduct({ id: 2, brand: 'Pellet Norte', label: 'Pellet Norte 18 kg', weight_kg: 18, unit_price: 5200 })

function searchCustomers({ url }: FakeRequest) {
  const q = (url.searchParams.get('q') ?? '').toLowerCase()
  return [maria, juan].filter((customer) => customer.name.toLowerCase().includes(q))
}

function backendFor(routes: FakeRoutes = {}, fee = 2000) {
  return mockBackend('authenticated', {
    'GET /api/products/': () => [sur, norte],
    'GET /api/settings/delivery-fee/': () => ({ delivery_fee: fee }),
    'GET /api/customers/': searchCustomers,
    'GET /api/customers/1/': () => maria,
    ...routes,
  })
}

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && request.url.startsWith('/api/'))

type User = ReturnType<typeof renderApp>['user']

async function chooseCustomer(user: User, name: string) {
  await user.type(await screen.findByRole('searchbox', { name: 'Cliente' }), name.split(' ')[0])
  const results = await screen.findByRole('list', { name: 'Clientes encontrados' })
  await user.click(within(results).getByRole('button', { name: new RegExp(name) }))
}

const line = (index: number) => screen.getByRole('listitem', { name: `Producto ${index}` })
/** Valor de una fila del resumen de montos (Subtotal, Despacho, Ajuste, Total). */
function amount(label: string) {
  const summary = document.querySelector<HTMLElement>('dl[aria-label="Resumen de montos"]')!
  return within(summary).getByText(label, { selector: 'dt' }).nextElementSibling?.textContent
}

describe('nuevo pedido', () => {
  it('el despacho parte con el cargo guardado y el total se calcula en vivo', async () => {
    const backend = backendFor(
      { 'POST /api/orders/': ({ body }) => [201, makeOrder({ id: 130, ...(body as object), customer: makeOrder().customer })] },
      2500,
    )
    const { user } = renderApp('/pedidos/nuevo')
    await chooseCustomer(user, 'María José Pérez')

    expect(screen.getByRole('textbox', { name: 'Despacho ($)' })).toHaveValue('2500')
    // Solo se ofrecen productos activos.
    expect(backend.requests.map((request) => request.url)).toContain('/api/products/?active=1')
    await user.selectOptions(within(line(1)).getByRole('combobox', { name: 'Producto' }), 'Pellet Sur 15 kg · $4.500')
    await user.type(within(line(1)).getByRole('textbox', { name: 'Bolsas' }), '10')

    expect(within(line(1)).getByText('$45.000')).toBeInTheDocument()
    expect(amount('Subtotal')).toBe('$45.000')
    expect(amount('Total')).toBe('$47.500')

    await user.click(screen.getByRole('button', { name: 'Agregar producto' }))
    const second = within(line(2)).getByRole('combobox', { name: 'Producto' })
    expect(second).toHaveFocus()
    // El producto ya elegido no se ofrece de nuevo.
    expect(within(second).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Elige un producto',
      'Pellet Norte 18 kg · $5.200',
    ])
    await user.selectOptions(second, 'Pellet Norte 18 kg · $5.200')
    await user.type(within(line(2)).getByRole('textbox', { name: 'Bolsas' }), '2')
    await user.type(screen.getByRole('textbox', { name: 'Ajuste ($)' }), '-3.000')

    expect(amount('Subtotal')).toBe('$55.400')
    expect(amount('Ajuste')).toBe('-$3.000')
    expect(amount('Total')).toBe('$54.900')
    expect(screen.getByRole('button', { name: 'Agregar producto' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Registrar pedido' }))

    expect(await screen.findByText('Pedido #130 registrado para María José Pérez.')).toBeInTheDocument()
    expect(currentPath()).toBe('/pedidos/130')
    expect(writes(backend)[0].body).toEqual({
      customer: 1,
      lines: [
        { product: 1, quantity: 10 },
        { product: 2, quantity: 2 },
      ],
      address: 'Av. Alemania 0123',
      commune: 'TEMUCO',
      delivery_date: null,
      window_from: null,
      window_to: null,
      delivery_fee: 2500,
      adjustment: -3000,
    })
  })

  it('copia la dirección y la comuna del cliente, que se pueden cambiar', async () => {
    backendFor()
    const { user } = renderApp('/pedidos/nuevo')
    await chooseCustomer(user, 'Juan Soto')

    expect(screen.getByRole('button', { name: 'Cambiar cliente' })).toHaveFocus()
    expect(screen.getByRole('textbox', { name: 'Dirección' })).toHaveValue('Los Aromos 45')
    expect(screen.getByRole('radio', { name: 'Padre Las Casas' })).toBeChecked()
    await user.click(screen.getByRole('radio', { name: 'Temuco' }))
    expect(screen.getByRole('radio', { name: 'Temuco' })).toBeChecked()
  })

  it('sugiere la franja habitual según el tipo de día de la fecha', async () => {
    backendFor()
    const { user } = renderApp('/pedidos/nuevo')
    await chooseCustomer(user, 'María José Pérez')
    const date = screen.getByLabelText('Fecha de entrega')
    const windowGroup = screen.getByRole('group', { name: /Franja de entrega/ })

    await user.type(date, '2026-12-17') // jueves
    expect(within(windowGroup).getByLabelText('Desde')).toHaveValue('18:00')
    expect(within(windowGroup).getByLabelText('Hasta')).toHaveValue('21:00')
    expect(windowGroup).toHaveAccessibleDescription(
      'Sugerida según el horario habitual de María José Pérez (días laborales). Puedes cambiarla.',
    )

    await user.clear(date)
    await user.type(date, '2026-12-19') // sábado: no tiene horario de fin de semana
    expect(within(windowGroup).getByLabelText('Desde')).toHaveValue('')
    expect(windowGroup).toHaveAccessibleDescription('María José Pérez no tiene un horario habitual para fin de semana.')
  })

  it('no reemplaza una franja que la persona escribió', async () => {
    backendFor()
    const { user } = renderApp('/pedidos/nuevo')
    await chooseCustomer(user, 'María José Pérez')
    const windowGroup = screen.getByRole('group', { name: /Franja de entrega/ })
    await user.type(within(windowGroup).getByLabelText('Desde'), '09:00')
    await user.type(within(windowGroup).getByLabelText('Hasta'), '11:00')

    await user.type(screen.getByLabelText('Fecha de entrega'), '2026-12-17')

    expect(within(windowGroup).getByLabelText('Desde')).toHaveValue('09:00')
    expect(within(windowGroup).getByLabelText('Hasta')).toHaveValue('11:00')
  })

  it('llega con el cliente elegido desde su ficha', async () => {
    backendFor()
    renderApp('/pedidos/nuevo?cliente=1')

    expect(await screen.findByRole('button', { name: 'Cambiar cliente' })).toBeInTheDocument()
    expect(screen.getByText('María José Pérez')).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Dirección' })).toHaveValue('Av. Alemania 0123')
  })

  it('sin datos, no envía y lista los errores en orden', async () => {
    const backend = backendFor()
    const { user } = renderApp('/pedidos/nuevo')

    await user.click(await screen.findByRole('button', { name: 'Registrar pedido' }))

    const summary = screen.getByRole('alert', { name: /Revisa estos/ })
    await waitFor(() => expect(summary).toHaveFocus())
    expect(within(summary).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Elige un cliente.',
      'Ingresa la dirección de entrega.',
      'Elige la comuna.',
      'Elige un producto.',
      'Ingresa la cantidad de bolsas.',
    ])
    expect(writes(backend)).toEqual([])
  })

  it('rechaza un ajuste que deja el total negativo', async () => {
    backendFor()
    const { user } = renderApp('/pedidos/nuevo')
    await chooseCustomer(user, 'María José Pérez')
    await user.selectOptions(within(line(1)).getByRole('combobox'), '1')
    await user.type(within(line(1)).getByRole('textbox', { name: 'Bolsas' }), '1')
    const adjustment = screen.getByRole('textbox', { name: 'Ajuste ($)' })

    await user.type(adjustment, '-10000')
    await user.tab()

    expect(adjustment).toHaveAccessibleDescription(/El total no puede ser negativo: revisa el ajuste/)
  })

  it('muestra los errores del backend en sus campos', async () => {
    backendFor({
      'POST /api/orders/': () => [
        400,
        {
          lines: { '0': { product: ['El producto Pellet Sur 15 kg está desactivado.'] } },
          window_to: ['La franja no es válida: la hora de inicio debe ser anterior a la de término.'],
        },
      ],
    })
    const { user } = renderApp('/pedidos/nuevo')
    await chooseCustomer(user, 'María José Pérez')
    await user.selectOptions(within(line(1)).getByRole('combobox'), '1')
    await user.type(within(line(1)).getByRole('textbox', { name: 'Bolsas' }), '10')

    await user.click(screen.getByRole('button', { name: 'Registrar pedido' }))

    const summary = await screen.findByRole('alert', { name: 'Revisa estos 2 datos' })
    expect(within(summary).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'La franja no es válida: la hora de inicio debe ser anterior a la de término.',
      'El producto Pellet Sur 15 kg está desactivado.',
    ])
    expect(within(line(1)).getByRole('combobox')).toHaveAccessibleDescription('El producto Pellet Sur 15 kg está desactivado.')
    expect(screen.getByRole('button', { name: 'Registrar pedido' })).toBeEnabled()
  })

  it('con el catálogo vacío lleva a Inventario', async () => {
    backendFor({ 'GET /api/products/': () => [] })
    renderApp('/pedidos/nuevo')

    expect(await screen.findByRole('heading', { name: 'No hay productos en el catálogo' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a Inventario' })).toHaveAttribute('href', '/inventario')
  })
})

describe('editar pedido', () => {
  it('pendiente: edita todo salvo el cliente y conserva el precio guardado', async () => {
    const order = makeOrder({
      id: 124,
      lines: [{ id: 1, product: 1, product_label: 'Pellet Sur 15 kg', quantity: 10, unit_price: 4000, line_total: 40000 }],
    })
    const backend = backendFor({
      'GET /api/orders/124/': () => order,
      'PATCH /api/orders/124/': () => order,
    })
    const { user } = renderApp('/pedidos/124/editar')

    const quantity = within(await screen.findByRole('listitem', { name: 'Producto 1' })).getByRole('textbox', { name: 'Bolsas' })
    expect(screen.queryByRole('button', { name: 'Cambiar cliente' })).not.toBeInTheDocument()
    expect(screen.getByText('María José Pérez')).toBeInTheDocument()
    await user.clear(quantity)
    await user.type(quantity, '12')
    expect(amount('Subtotal')).toBe('$48.000') // 12 × $4.000, no el precio actual de $4.500

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('Se guardaron los cambios del pedido #124.')).toBeInTheDocument()
    expect(writes(backend)[0].body).toEqual({
      lines: [{ product: 1, quantity: 12 }],
      address: 'Av. Alemania 0123',
      commune: 'TEMUCO',
      delivery_date: '2026-12-17',
      window_from: '18:00',
      window_to: '21:00',
      delivery_fee: 2000,
      adjustment: 0,
    })
  })

  it('reprogramado: solo se pueden cambiar la fecha y la franja', async () => {
    const order = makeOrder({ id: 124, status: 'RESCHEDULED', editable_fields: ['delivery_date', 'window_from', 'window_to'] })
    const backend = backendFor({ 'GET /api/orders/124/': () => order, 'PATCH /api/orders/124/': () => order })
    const { user } = renderApp('/pedidos/124/editar')

    expect(await screen.findByText(/solo se pueden cambiar la fecha y la franja/)).toBeInTheDocument()
    expect(screen.getByLabelText('Fecha de entrega')).toBeEnabled()
    expect(screen.getByRole('textbox', { name: 'Dirección' })).toBeDisabled()
    expect(screen.getByRole('radio', { name: 'Temuco' })).toBeDisabled()
    expect(within(line(1)).getByRole('combobox')).toBeDisabled()
    expect(screen.getByRole('textbox', { name: 'Ajuste ($)' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Agregar producto' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await screen.findByText('Se guardaron los cambios del pedido #124.')
    expect(Object.keys(writes(backend)[0].body as object)).toEqual(['delivery_date', 'window_from', 'window_to'])
  })

  it('en reparto: solo agrega bolsas, sin reducir ni quitar lo existente', async () => {
    const order = makeOrder({ id: 124, status: 'OUT_FOR_DELIVERY', editable_fields: ['add_bags'] })
    backendFor({ 'GET /api/orders/124/': () => order })
    const { user } = renderApp('/pedidos/124/editar')

    const first = await screen.findByRole('listitem', { name: 'Producto 1' })
    expect(within(first).getByRole('combobox')).toBeDisabled()
    expect(within(first).queryByRole('button', { name: 'Quitar producto 1' })).not.toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Dirección' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Agregar producto' })).toBeEnabled()

    const quantity = within(first).getByRole('textbox', { name: 'Bolsas' })
    await user.clear(quantity)
    await user.type(quantity, '8')
    await user.tab()
    expect(quantity).toHaveAccessibleDescription('En reparto no se puede reducir: el mínimo es 10.')
  })

  it('un rechazo general del backend se muestra en el resumen, sin enlace', async () => {
    const order = makeOrder({ id: 124 })
    backendFor({
      'GET /api/orders/124/': () => order,
      'PATCH /api/orders/124/': () => [409, { detail: 'El pedido está Entregado y ya no se puede modificar.', code: 'not_editable' }],
    })
    const { user } = renderApp('/pedidos/124/editar')

    await user.click(await screen.findByRole('button', { name: 'Guardar cambios' }))

    const summary = await screen.findByRole('alert', { name: 'Revisa este dato' })
    expect(summary).toHaveTextContent('El pedido está Entregado y ya no se puede modificar.')
    expect(within(summary).queryByRole('link')).not.toBeInTheDocument()
    await waitFor(() => expect(summary).toHaveFocus())
  })

  it('un pedido finalizado ya no se edita', async () => {
    backendFor({ 'GET /api/orders/124/': () => makeOrder({ id: 124, status: 'FINALIZED', editable_fields: [] }) })
    renderApp('/pedidos/124/editar')

    expect(await screen.findByText('El pedido está finalizado y ya no se puede editar.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver al pedido' })).toHaveAttribute('href', '/pedidos/124')
  })

  it('confirmado: si las bolsas nuevas no alcanzan, avisa el faltante y permite guardar igual', async () => {
    const order = makeOrder({ id: 124, status: 'CONFIRMED' })
    const shortage = { product_id: 1, product: 'Pellet Sur 15 kg', requested: 5, available: 3, missing: 2 }
    const backend = backendFor({
      'GET /api/orders/124/': () => order,
      'PATCH /api/orders/124/': ({ body }) =>
        (body as { allow_shortage?: boolean }).allow_shortage
          ? {
              ...order,
              events: [
                ...order.events,
                {
                  id: 9,
                  kind: 'STOCK_SHORTAGE',
                  from_status: null,
                  to_status: null,
                  detail: { action: 'edit', shortages: [shortage] },
                  created_at: '2026-12-11T21:00:00Z',
                },
              ],
            }
          : [
              409,
              {
                detail: 'No hay stock suficiente para guardar el cambio: faltan 2 bolsas de Pellet Sur 15 kg.',
                code: 'insufficient_stock',
                shortages: [shortage],
              },
            ],
    })
    const { user } = renderApp('/pedidos/124/editar')

    const quantity = within(await screen.findByRole('listitem', { name: 'Producto 1' })).getByRole('textbox', { name: 'Bolsas' })
    await user.clear(quantity)
    await user.type(quantity, '15')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    const warning = await screen.findByRole('dialog', { name: 'No hay stock suficiente' })
    expect(warning).toHaveTextContent('Pellet Sur 15 kg: agregas 5 bolsas y hay 3 disponibles. Faltan 2.')
    expect(within(warning).getByRole('button', { name: 'Volver' })).toHaveFocus()
    // El faltante no es un error de un campo.
    expect(screen.queryByRole('alert', { name: /Revisa/ })).not.toBeInTheDocument()
    await user.click(within(warning).getByRole('button', { name: 'Guardar igual' }))

    expect(
      await screen.findByText('Se guardaron los cambios del pedido #124 con stock insuficiente: el historial registra el faltante.'),
    ).toBeInTheDocument()
    expect(currentPath()).toBe('/pedidos/124')
    const [first, second] = writes(backend).map((request) => request.body as Record<string, unknown>)
    expect(first.allow_shortage).toBeUndefined()
    expect(second).toEqual({ ...first, allow_shortage: true })
  })

  it('volver del aviso de stock deja el formulario para seguir editando', async () => {
    const order = makeOrder({ id: 124, status: 'OUT_FOR_DELIVERY', editable_fields: ['add_bags'] })
    const shortage = { product_id: 1, product: 'Pellet Sur 15 kg', requested: 1, available: 0, missing: 1 }
    const backend = backendFor({
      'GET /api/orders/124/': () => order,
      'PATCH /api/orders/124/': () => [409, { detail: 'Falta 1 bolsa.', code: 'insufficient_stock', shortages: [shortage] }],
    })
    const { user } = renderApp('/pedidos/124/editar')

    const quantity = within(await screen.findByRole('listitem', { name: 'Producto 1' })).getByRole('textbox', { name: 'Bolsas' })
    await user.clear(quantity)
    await user.type(quantity, '11')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    const warning = await screen.findByRole('dialog', { name: 'No hay stock suficiente' })
    expect(warning).toHaveTextContent('Pellet Sur 15 kg: agregas 1 bolsa y no hay disponibles. Falta 1.')
    await user.keyboard('{Escape}')

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(currentPath()).toBe('/pedidos/124/editar')
    expect(screen.getByRole('button', { name: 'Guardar cambios' })).toBeEnabled()
    expect(writes(backend)).toHaveLength(1)
  })
})
