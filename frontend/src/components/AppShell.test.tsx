import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { currentPath, mockBackend, renderApp } from '../test/renderApp'

/** En el DOM están ambas barras; el CSS muestra una u otra según el ancho. */
function navs() {
  const [top, bottom] = screen.getAllByRole('navigation', { name: 'Secciones' })
  return { top, bottom }
}

const linkNames = (nav: HTMLElement) => within(nav).getAllByRole('link').map((link) => link.textContent)

describe('estructura y navegación', () => {
  it('la barra superior tiene las seis secciones y la inferior cinco, sin Proyección', async () => {
    mockBackend('authenticated')
    renderApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Inicio' })

    const { top, bottom } = navs()
    expect(linkNames(top)).toEqual(['Inicio', 'Pedidos', 'Clientes', 'Inventario', 'Rutas', 'Proyección'])
    expect(linkNames(bottom)).toEqual(['Inicio', 'Pedidos', 'Clientes', 'Inventario', 'Rutas'])
  })

  it('"Cerrar sesión" está fuera de la navegación de secciones', async () => {
    mockBackend('authenticated')
    renderApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Inicio' })

    const logout = screen.getByRole('button', { name: 'Cerrar sesión' })
    const { top, bottom } = navs()
    expect(top).not.toContainElement(logout)
    expect(bottom).not.toContainElement(logout)
    expect(screen.getByRole('banner')).toContainElement(logout)
  })

  it.each([
    ['Pedidos', '/pedidos'],
    ['Clientes', '/clientes'],
    ['Inventario', '/inventario'],
    ['Rutas', '/rutas'],
    ['Proyección', '/proyeccion'],
  ])('al elegir %s muestra la sección, la marca como actual y cambia la dirección', async (name, path) => {
    mockBackend('authenticated')
    const { user } = renderApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Inicio' })

    await user.click(within(navs().top).getByRole('link', { name }))

    const heading = await screen.findByRole('heading', { level: 1, name })
    expect(currentPath()).toBe(path)
    expect(within(navs().top).getByRole('link', { name })).toHaveAttribute('aria-current', 'page')
    expect(within(navs().top).getByRole('link', { name: 'Inicio' })).not.toHaveAttribute('aria-current')
    // El foco pasa al título de la nueva pantalla (lectores de pantalla).
    expect(heading).toHaveFocus()
  })

  it('cada sección tiene su propia dirección', async () => {
    mockBackend('authenticated')
    renderApp('/proyeccion')

    expect(await screen.findByRole('heading', { level: 1, name: 'Proyección' })).toBeInTheDocument()
    expect(within(navs().top).getByRole('link', { name: 'Proyección' })).toHaveAttribute('aria-current', 'page')
  })

  it('una sección no implementada indica que estará disponible próximamente', async () => {
    mockBackend('authenticated')
    const { user } = renderApp('/inventario')

    expect(await screen.findByText('Esta sección estará disponible próximamente.')).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Volver a Inicio' }))
    expect(currentPath()).toBe('/')
  })

  it('Proyección se puede abrir desde Inicio (acceso en teléfono)', async () => {
    mockBackend('authenticated')
    const { user } = renderApp('/')
    const main = await screen.findByRole('main')

    await user.click(within(main).getByRole('link', { name: /Proyección/ }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Proyección' })).toBeInTheDocument()
    expect(currentPath()).toBe('/proyeccion')
  })

  it('una dirección inexistente informa que la página no existe y ofrece volver a Inicio', async () => {
    mockBackend('authenticated')
    const { user } = renderApp('/no-existe')

    expect(await screen.findByRole('heading', { level: 1, name: 'Página no encontrada' })).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Volver a Inicio' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument()
    expect(currentPath()).toBe('/')
  })

  it('ofrece un enlace para saltar al contenido principal', async () => {
    mockBackend('authenticated')
    renderApp('/')
    const main = await screen.findByRole('main')

    expect(screen.getByRole('link', { name: 'Saltar al contenido' })).toHaveAttribute('href', `#${main.id}`)
  })
})
