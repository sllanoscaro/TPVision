import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { currentPath, mockBackend, renderApp } from '../test/renderApp'

describe('pantalla de ingreso', () => {
  it('ofrece un único botón "Continuar con Google"', async () => {
    mockBackend('anonymous')
    renderApp('/ingreso')

    expect(await screen.findByRole('heading', { level: 1, name: 'TPVision' })).toBeInTheDocument()
    expect(screen.getAllByRole('button')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Continuar con Google' })).toBeEnabled()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('al continuar, envía el formulario de allauth hacia Google y deshabilita el botón', async () => {
    mockBackend('anonymous')
    document.cookie = 'csrftoken=token-de-prueba'
    let submitted: HTMLFormElement | undefined
    vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(function (this: HTMLFormElement) {
      submitted = this
    })
    const { user } = renderApp('/ingreso')

    await user.click(await screen.findByRole('button', { name: 'Continuar con Google' }))

    expect(submitted).toBeDefined()
    expect(submitted!.method).toBe('post')
    expect(new URL(submitted!.action).pathname).toBe('/_allauth/browser/v1/auth/provider/redirect')
    expect(Object.fromEntries(new FormData(submitted!))).toEqual({
      provider: 'google',
      process: 'login',
      callback_url: '/ingreso',
      csrfmiddlewaretoken: 'token-de-prueba',
    })
    expect(screen.getByRole('button', { name: 'Redirigiendo a Google…' })).toBeDisabled()
  })

  it('informa cuando la cuenta de Google no está autorizada y permite reintentar', async () => {
    mockBackend('anonymous')
    renderApp('/ingreso?error=not_allowed&error_process=login')

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Esta cuenta de Google no tiene acceso')
    const button = screen.getByRole('button', { name: 'Continuar con Google' })
    expect(button).toBeEnabled()
    expect(button).toHaveAccessibleDescription(/no tiene acceso/)
  })

  it('informa que no se inició la sesión cuando se cancela la autorización', async () => {
    mockBackend('anonymous')
    renderApp('/ingreso?error=cancelled&error_process=login')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Cancelaste el ingreso con Google. No se inició la sesión.',
    )
    expect(screen.getByRole('button', { name: 'Continuar con Google' })).toBeEnabled()
  })

  it('muestra un mensaje genérico ante otros fallos del flujo con Google', async () => {
    mockBackend('anonymous')
    renderApp('/ingreso?error=unknown&error_process=login')

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo iniciar la sesión con Google')
  })

  it('informa si el correo de Google no está verificado', async () => {
    mockBackend('anonymous')
    renderApp('/ingreso?error=email_not_verified')

    expect(await screen.findByRole('alert')).toHaveTextContent('no está verificado')
  })

  it('con una sesión activa, pasa directo a Inicio (retorno exitoso desde Google)', async () => {
    mockBackend('authenticated')
    renderApp('/ingreso')

    const main = await screen.findByRole('main')
    expect(within(main).getByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument()
    expect(currentPath()).toBe('/')
  })
})
