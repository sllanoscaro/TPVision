import { describe, expect, it } from 'vitest'
import { isWeekend, suggestWindow } from './delivery'
import {
  formatCLP,
  formatDateTime,
  formatLongDate,
  formatShortDate,
  formatWeight,
  formatWindow,
  parseAmount,
  toISODate,
} from './format'

/** Intl usa espacios especiales (NBSP) en algunos formatos. */
const plain = (text: string) => text.replace(/\s/g, ' ')

describe('formato es-CL', () => {
  it('montos en pesos chilenos, sin decimales', () => {
    expect(formatCLP(69500)).toBe('$69.500')
    expect(formatCLP(0)).toBe('$0')
    expect(formatCLP(-3000)).toBe('-$3.000')
  })

  it('peso por bolsa con coma decimal', () => {
    expect(formatWeight(15)).toBe('15 kg')
    expect(formatWeight(15.5)).toBe('15,5 kg')
  })

  it('fechas de entrega sin corrimiento de zona horaria', () => {
    expect(plain(formatShortDate('2026-12-17'))).toMatch(/jue.*17.*dic/)
    expect(plain(formatLongDate('2026-12-17'))).toMatch(/jueves.*17.*diciembre.*2026/)
    expect(toISODate(new Date(2026, 11, 7))).toBe('2026-12-07')
  })

  it('franja horaria', () => {
    expect(formatWindow('18:00:00', '21:00:00')).toBe('18:00–21:00')
    expect(formatWindow(null, null)).toBe('')
  })

  it('fecha y hora en la hora de Chile', () => {
    // 21:05 UTC del 10 de diciembre son las 18:05 en Chile (verano, UTC-3).
    expect(plain(formatDateTime('2026-12-10T21:05:00Z'))).toMatch(/10.*dic.*2026.*18:05/)
  })

  it.each([
    ['2.000', 2000],
    ['$ 2000', 2000],
    ['-3.000', -3000],
    ['0', 0],
    ['2,5', null],
    ['dos mil', null],
    ['', null],
  ])('lee el monto escrito "%s"', (text, expected) => {
    expect(parseAmount(text)).toBe(expected)
  })
})

describe('sugerencia de franja', () => {
  const customer = {
    weekday_from: '18:00:00',
    weekday_to: '21:00:00',
    weekend_from: null,
    weekend_to: null,
  }

  it('un miércoles sugiere la franja de días laborales', () => {
    expect(isWeekend('2026-12-16')).toBe(false)
    expect(suggestWindow(customer, '2026-12-16')).toEqual({ from: '18:00', to: '21:00' })
  })

  it('un sábado sin franja de fin de semana no sugiere nada', () => {
    expect(isWeekend('2026-12-19')).toBe(true)
    expect(suggestWindow(customer, '2026-12-19')).toBeNull()
  })

  it('un domingo usa la franja de fin de semana', () => {
    const both = { ...customer, weekend_from: '10:00:00', weekend_to: '13:00:00' }
    expect(suggestWindow(both, '2026-12-20')).toEqual({ from: '10:00', to: '13:00' })
  })

  it('un cliente sin horario habitual no recibe sugerencia', () => {
    const none = { weekday_from: null, weekday_to: null, weekend_from: null, weekend_to: null }
    expect(suggestWindow(none, '2026-12-16')).toBeNull()
    expect(suggestWindow(none, '2026-12-19')).toBeNull()
  })

  it('un feriado en día laboral cuenta como día laboral', () => {
    // 25 de diciembre de 2026 es viernes.
    expect(suggestWindow(customer, '2026-12-25')).toEqual({ from: '18:00', to: '21:00' })
  })

  it('sin fecha no sugiere', () => {
    expect(suggestWindow(customer, '')).toBeNull()
  })
})
