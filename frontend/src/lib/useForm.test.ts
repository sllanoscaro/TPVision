import { describe, expect, it } from 'vitest'
import { FORM_ERRORS } from './api'
import { summaryItems } from './useForm'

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
