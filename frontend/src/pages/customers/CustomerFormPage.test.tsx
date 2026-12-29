import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeCustomer, listItem, makeOrder } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && request.url.startsWith('/api/'))

const PREVIEW = {
  formatted_address: 'Av. Alemania 0123, Temuco, Araucanía',
  latitude: '-38.735912',
  longitude: '-72.610123',
  maps_url: 'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123',
  location_token: 'firmado',
}

/** Previsualización de Google simulada. */
const GEO = { 'POST /api/geo/preview/': () => PREVIEW }

async function confirmLocation(user: ReturnType<typeof renderApp>['user']) {
  await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
  await user.click(await screen.findByRole('button', { name: 'Confirmar ubicación' }))
}

async function fillNewCustomer(user: ReturnType<typeof renderApp>['user']) {
  await user.type(await screen.findByRole('textbox', { name: 'Nombre' }), 'María José Pérez')
  await user.type(screen.getByRole('textbox', { name: 'Celular' }), '9 1234 5678')
  await user.type(screen.getByRole('textbox', { name: 'Dirección' }), 'Av. Alemania 0123')
  await user.click(screen.getByRole('radio', { name: 'Temuco' }))
  await confirmLocation(user)
}

describe('registrar cliente', () => {
  it('usa teclado de teléfono, comuna como opciones cerradas y franjas con hora', async () => {
    mockBackend('authenticated')
    renderApp('/clientes/nuevo')

    expect(await screen.findByRole('textbox', { name: 'Celular' })).toHaveAttribute('type', 'tel')
    expect(screen.getAllByRole('radio').map((radio) => radio.closest('label')?.textContent)).toEqual([
      'Temuco',
      'Padre Las Casas',
    ])
    const weekday = screen.getByRole('group', { name: 'Días laborales' })
    expect(within(weekday).getByLabelText('Desde')).toHaveAttribute('type', 'time')
    expect(within(weekday).getByLabelText('Hasta')).toHaveAttribute('type', 'time')
  })

  it('registra el cliente y vuelve a la lista con un mensaje de éxito', async () => {
    const backend = mockBackend('authenticated', {
      ...GEO,
      'POST /api/customers/': ({ body }) => [201, makeCustomer(body as object)],
      'GET /api/customers/': () => [makeCustomer()],
    })
    const { user } = renderApp('/clientes/nuevo')
    await fillNewCustomer(user)
    const weekday = screen.getByRole('group', { name: 'Días laborales' })
    await user.type(within(weekday).getByLabelText('Desde'), '18:00')
    await user.type(within(weekday).getByLabelText('Hasta'), '21:00')

    await user.click(screen.getByRole('button', { name: 'Registrar cliente' }))

    expect(await screen.findByText('María José Pérez quedó registrado.')).toBeInTheDocument()
    expect(currentPath()).toBe('/clientes')
    expect(writes(backend).find((request) => request.url === '/api/customers/')?.body).toEqual({
      location_token: 'firmado',
      name: 'María José Pérez',
      phone: '9 1234 5678',
      address: 'Av. Alemania 0123',
      commune: 'TEMUCO',
      weekday_from: '18:00',
      weekday_to: '21:00',
      weekend_from: null,
      weekend_to: null,
    })
  })

  it('sin datos, no envía: muestra el resumen enfocado y el error bajo cada campo', async () => {
    const backend = mockBackend('authenticated')
    const { user } = renderApp('/clientes/nuevo')

    await user.click(await screen.findByRole('button', { name: 'Registrar cliente' }))

    const summary = screen.getByRole('alert', { name: 'Revisa estos 4 datos' })
    await waitFor(() => expect(summary).toHaveFocus())
    expect(within(summary).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Ingresa el nombre del cliente.',
      'Ingresa el celular del cliente.',
      'Ingresa la dirección de entrega habitual.',
      'Elige la comuna.',
    ])
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveAccessibleDescription('Ingresa el nombre del cliente.')
    expect(writes(backend)).toEqual([])

    await user.click(within(summary).getByRole('link', { name: 'Ingresa el celular del cliente.' }))
    expect(screen.getByRole('textbox', { name: 'Celular' })).toHaveFocus()
  })

  it('valida el celular al salir del campo, no mientras se escribe', async () => {
    mockBackend('authenticated')
    const { user } = renderApp('/clientes/nuevo')
    const phone = await screen.findByRole('textbox', { name: 'Celular' })

    await user.type(phone, '45 212 3456')
    expect(phone).toHaveAttribute('aria-invalid', 'false')

    await user.tab()
    expect(phone).toHaveAttribute('aria-invalid', 'true')
    expect(phone).toHaveAccessibleDescription(/El celular no es válido/)

    await user.clear(phone)
    await user.type(phone, '9 1234 5678')
    expect(phone).toHaveAttribute('aria-invalid', 'false')
  })

  it('rechaza una franja con inicio igual o posterior al término', async () => {
    mockBackend('authenticated')
    const { user } = renderApp('/clientes/nuevo')
    const weekend = await screen.findByRole('group', { name: 'Fin de semana' })

    await user.type(within(weekend).getByLabelText('Desde'), '21:00')
    await user.type(within(weekend).getByLabelText('Hasta'), '18:00')
    await user.tab()

    expect(within(weekend).getByLabelText('Hasta')).toHaveAccessibleDescription(/La franja no es válida/)
  })

  it('muestra los errores del backend en sus campos', async () => {
    mockBackend('authenticated', {
      ...GEO,
      'POST /api/customers/': () => [400, { commune: ['«OSORNO» no es una elección válida.'] }],
    })
    const { user } = renderApp('/clientes/nuevo')
    await fillNewCustomer(user)

    await user.click(screen.getByRole('button', { name: 'Registrar cliente' }))

    expect(await screen.findByText('«OSORNO» no es una elección válida.', { selector: 'p' })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Comuna' })).toHaveAccessibleDescription('«OSORNO» no es una elección válida.')
  })

  it('con un celular ya registrado, enlaza al cliente existente', async () => {
    mockBackend('authenticated', {
      ...GEO,
      'POST /api/customers/': () => [
        400,
        {
          phone: ['Este celular ya está registrado a nombre de Juan Soto.'],
          duplicate_of: { id: 7, name: 'Juan Soto', is_active: true },
        },
      ],
    })
    const { user } = renderApp('/clientes/nuevo')
    await fillNewCustomer(user)

    await user.click(screen.getByRole('button', { name: 'Registrar cliente' }))

    expect(await screen.findByRole('textbox', { name: 'Celular' })).toHaveAccessibleDescription(
      /Este celular ya está registrado a nombre de Juan Soto/,
    )
    expect(screen.getByRole('link', { name: 'Ver la ficha de Juan Soto' })).toHaveAttribute('href', '/clientes/7')
  })

  it('si el celular es de un cliente desactivado, ofrece reactivarlo', async () => {
    const juan = makeCustomer({ id: 7, name: 'Juan Soto', is_active: false })
    const backend = mockBackend('authenticated', {
      ...GEO,
      'POST /api/customers/': () => [
        400,
        {
          phone: ['Este celular ya está registrado a nombre de Juan Soto. Ese cliente está desactivado: puedes reactivarlo.'],
          duplicate_of: { id: 7, name: 'Juan Soto', is_active: false },
        },
      ],
      'PATCH /api/customers/7/': () => ({ ...juan, is_active: true }),
      'GET /api/customers/7/': () => ({ ...juan, is_active: true }),
      'GET /api/orders/': () => [],
    })
    const { user } = renderApp('/clientes/nuevo')
    await fillNewCustomer(user)
    await user.click(screen.getByRole('button', { name: 'Registrar cliente' }))

    await user.click(await screen.findByRole('button', { name: 'Reactivar a Juan Soto' }))

    expect(await screen.findByText('Juan Soto quedó activo de nuevo.')).toBeInTheDocument()
    expect(currentPath()).toBe('/clientes/7')
    expect(writes(backend).at(-1)).toEqual({ url: '/api/customers/7/', method: 'PATCH', body: { is_active: true } })
  })
})

