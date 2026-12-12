import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import type { Shortage } from '../lib/orders'
import { shortageText } from '../lib/orders'
import { ShortageDialog } from './ShortageDialog'

const SUR: Shortage = { product_id: 3, product: 'Pellet Sur 15 kg', requested: 20, available: 12, missing: 8 }
const ANDES: Shortage = { product_id: 4, product: 'Pellet Andes 18 kg', requested: 1, available: -4, missing: 1 }

function Harness({ action = 'confirm', onProceed = vi.fn(), onCancel = vi.fn() }: {
  action?: 'confirm' | 'edit'
  onProceed?: () => void
  onCancel?: () => void
}) {
  const [shortages, setShortages] = useState<Shortage[] | null>(null)
  return (
    <>
      <button type="button" onClick={() => setShortages([SUR, ANDES])}>
        Confirmar pedido
      </button>
      <ShortageDialog
        shortages={shortages}
        action={action}
        onProceed={() => {
          setShortages(null)
          onProceed()
        }}
        onCancel={() => {
          setShortages(null)
          onCancel()
        }}
      />
    </>
  )
}

describe('diálogo de stock insuficiente', () => {
  it('explica qué falta de cada producto y la consecuencia, con el foco en Volver', async () => {
    const user = userEvent.setup()
    render(<Harness />)

    await user.click(screen.getByRole('button', { name: 'Confirmar pedido' }))

    const dialog = screen.getByRole('dialog', { name: 'No hay stock suficiente' })
    expect(within(dialog).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Pellet Sur 15 kg: pides 20 y hay 12 disponibles. Faltan 8.',
      'Pellet Andes 18 kg: pides 1 y no hay disponibles. Falta 1.',
    ])
    expect(dialog).toHaveAccessibleDescription(
      /Si sigues, el disponible quedará negativo y el historial del pedido lo registrará\.$/,
    )
    expect(within(dialog).getByRole('button', { name: 'Volver' })).toHaveFocus()
    expect(within(dialog).getByRole('button', { name: 'Confirmar igual' })).toBeInTheDocument()
  })

  it('confirmar igual sigue con la operación', async () => {
    const user = userEvent.setup()
    const onProceed = vi.fn()
    render(<Harness onProceed={onProceed} />)

    await user.click(screen.getByRole('button', { name: 'Confirmar pedido' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar igual' }))

    expect(onProceed).toHaveBeenCalledOnce()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('Escape vuelve sin seguir', async () => {
    const user = userEvent.setup()
    const onProceed = vi.fn()
    const onCancel = vi.fn()
    render(<Harness action="edit" onProceed={onProceed} onCancel={onCancel} />)

    await user.click(screen.getByRole('button', { name: 'Confirmar pedido' }))
    expect(screen.getByRole('button', { name: 'Guardar igual' })).toBeInTheDocument()
    await user.keyboard('{Escape}')

    expect(onCancel).toHaveBeenCalledOnce()
    expect(onProceed).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('al guardar un cambio habla de las bolsas agregadas', () => {
    expect(shortageText({ ...SUR, requested: 5, available: 3, missing: 2 }, 'edit')).toBe(
      'Pellet Sur 15 kg: agregas 5 bolsas y hay 3 disponibles. Faltan 2.',
    )
    expect(shortageText({ ...SUR, requested: 2, available: 1, missing: 1 }, 'edit')).toBe(
      'Pellet Sur 15 kg: agregas 2 bolsas y hay 1 disponible. Falta 1.',
    )
  })
})
