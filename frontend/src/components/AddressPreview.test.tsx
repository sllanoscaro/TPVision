import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect, useState } from 'react'
import { describe, expect, it } from 'vitest'
import { mockBackend } from '../test/renderApp'
import type { Commune } from '../lib/customers'
import type { Located } from '../lib/geo'
import { currentDecision, locationInput } from '../lib/locationDecision'
import type { LocationDecision } from '../lib/locationDecision'
import { AddressPreview } from './AddressPreview'

const PREVIEW = {
  formatted_address: 'Av. Alemania 0671, Temuco, Araucanía',
  latitude: '-38.735912',
  longitude: '-72.610123',
  maps_url: 'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123',
  location_token: 'firmado',
}

// Última decisión que vio el arnés; un objeto mutable para no reasignar
// una variable externa durante el render.
const seen: { decision: LocationDecision | null } = { decision: null }

function Harness({
  initialAddress = 'Av. Alemania 0671',
  commune = 'TEMUCO' as Commune | '',
  required = true,
  saved,
  error,
}: {
  initialAddress?: string
  commune?: Commune | ''
  required?: boolean
  saved?: Located
  error?: string
}) {
  const [address, setAddress] = useState(initialAddress)
  const [decision, setDecision] = useState<LocationDecision | null>(null)
  useEffect(() => {
    seen.decision = decision
  }, [decision])
  return (
    <>
      <label htmlFor="address">Dirección</label>
      <input id="address" value={address} onChange={(event) => setAddress(event.target.value)} />
      <AddressPreview
        id="preview"
        addressInputId="address"
        address={address}
        commune={commune}
        decision={decision}
        onDecision={setDecision}
        required={required}
        saved={saved}
        error={error}
      />
    </>
  )
}

function setup(props = {}) {
  seen.decision = null
  const user = userEvent.setup()
  render(<Harness {...props} />)
  return user
}

