import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { makeCustomer } from '../../test/fixtures'
import { currentPath, mockBackend, renderApp } from '../../test/renderApp'

const luis = makeCustomer({ id: 7, name: 'Luis Soto', needs_review: true })

function setup() {
  return mockBackend('authenticated', {
    'GET /api/customers/7/': () => luis,
    'PATCH /api/customers/7/': () => ({ ...luis, needs_review: false, updated_at: '2027-01-04T12:00:00Z' }),
    'GET /api/orders/': () => [],
  })
}

const reviewButton = () => screen.findByRole('button', { name: 'Marcar como revisado' })

describe('clientes por revisar', () => {
  it('la lista los marca y permite ver solo esos', async () => {
    const backend = mockBackend('authenticated', {
      'GET /api/customers/': ({ url }) => (url.searchParams.get('review') === 'pending' ? [luis] : [makeCustomer(), luis]),
    })
    const { user } = renderApp('/clientes')
    await screen.findByText('2 clientes')
    expect(screen.getAllByText('Por revisar')).toHaveLength(1)

    await user.click(screen.getByRole('checkbox', { name: 'Solo por revisar' }))
    expect(await screen.findByText('1 cliente')).toBeInTheDocument()
    expect(currentPath()).toBe('/clientes?revision=pendiente')

    backend.routes['GET /api/customers/'] = () => []
    await user.click(screen.getByRole('checkbox', { name: 'Solo con ubicación pendiente' }))
    expect(await screen.findByText('No hay clientes por revisar')).toBeInTheDocument()
  })

  it('marcar como revisado quita la marca y conserva lo que se estaba escribiendo', async () => {
    const backend = setup()
    const { user } = renderApp('/clientes/7')
    const button = await reviewButton()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Por revisar')
    const name = screen.getByRole('textbox', { name: /Nombre/ })
    await user.type(name, ' Díaz')

    await user.click(button)

    const result = await screen.findByText('Luis Soto quedó como revisado.')
    await waitFor(() => expect(result).toHaveFocus())
    expect(screen.getByRole('heading', { level: 1 })).not.toHaveTextContent('Por revisar')
    expect(screen.getByRole('textbox', { name: /Nombre/ })).toHaveValue('Luis Soto Díaz')
    expect(backend.requests.find((request) => request.method === 'PATCH')?.body).toEqual({ needs_review: false })
  })

  it('si falla la conexión lo dice y la marca sigue', async () => {
    const backend = setup()
    const { user } = renderApp('/clientes/7')
    const button = await reviewButton()
    backend.me = 'down'
    await user.click(button)

    expect(await screen.findByText(/No se pudo conectar con el servidor/)).toBeVisible()
    expect(await reviewButton()).toBeEnabled()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Por revisar')
  })

  it('un cliente registrado por el administrador no muestra el aviso', async () => {
    setup().routes['GET /api/customers/7/'] = () => makeCustomer({ id: 7 })
    renderApp('/clientes/7')
    await screen.findByRole('textbox', { name: /Nombre/ })
    expect(screen.queryByRole('button', { name: 'Marcar como revisado' })).not.toBeInTheDocument()
  })
})
