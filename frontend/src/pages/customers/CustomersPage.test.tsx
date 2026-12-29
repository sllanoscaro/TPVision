import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeCustomer } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'
import type { FakeRequest } from '../../test/renderApp'

const maria = makeCustomer({ id: 1, name: 'María José Pérez', phone: '+56912345678' })
const juan = makeCustomer({ id: 2, name: 'Juan Soto', phone: '+56987654321', commune: 'PLC' })
const ana = makeCustomer({ id: 3, name: 'Ana Rojas', phone: '+56911112222', is_active: false })

/** Simula la búsqueda del backend: por nombre (sin tildes) o por dígitos del celular. */
function searchCustomers({ url }: FakeRequest) {
  const q = (url.searchParams.get('q') ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
  const digits = q.replace(/\D/g, '')
  const all = url.searchParams.get('include_inactive') === '1' ? [maria, juan, ana] : [maria, juan]
  return all.filter((customer) => {
    const name = customer.name.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
    return !q || name.includes(q) || (digits.length > 0 && !/[a-z]/.test(q) && customer.phone.includes(digits.slice(-8)))
  })
}

const customerRequests = (backend: ReturnType<typeof mockBackend>) =>
  backend.requests.filter((request) => request.url.startsWith('/api/customers/'))

describe('lista de clientes', () => {
  it('muestra los clientes activos y la opción de registrar uno nuevo', async () => {
    mockBackend('authenticated', { 'GET /api/customers/': searchCustomers })
    const { user } = renderApp('/clientes')

    const list = await screen.findByRole('list', { name: 'Clientes' })
    expect(within(list).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'María José Pérez+56 9 1234 5678Temuco',
      'Juan Soto+56 9 8765 4321Padre Las Casas',
    ])
    expect(screen.getByText('2 clientes')).toHaveAttribute('role', 'status')

    await user.click(screen.getByRole('link', { name: 'Registrar cliente' }))
    expect(currentPath()).toBe('/clientes/nuevo')
  })

  it('busca por nombre sin tildes tras una breve espera, con una sola consulta', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/customers/': searchCustomers })
    const { user } = renderApp('/clientes')
    await screen.findByRole('list', { name: 'Clientes' })

    await user.type(screen.getByRole('searchbox', { name: 'Buscar por nombre o celular' }), 'jose')

    await waitFor(() => expect(within(screen.getByRole('list', { name: 'Clientes' })).getAllByRole('link')).toHaveLength(1))
    expect(screen.getByRole('link', { name: /María José Pérez/ })).toBeInTheDocument()
    expect(customerRequests(backend).map((request) => request.url)).toEqual(['/api/customers/', '/api/customers/?q=jose'])
    expect(currentPath()).toBe('/clientes?q=jose')
  })

  it('busca por celular escrito en otro formato', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/customers/': searchCustomers })
    const { user } = renderApp('/clientes')
    await screen.findByRole('list', { name: 'Clientes' })

    await user.type(screen.getByRole('searchbox'), '9 8765 4321')

    expect(await screen.findByText('1 cliente')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Juan Soto/ })).toBeInTheDocument()
    expect(customerRequests(backend).at(-1)?.url).toBe('/api/customers/?q=9+8765+4321')
  })

  it('la búsqueda se conserva al volver desde un cliente', async () => {
    mockBackend('authenticated', { 'GET /api/customers/': searchCustomers })
    renderApp('/clientes?q=juan')

    expect(await screen.findByRole('searchbox')).toHaveValue('juan')
    expect(await screen.findByText('1 cliente')).toBeInTheDocument()
  })

  it('puede mostrar los clientes desactivados, marcados como tales', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/customers/': searchCustomers })
    const { user } = renderApp('/clientes')
    await screen.findByRole('list', { name: 'Clientes' })
    expect(screen.queryByText('Ana Rojas')).not.toBeInTheDocument()

    await user.click(screen.getByRole('checkbox', { name: 'Mostrar clientes desactivados' }))

    const card = await screen.findByRole('link', { name: /Ana Rojas/ })
    expect(card).toHaveTextContent('Desactivado')
    expect(customerRequests(backend).at(-1)?.url).toBe('/api/customers/?include_inactive=1')
  })

  it('sin clientes, explica qué hacer', async () => {
    mockBackend('authenticated', { 'GET /api/customers/': () => [] })
    renderApp('/clientes')

    expect(await screen.findByRole('heading', { name: 'Aún no hay clientes' })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Registrar cliente' })).toHaveLength(2)
  })

  it('una búsqueda sin resultados lo indica', async () => {
    mockBackend('authenticated', { 'GET /api/customers/': () => [] })
    renderApp('/clientes?q=zzz')

    expect(await screen.findByRole('heading', { name: 'No hay clientes que coincidan' })).toBeInTheDocument()
  })

  it('si falla la carga, ofrece reintentar', async () => {
    const backend = mockBackend('authenticated', { 'GET /api/customers/': () => [500, {}] })
    const { user } = renderApp('/clientes')

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con el servidor')
    backend.routes['GET /api/customers/'] = searchCustomers
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByRole('list', { name: 'Clientes' })).toBeInTheDocument()
  })
})

describe('avisos de cargamento', () => {
  it('filtra a quienes los aceptan y conserva el filtro en la dirección', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/customers/': ({ url }) => (url.searchParams.get('shipment_notices') === 'granted' ? [juan] : [maria, juan]),
    })
    const { user } = renderApp('/clientes')
    await screen.findByText('2 clientes')

    await user.click(screen.getByRole('checkbox', { name: 'Solo quienes aceptan avisos de cargamento' }))

    expect(await screen.findByText('1 cliente')).toBeInTheDocument()
    expect(currentPath()).toBe('/clientes?avisos=aceptan')
    expect(customerRequests(backend).at(-1)?.url).toBe('/api/customers/?shipment_notices=granted')
    expect(screen.getByRole('link', { name: 'Invitar a recibir avisos' })).toHaveAttribute('href', '/clientes/invitacion')
  })
})