describe('AddressPreview', () => {
  it('muestra cómo la entendió Google, con el enlace a Google Maps, y la confirma', async () => {
    const backend = mockBackend('authenticated', { 'POST /api/geo/preview/': () => PREVIEW })
    const user = setup()

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    const card = await screen.findByRole('group', { name: 'Google la entendió como:' })
    await waitFor(() => expect(card).toHaveFocus())
    expect(card).toHaveTextContent('Av. Alemania 0671, Temuco, Araucanía')
    const link = screen.getByRole('link', { name: 'Ver en Google Maps (abre Google Maps)' })
    expect(link).toHaveAttribute('href', PREVIEW.maps_url)
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(backend.requests.at(-1)?.body).toEqual({ address: 'Av. Alemania 0671', commune: 'TEMUCO' })

    await user.click(screen.getByRole('button', { name: 'Confirmar ubicación' }))

    expect(screen.getByText(/Ubicación confirmada: Av. Alemania 0671, Temuco/)).toBeInTheDocument()
    expect(seen.decision).toMatchObject({ kind: 'confirmed', address: 'Av. Alemania 0671', commune: 'TEMUCO' })
    expect(locationInput(seen.decision!)).toEqual({ location_token: 'firmado' })
  })

  it('volver a editar no guarda la ubicación y deja el foco en la dirección', async () => {
    mockBackend('authenticated', { 'POST /api/geo/preview/': () => PREVIEW })
    const user = setup()
    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    await user.click(await screen.findByRole('button', { name: 'Volver a editar' }))

    expect(seen.decision).toBeNull()
    expect(screen.getByRole('textbox', { name: 'Dirección' })).toHaveFocus()
    expect(screen.getByRole('textbox', { name: 'Dirección' })).toHaveValue('Av. Alemania 0671')
    expect(screen.queryByRole('group', { name: 'Google la entendió como:' })).not.toBeInTheDocument()
  })

  it('editar el texto después de confirmar descarta la confirmación', async () => {
    mockBackend('authenticated', { 'POST /api/geo/preview/': () => PREVIEW })
    const user = setup()
    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
    await user.click(await screen.findByRole('button', { name: 'Confirmar ubicación' }))

    await user.type(screen.getByRole('textbox', { name: 'Dirección' }), 'A')

    expect(screen.getByText('Cambiaste la dirección después de confirmarla: vuelve a previsualizarla.')).toBeInTheDocument()
    expect(currentDecision(seen.decision, 'Av. Alemania 0671A', 'TEMUCO')).toBeNull()
    expect(screen.getByRole('button', { name: 'Previsualizar ubicación' })).toBeInTheDocument()
  })

  it('editar el texto mientras se revisa la previsualización la descarta', async () => {
    mockBackend('authenticated', { 'POST /api/geo/preview/': () => PREVIEW })
    const user = setup()
    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))
    await screen.findByRole('group', { name: 'Google la entendió como:' })

    await user.type(screen.getByRole('textbox', { name: 'Dirección' }), '2')

    expect(screen.queryByRole('button', { name: 'Confirmar ubicación' })).not.toBeInTheDocument()
  })

  it('dirección no encontrada: ofrece corregirla o guardarla con ubicación pendiente', async () => {
    mockBackend('authenticated', {
      'POST /api/geo/preview/': () => [422, { code: 'NOT_FOUND', detail: 'No pudimos ubicar esta dirección.' }],
    })
    const user = setup()

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('No se pudo ubicar la dirección')
    expect(alert).toHaveTextContent('No pudimos ubicar esta dirección.')
    expect(screen.queryByRole('button', { name: 'Confirmar ubicación' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Guardar con ubicación pendiente' }))

    expect(seen.decision).toMatchObject({ kind: 'pending' })
    expect(locationInput(seen.decision!)).toEqual({ location_pending: true })
    expect(screen.getByText(/Se guardará con ubicación pendiente/)).toBeInTheDocument()
  })

  it('resultado en otra comuna: advierte y no ofrece confirmar', async () => {
    mockBackend('authenticated', {
      'POST /api/geo/preview/': () => [
        422,
        { code: 'OTHER_COMMUNE', detail: 'Google ubicó esta dirección fuera de Padre Las Casas.' },
      ],
    })
    const user = setup({ commune: 'PLC' })

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('fuera de Padre Las Casas')
    expect(screen.queryByRole('button', { name: 'Confirmar ubicación' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Corregir la dirección' })).toBeInTheDocument()
  })

  it('Google no disponible: informa y permite guardar pendiente', async () => {
    mockBackend('authenticated', { 'POST /api/geo/preview/': () => [503, { code: 'UNAVAILABLE', detail: 'x' }] })
    const user = setup()

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo consultar la ubicación')
    expect(screen.getByRole('button', { name: 'Guardar con ubicación pendiente' })).toBeInTheDocument()
  })

  it('corregir la dirección tras un error lleva el foco al campo', async () => {
    mockBackend('authenticated', { 'POST /api/geo/preview/': () => [422, { code: 'NOT_FOUND', detail: 'No.' }] })
    const user = setup()
    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    await user.click(await screen.findByRole('button', { name: 'Corregir la dirección' }))

    expect(screen.getByRole('textbox', { name: 'Dirección' })).toHaveFocus()
  })

  it('sin dirección o sin comuna no consulta', async () => {
    const backend = mockBackend('authenticated', { 'POST /api/geo/preview/': () => PREVIEW })
    const user = setup({ initialAddress: '  ', commune: '' })

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Escribe la dirección y elige la comuna antes de previsualizar.')
    expect(backend.requests.filter((request) => request.url.includes('geo'))).toEqual([])
  })

  it('mientras busca, el botón queda deshabilitado e indica el progreso', async () => {
    let resolve: (value: unknown) => void = () => undefined
    mockBackend('authenticated', { 'POST /api/geo/preview/': () => new Promise((done) => (resolve = done)) })
    const user = setup()

    await user.click(screen.getByRole('button', { name: 'Previsualizar ubicación' }))

    const busy = screen.getByRole('button', { name: 'Buscando la dirección…' })
    expect(busy).toBeDisabled()
    expect(busy).toHaveAttribute('aria-busy', 'true')
    resolve(PREVIEW)
    expect(await screen.findByRole('group', { name: 'Google la entendió como:' })).toBeInTheDocument()
  })

  it('el error del formulario se asocia al botón de previsualizar', () => {
    setup({ error: 'Previsualiza y confirma la ubicación.' })

    expect(screen.getByRole('button', { name: 'Previsualizar ubicación' })).toHaveAccessibleDescription(
      'Previsualiza y confirma la ubicación.',
    )
  })

  it('sin cambios en la dirección muestra la ubicación guardada con su enlace', () => {
    setup({
      required: false,
      saved: {
        latitude: '-38.735912',
        longitude: '-72.610123',
        formatted_address: 'Av. Alemania 0671, Temuco',
        location_status: 'LOCATED',
      },
    })

    expect(screen.getByText('Ubicación confirmada: Av. Alemania 0671, Temuco')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Ver en Google Maps/ })).toHaveAttribute(
      'href',
      'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123',
    )
  })

  it('una ubicación guardada pendiente se indica sin enlace', () => {
    setup({
      required: false,
      saved: { latitude: null, longitude: null, formatted_address: null, location_status: 'PENDING' },
    })

    expect(screen.getByText(/Ubicación pendiente/)).toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })
})
