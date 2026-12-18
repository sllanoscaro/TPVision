import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeCustomer } from '../../test/fixtures'
import { mockBackend, renderApp } from '../../test/renderApp'

const writes = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.method !== 'GET' && request.url.startsWith('/api/customers/'))

const PREVIEW = {
  formatted_address: 'Los Aromos 45, Padre Las Casas, Araucanía',
  latitude: '-38.766900',
  longitude: '-72.597300',
  maps_url: 'https://www.google.com/maps/search/?api=1&query=-38.766900%2C-72.597300',
  location_token: 'firmado',
}

describe('ubicación en el formulario de clientes', () => {
  const maria = makeCustomer({ id: 1 })
  const routes = (extra = {}) => ({
    'GET /api/customers/1/': () => maria,
    'GET /api/orders/': () => [],
    'PATCH /api/customers/1/': ({ body }: { body: unknown }) => ({ ...maria, ...(body as object) }),
    'GET /api/customers/': () => [maria],
    'POST /api/geo/preview/': () => PREVIEW,
    ...extra,
  })

  it('cambiar solo el celular no pide ubicar la dirección y conserva la ubicación', async () => {
    const backend = mockBackend('authenticated', routes())
    const { user } = renderApp('/clientes/1')
    const phone = await screen.findByRole('textbox', { name: 'Celular' })

    await user.clear(phone)
    await user.type(phone, '9 1111 2222')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('Se guardaron los cambios de María José Pérez.')).toBeInTheDocument()
    const body = writes(backend)[0].body as Record<string, unknown>
    expect(body.phone).toBe('9 1111 2222')
    expect(body).not.toHaveProperty('location_token')
    expect(body).not.toHaveProperty('location_pending')
    expect(backend.requests.some((request) => request.url.includes('/api/geo/'))).toBe(false)
  })

  it('cambiar la dirección exige confirmar la ubicación antes de guardar', async () => {
    const backend = mockBackend('authenticated', routes())
    const { user } = renderApp('/clientes/1')
    const address = await screen.findByRole('textbox', { name: 'Dirección' })

    await user.clear(address)
    await user.type(address, 'Los Aromos 45')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    const summary = screen.getByRole('alert', { name: 'Revisa este dato' })
    await waitFor(() => expect(summary).toHaveFocus())
    const link = within(summary).getByRole('link', {
      name: 'Previsualiza y confirma la ubicación, o guárdala con ubicación pendiente.',
    })
    expect(link).toHaveAttribute('href', '#customer-location')
    expect(writes(backend)).toEqual([])

    await user.click(link)
    expect(screen.getByRole('button', { name: 'Previsualizar ubicación' })).toHaveFocus()
  })

  it('cambiar solo la comuna también exige confirmar', async () => {
    mockBackend('authenticated', routes())
    const { user } = renderApp('/clientes/1')

    await user.click(await screen.findByRole('radio', { name: 'Padre Las Casas' }))
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(screen.getByRole('alert', { name: 'Revisa este dato' })).toBeInTheDocument()
  })

  it('puede guardar con ubicación pendiente si Google no la encuentra', async () => {
    const backend = mockBackend(
      'authenticated',
      routes({ 'POST /api/geo/preview/': () => [422, { code: 'NOT_FOUND', detail: 'No pudimos ubicar esta dirección.' }] }),
    )
    const { user } = renderApp('/clientes/1')
    const address = await screen.findByRole('textbox', { name: 'Dirección' })
    await user.clear(address)
    await user.type(address, 'Parcela 7')

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
    await user.click(await screen.findByRole('button', { name: 'Guardar con ubicación pendiente' }))
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    await screen.findByText('Se guardaron los cambios de María José Pérez.')
    expect(writes(backend)[0].body).toMatchObject({ address: 'Parcela 7', location_pending: true })
  })

  it('el error de ubicación del servidor se muestra en la previsualización', async () => {
    mockBackend(
      'authenticated',
      routes({
        'PATCH /api/customers/1/': () => [400, { location_token: ['La ubicación confirmada venció.'] }],
      }),
    )
    const { user } = renderApp('/clientes/1')
    const address = await screen.findByRole('textbox', { name: 'Dirección' })
    await user.clear(address)
    await user.type(address, 'Los Aromos 45')
    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
    await user.click(await screen.findByRole('button', { name: 'Confirmar ubicación' }))

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    const summary = await screen.findByRole('alert', { name: 'Revisa este dato' })
    expect(within(summary).getByRole('link', { name: 'La ubicación confirmada venció.' })).toHaveAttribute(
      'href',
      '#customer-location',
    )
  })

  it('la ficha de un cliente ubicado ofrece Ver en Google Maps', async () => {
    mockBackend('authenticated', routes())
    renderApp('/clientes/1')

    const link = await screen.findByRole('link', { name: 'Ver en Google Maps (abre Google Maps)' })
    expect(link).toHaveAttribute('href', 'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123')
    expect(screen.getByText('Ubicación confirmada: Av. Alemania 0123, Temuco, Araucanía')).toBeInTheDocument()
  })

  it('la ficha de un cliente sin ubicar lo marca y no ofrece el enlace', async () => {
    const pending = makeCustomer({
      id: 1,
      latitude: null,
      longitude: null,
      formatted_address: null,
      location_status: 'PENDING',
    })
    mockBackend('authenticated', routes({ 'GET /api/customers/1/': () => pending }))
    renderApp('/clientes/1')

    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Ubicación pendiente'))
    expect(screen.queryByRole('link', { name: /Ver en Google Maps/ })).not.toBeInTheDocument()
  })
})

describe('clientes con ubicación pendiente en la lista', () => {
  const ana = makeCustomer({ id: 2, name: 'Ana Muñoz', location_status: 'PENDING', latitude: null, longitude: null })
  const maria = makeCustomer({ id: 1 })

  it('marca a los clientes sin ubicación', async () => {
    mockBackend('authenticated', { 'GET /api/customers/': () => [ana, maria] })
    renderApp('/clientes')

    const anaRow = (await screen.findByRole('link', { name: /Ana Muñoz/ })).closest('li')
    const mariaRow = screen.getByRole('link', { name: /María José Pérez/ }).closest('li')
    expect(anaRow).toHaveTextContent('Ubicación pendiente')
    expect(mariaRow).not.toHaveTextContent('Ubicación pendiente')
  })

  it('filtra solo los clientes con ubicación pendiente, con acceso a corregirlos', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/customers/': ({ url }) => (url.searchParams.get('location') === 'pending' ? [ana] : [ana, maria]),
    })
    const { user } = renderApp('/clientes')
    await screen.findByText('2 clientes')

    await user.click(screen.getByRole('checkbox', { name: 'Solo con ubicación pendiente' }))

    expect(await screen.findByText('1 cliente')).toBeInTheDocument()
    expect(backend.requests.at(-1)?.url).toBe('/api/customers/?location=pending')
    expect(screen.getByRole('link', { name: /Ana Muñoz/ })).toHaveAttribute('href', '/clientes/2')
  })

  it('sin clientes pendientes lo indica', async () => {
    mockBackend('authenticated', { 'GET /api/customers/': () => [] })
    renderApp('/clientes?ubicacion=pendiente')

    expect(await screen.findByRole('heading', { name: 'Todos los clientes están ubicados' })).toBeInTheDocument()
  })
})
