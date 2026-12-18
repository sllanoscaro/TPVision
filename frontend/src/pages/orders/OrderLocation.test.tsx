import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeCustomer, makeOrder, makeProduct } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRoutes } from '../../test/renderApp'

const UNLOCATED = { latitude: null, longitude: null, formatted_address: null, location_status: 'PENDING' as const }

const maria = makeCustomer({ id: 1 })
const ana = makeCustomer({ id: 3, name: 'Ana Muñoz', address: 'Parcela 7', ...UNLOCATED })
const sur = makeProduct({ id: 1, label: 'Pellet Sur 15 kg', unit_price: 4500 })

const PREVIEW = {
  formatted_address: 'Los Aromos 45, Padre Las Casas, Araucanía',
  latitude: '-38.766900',
  longitude: '-72.597300',
  maps_url: 'https://www.google.com/maps/search/?api=1&query=-38.766900%2C-72.597300',
  location_token: 'firmado',
}

function backendFor(routes: FakeRoutes = {}) {
  return mockBackend('authenticated', {
    'GET /api/products/': () => [sur],
    'GET /api/settings/delivery-fee/': () => ({ delivery_fee: 2000 }),
    'GET /api/customers/1/': () => maria,
    'GET /api/customers/3/': () => ana,
    'POST /api/geo/preview/': () => PREVIEW,
    'POST /api/orders/': () => [201, makeOrder({ id: 130 })],
    ...routes,
  })
}

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && request.url.startsWith('/api/orders/'))

type User = ReturnType<typeof renderApp>['user']

async function fillLine(user: User) {
  const line = await screen.findByRole('listitem', { name: 'Producto 1' })
  await user.selectOptions(within(line).getByRole('combobox', { name: 'Producto' }), 'Pellet Sur 15 kg · $4.500')
  await user.type(within(line).getByRole('textbox', { name: 'Bolsas' }), '10')
}

async function changeAddress(user: User, text: string) {
  const address = await screen.findByRole('textbox', { name: 'Dirección' })
  await user.clear(address)
  await user.type(address, text)
}

async function confirmLocation(user: User) {
  await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
  await user.click(await screen.findByRole('button', { name: 'Confirmar ubicación' }))
}

const UPDATE_CUSTOMER = 'Actualizar también la dirección habitual del cliente'

