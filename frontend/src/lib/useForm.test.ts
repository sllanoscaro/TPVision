import { act, fireEvent, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { FORM_ERRORS } from './api'
import type { FieldErrors } from './api'
import { summaryItems, useForm } from './useForm'

describe('summaryItems', () => {
  it('pone primero los errores generales y luego los de campos en el orden del formulario', () => {
    const items = summaryItems(
      {
        commune: ['Elige la comuna.'],
        [FORM_ERRORS]: ['No se pudo guardar.'],
        name: ['Ingresa el nombre.'],
        'lines.0.quantity': ['Cantidad inválida.'],
      },
      ['name', 'commune'],
      (name) => `f-${name.replaceAll('.', '-')}`,
    )
    expect(items).toEqual([
      { message: 'No se pudo guardar.' },
      { id: 'f-name', message: 'Ingresa el nombre.' },
      { id: 'f-commune', message: 'Elige la comuna.' },
      // Un campo que el formulario no ordena (por ejemplo, uno que solo informa el backend) va al final.
      { id: 'f-lines-0-quantity', message: 'Cantidad inválida.' },
    ])
  })

  it('sin errores no hay elementos', () => {
    expect(summaryItems({}, ['name'], (name) => name)).toEqual([])
  })
})

describe('useForm', () => {
  const validate = (values: { name: string }): FieldErrors => (values.name ? {} : { name: ['Ingresa el nombre.'] })

  it('al salir de un campo muestra su error, pero el resumen espera al envío', async () => {
    // Si el resumen apareciera al salir del campo, desplazaría el botón [Guardar]
    // durante el clic y ese clic se perdería.
    const { result } = renderHook(() => useForm({ name: '' }, validate))

    act(() => result.current.blur('name'))
    await waitFor(() => expect(result.current.error('name')).toBe('Ingresa el nombre.'))
    expect(result.current.summaryErrors).toEqual({})

    act(() => {
      result.current.check()
    })
    expect(result.current.summaryErrors).toEqual({ name: ['Ingresa el nombre.'] })

    act(() => result.current.setValue('name', 'Ana'))
    expect(result.current.summaryErrors).toEqual({})
  })

  it('durante un clic, el error del campo espera a que se suelte el botón', async () => {
    const { result } = renderHook(() => useForm({ name: '' }, validate))

    fireEvent.pointerDown(document.body)
    act(() => result.current.blur('name'))
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(result.current.error('name')).toBeUndefined()

    fireEvent.pointerUp(document.body)
    await waitFor(() => expect(result.current.error('name')).toBe('Ingresa el nombre.'))
  })

  it('los errores del backend van al resumen', () => {
    const { result } = renderHook(() => useForm({ name: 'Ana' }, validate))

    act(() => result.current.setServerErrors({ [FORM_ERRORS]: ['No se pudo guardar.'] }))
    expect(result.current.summaryErrors).toEqual({ [FORM_ERRORS]: ['No se pudo guardar.'] })
  })
})