describe('editar cliente', () => {
  const maria = makeCustomer({ id: 1 })

  it('carga los datos, muestra sus pedidos recientes y guarda los cambios', async () => {
    const backend = mockBackend('authenticated', {
      ...GEO,
      'GET /api/customers/1/': () => maria,
      'GET /api/orders/': () => [listItem(makeOrder({ id: 124, status: 'CONFIRMED', total: 47000 }))],
      'PATCH /api/customers/1/': ({ body }) => ({ ...maria, ...(body as object) }),
      'GET /api/customers/': () => [maria],
    })
    const { user } = renderApp('/clientes/1')

    const address = await screen.findByRole('textbox', { name: 'Dirección' })
    expect(screen.getByRole('heading', { level: 1, name: 'María José Pérez' })).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Celular' })).toHaveValue('+56912345678')
    expect(screen.getByRole('radio', { name: 'Temuco' })).toBeChecked()
    expect(await screen.findByRole('link', { name: /Pedido #124/ })).toHaveTextContent('Confirmado')
    expect(backend.requests.map((request) => request.url)).toContain('/api/orders/?customer=1')

    await user.clear(address)
    await user.type(address, 'Los Aromos 45')
    await confirmLocation(user)
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('Se guardaron los cambios de María José Pérez.')).toBeInTheDocument()
    expect(writes(backend).at(-1)?.body).toMatchObject({ address: 'Los Aromos 45', location_token: 'firmado' })
  })

  it('desactivar pide confirmación', async () => {
    const backend = mockBackend('authenticated', {
      ...GEO,
      'GET /api/customers/1/': () => maria,
      'GET /api/orders/': () => [],
      'PATCH /api/customers/1/': () => ({ ...maria, is_active: false }),
    })
    const { user } = renderApp('/clientes/1')

    await user.click(await screen.findByRole('button', { name: 'Desactivar cliente' }))
    const dialog = screen.getByRole('dialog', { name: '¿Desactivar a María José Pérez?' })
    expect(writes(backend)).toEqual([])
    await user.click(within(dialog).getByRole('button', { name: 'Desactivar cliente' }))

    expect(await screen.findByText(/El cliente quedó desactivado/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Desactivado')
    expect(screen.getByRole('button', { name: 'Reactivar cliente' })).toBeInTheDocument()
  })

  it('eliminar un cliente sin pedidos pide confirmación y vuelve a la lista', async () => {
    const backend = mockBackend('authenticated', {
      ...GEO,
      'GET /api/customers/1/': () => maria,
      'GET /api/orders/': () => [],
      'DELETE /api/customers/1/': () => [204, null],
      'GET /api/customers/': () => [],
    })
    const { user } = renderApp('/clientes/1')

    await user.click(await screen.findByRole('button', { name: 'Eliminar cliente' }))
    const dialog = screen.getByRole('dialog', { name: '¿Eliminar a María José Pérez?' })
    expect(within(dialog).getByRole('button', { name: 'No eliminar' })).toHaveFocus()
    await user.click(within(dialog).getByRole('button', { name: 'Eliminar cliente' }))

    expect(await screen.findByText('María José Pérez se eliminó.')).toBeInTheDocument()
    expect(currentPath()).toBe('/clientes')
    expect(writes(backend)).toEqual([{ url: '/api/customers/1/', method: 'DELETE' }])
  })

  it('si el cliente tiene pedidos, no lo elimina y ofrece desactivarlo', async () => {
    const backend = mockBackend('authenticated', {
      ...GEO,
      'GET /api/customers/1/': () => maria,
      'GET /api/orders/': () => [],
      'DELETE /api/customers/1/': () => [409, { detail: 'Este cliente tiene pedidos y no se puede eliminar.', code: 'has_orders' }],
      'PATCH /api/customers/1/': () => ({ ...maria, is_active: false }),
    })
    const { user } = renderApp('/clientes/1')

    await user.click(await screen.findByRole('button', { name: 'Eliminar cliente' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Eliminar cliente' }))

    const offer = await screen.findByRole('dialog', { name: 'Este cliente tiene pedidos' })
    await user.click(within(offer).getByRole('button', { name: 'Desactivar cliente' }))

    expect(await screen.findByText(/El cliente quedó desactivado/)).toBeInTheDocument()
    expect(writes(backend).map((request) => request.method)).toEqual(['DELETE', 'PATCH'])
  })
})

describe('avisos de cargamento', () => {
  const notices = (status: 'UNSET' | 'GRANTED' | 'WITHDRAWN', source: 'ADMIN' | 'WHATSAPP_BUTTON' | '' = '') => ({
    status,
    source,
    changed_at: status === 'UNSET' ? null : '2026-12-20T15:00:00Z',
  })
  const open = (shipment_notices: ReturnType<typeof notices>) => {
    const customer = makeCustomer({ shipment_notices })
    const backend = mockBackend('authenticated', {
      'GET /api/customers/1/': () => customer,
      'PATCH /api/customers/1/': () => customer,
      'GET /api/customers/': () => [customer],
      'GET /api/orders/': () => [],
    })
    return { backend, ...renderApp('/clientes/1') }
  }
  const box = () => screen.findByRole('checkbox', { name: 'Acepta avisos de cargamento' })

  it.each([
    ['sin respuesta', notices('UNSET'), false, /Márcala solo si el cliente te dijo/],
    ['que acepta', notices('GRANTED', 'ADMIN'), true, /Aceptó el 20 dic 2026 desde esta ficha\./],
    ['dado de baja', notices('WITHDRAWN', 'WHATSAPP_BUTTON'), false, /Se dio de baja el 20 dic 2026 desde WhatsApp\. Vuelve a marcarla solo si te lo pidió\./],
  ])('la casilla explica el estado de un cliente %s', async (_, state, checked, text) => {
    open(state)
    const checkbox = await box()
    expect((checkbox as HTMLInputElement).checked).toBe(checked)
    expect(checkbox).toHaveAccessibleDescription(text)
  })

  it('el dato viaja solo si cambió', async () => {
    const { backend, user } = open(notices('UNSET'))
    await box()
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => expect(writes(backend)).toHaveLength(1))
    expect(writes(backend)[0].body).not.toHaveProperty('accepts_shipment_notices')
  })

  it.each([
    ['suscribe', notices('UNSET'), true],
    ['da de baja', notices('GRANTED', 'ADMIN'), false],
  ])('%s al cliente desde la ficha', async (_, state, expected) => {
    const { backend, user } = open(state)
    await user.click(await box())
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => expect(writes(backend)).toHaveLength(1))
    expect(writes(backend)[0].body).toMatchObject({ accepts_shipment_notices: expected })
  })
})