describe('ubicación en un pedido nuevo', () => {
  it('copia la ubicación del cliente sin volver a consultar a Google', async () => {
    const backend = backendFor()
    const { user } = renderApp('/pedidos/nuevo?cliente=1')

    expect(await screen.findByText('Ubicación confirmada: Av. Alemania 0123, Temuco, Araucanía')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver en Google Maps (abre Google Maps)' })).toBeInTheDocument()
    await fillLine(user)
    await user.click(screen.getByRole('button', { name: 'Registrar pedido' }))

    await screen.findByText('Pedido #130 registrado para María José Pérez.')
    const body = writes(backend)[0].body as Record<string, unknown>
    expect(body).not.toHaveProperty('location_token')
    expect(body).not.toHaveProperty('location_pending')
    expect(backend.requests.some((request) => request.url.includes('/api/geo/'))).toBe(false)
  })

  it('avisa que el pedido de un cliente sin ubicación no podrá entrar en una ruta', async () => {
    const backend = backendFor({ 'POST /api/orders/': () => [201, makeOrder({ id: 131, ...UNLOCATED })] })
    const { user } = renderApp('/pedidos/nuevo?cliente=3')

    expect(await screen.findByText('Ubicación pendiente: no entrará en una ruta hasta ubicarla.')).toBeInTheDocument()
    await fillLine(user)
    await user.click(screen.getByRole('button', { name: 'Registrar pedido' }))

    await screen.findByText(/Pedido #131 registrado/)
    expect(writes(backend)[0].body).not.toHaveProperty('location_pending')
  })

  it('otra dirección solo para este pedido exige confirmar su ubicación', async () => {
    const backend = backendFor()
    const { user } = renderApp('/pedidos/nuevo?cliente=1')
    await fillLine(user)
    await changeAddress(user, 'Los Aromos 45')

    await user.click(screen.getByRole('button', { name: 'Registrar pedido' }))
    const summary = screen.getByRole('alert', { name: 'Revisa este dato' })
    expect(
      within(summary).getByRole('link', { name: 'Previsualiza y confirma la ubicación, o guárdala con ubicación pendiente.' }),
    ).toHaveAttribute('href', '#order-location')
    expect(writes(backend)).toEqual([])

    await confirmLocation(user)
    // En un pedido nuevo no se ofrece cambiar la dirección habitual.
    expect(screen.queryByRole('checkbox', { name: UPDATE_CUSTOMER })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Registrar pedido' }))

    await screen.findByText(/Pedido #130 registrado/)
    expect(writes(backend)[0].body).toMatchObject({ address: 'Los Aromos 45', location_token: 'firmado' })
    expect(writes(backend)[0].body).not.toHaveProperty('update_customer_address')
  })
})

describe('corregir la dirección de un pedido', () => {
  const order = makeOrder({ id: 124 })
  const editBackend = () =>
    backendFor({
      'GET /api/orders/124/': () => order,
      'PATCH /api/orders/124/': ({ body }) => ({ ...order, ...(body as object) }),
    })

  it('la casilla para el cliente aparece desmarcada al confirmar y por defecto solo cambia el pedido', async () => {
    const backend = editBackend()
    const { user } = renderApp('/pedidos/124/editar')
    await changeAddress(user, 'Los Aromos 45')
    expect(screen.queryByRole('checkbox', { name: UPDATE_CUSTOMER })).not.toBeInTheDocument()

    await confirmLocation(user)
    const checkbox = screen.getByRole('checkbox', { name: UPDATE_CUSTOMER })
    expect(checkbox).not.toBeChecked()
    expect(checkbox).toHaveAccessibleDescription('Sin marcar, solo cambia la dirección de este pedido.')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    await screen.findByText('Se guardaron los cambios del pedido #124.')
    const body = writes(backend)[0].body as Record<string, unknown>
    expect(body).toMatchObject({ address: 'Los Aromos 45', location_token: 'firmado' })
    expect(body).not.toHaveProperty('update_customer_address')
  })

  it('marcando la casilla, el cliente también toma la dirección', async () => {
    const backend = editBackend()
    const { user } = renderApp('/pedidos/124/editar')
    await changeAddress(user, 'Los Aromos 45')
    await confirmLocation(user)

    await user.click(screen.getByRole('checkbox', { name: UPDATE_CUSTOMER }))
    expect(screen.getByRole('checkbox', { name: UPDATE_CUSTOMER })).toHaveAccessibleDescription(
      'María José Pérez quedará con esta dirección y sus próximos pedidos la copiarán. Sus otros pedidos no cambian.',
    )
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    await screen.findByText('Se guardaron los cambios del pedido #124.')
    expect(writes(backend)[0].body).toMatchObject({ location_token: 'firmado', update_customer_address: true })
  })

  it('volver a escribir la dirección descarta la confirmación y la casilla', async () => {
    editBackend()
    const { user } = renderApp('/pedidos/124/editar')
    await changeAddress(user, 'Los Aromos 45')
    await confirmLocation(user)
    await user.click(screen.getByRole('checkbox', { name: UPDATE_CUSTOMER }))

    await user.type(screen.getByRole('textbox', { name: 'Dirección' }), 'A')

    expect(screen.queryByRole('checkbox', { name: UPDATE_CUSTOMER })).not.toBeInTheDocument()
    expect(screen.getByText('Cambiaste la dirección después de confirmarla: vuelve a previsualizarla.')).toBeInTheDocument()
  })

  it('en reparto no se ofrece ubicar la dirección', async () => {
    backendFor({
      'GET /api/orders/124/': () =>
        makeOrder({ id: 124, status: 'OUT_FOR_DELIVERY', editable_fields: ['add_bags'], ...UNLOCATED }),
    })
    renderApp('/pedidos/124/editar')

    expect(await screen.findByRole('textbox', { name: 'Dirección' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Previsualizar ubicación' })).not.toBeInTheDocument()
  })
})

describe('ubicación en el detalle del pedido', () => {
  it('un pedido ubicado ofrece Ver en Google Maps', async () => {
    mockBackend('authenticated', { 'GET /api/orders/124/': () => makeOrder({ id: 124 }) })
    renderApp('/pedidos/124')

    const delivery = await screen.findByRole('region', { name: 'Cliente y entrega' })
    const link = within(delivery).getByRole('link', { name: 'Ver en Google Maps (abre Google Maps)' })
    expect(link).toHaveAttribute('href', 'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123')
    expect(link).toHaveAttribute('target', '_blank')
  })

  it('un pedido confirmado sin ubicación lo indica y lleva a corregir la dirección', async () => {
    const order = makeOrder({ id: 124, status: 'CONFIRMED', ...UNLOCATED })
    backendFor({ 'GET /api/orders/124/': () => order })
    const { user } = renderApp('/pedidos/124')

    const delivery = await screen.findByRole('region', { name: 'Cliente y entrega' })
    expect(
      within(delivery).getByText('Ubicación pendiente: el pedido no entrará en una ruta hasta corregir la dirección.'),
    ).toBeInTheDocument()
    expect(within(delivery).queryByRole('link', { name: /Ver en Google Maps/ })).not.toBeInTheDocument()

    await user.click(within(delivery).getByRole('link', { name: 'Corregir la dirección' }))

    expect(currentPath()).toBe('/pedidos/124/editar')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Previsualizar ubicación' })).toHaveFocus())
  })

  it('si el estado ya no permite cambiar la dirección, solo lo indica', async () => {
    mockBackend('authenticated', {
      'GET /api/orders/124/': () =>
        makeOrder({ id: 124, status: 'OUT_FOR_DELIVERY', editable_fields: ['add_bags'], ...UNLOCATED }),
    })
    renderApp('/pedidos/124')

    const delivery = await screen.findByRole('region', { name: 'Cliente y entrega' })
    expect(within(delivery).getByText(/Ubicación pendiente/)).toBeInTheDocument()
    expect(within(delivery).queryByRole('link', { name: 'Corregir la dirección' })).not.toBeInTheDocument()
  })
})
