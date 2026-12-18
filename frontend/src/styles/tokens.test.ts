import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const tokensCss = readFileSync(join(process.cwd(), 'src/styles/tokens.css'), 'utf8')

/** Lee una variable de color (hex o rgb con alfa) desde tokens.css. */
function token(name: string): string {
  const match = tokensCss.match(new RegExp(`--${name}:\\s*([^;]+);`))
  if (!match) throw new Error(`No existe la variable --${name}`)
  return match[1].trim()
}

type Rgba = [number, number, number, number]

function parse(color: string): Rgba {
  const hex = color.match(/^#([0-9a-f]{6})$/i)
  if (hex) {
    const n = parseInt(hex[1], 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1]
  }
  const rgb = color.match(/^rgb\((\d+)\s+(\d+)\s+(\d+)\s*\/\s*([\d.]+)\)$/)
  if (rgb) return [Number(rgb[1]), Number(rgb[2]), Number(rgb[3]), Number(rgb[4])]
  throw new Error(`Color no reconocido: ${color}`)
}

/** Compone un color translúcido sobre un fondo opaco. */
function over(top: Rgba, bottom: Rgba): Rgba {
  const a = top[3]
  return [0, 1, 2].map((i) => top[i] * a + bottom[i] * (1 - a)).concat(1) as Rgba
}

function luminance([r, g, b]: Rgba): number {
  const [lr, lg, lb] = [r, g, b].map((v) => {
    const c = v / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb
}

function contrast(fg: Rgba, bg: Rgba): number {
  const [hi, lo] = [luminance(fg), luminance(bg)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const c = (name: string) => parse(token(name))
const bg = c('color-bg')
const surface = c('color-surface')

describe('contraste de los pares de texto y fondo (WCAG AA, 4.5:1)', () => {
  const pairs: [string, Rgba, Rgba][] = [
    ['texto sobre fondo', c('color-text'), bg],
    ['texto sobre tarjeta', c('color-text'), surface],
    ['texto secundario sobre fondo', c('color-text-muted'), bg],
    ['texto secundario sobre tarjeta', c('color-text-muted'), surface],
    ['texto del botón primario', c('color-on-primary'), c('color-primary')],
    ['primario sobre fondo (sección actual, enlaces)', c('color-primary'), bg],
    ['primario sobre tarjeta', c('color-primary'), surface],
    ['primario sobre resalte de sección actual', c('color-primary'), over(c('color-primary-soft'), bg)],
    ['error sobre tarjeta', c('color-danger'), over(c('color-danger-soft'), surface)],
    ['error sobre fondo', c('color-danger'), bg],
    ...(['success', 'info', 'warning', 'danger', 'primary'] as const).flatMap((tone): [string, Rgba, Rgba][] => [
      [`${tone} sobre su fondo suave en una tarjeta (insignias)`, c(`color-${tone}`), over(c(`color-${tone}-soft`), surface)],
      [`${tone} sobre su fondo suave en el fondo`, c(`color-${tone}`), over(c(`color-${tone}-soft`), bg)],
      [`${tone} sobre tarjeta`, c(`color-${tone}`), surface],
    ]),
  ]

  it.each(pairs)('%s', (_name, fg, back) => {
    expect(contrast(fg, back)).toBeGreaterThanOrEqual(4.5)
  })
})

describe('contraste de elementos no textuales (3:1)', () => {
  it('el anillo de foco destaca sobre fondo y tarjeta', () => {
    expect(contrast(c('color-primary'), bg)).toBeGreaterThanOrEqual(3)
    expect(contrast(c('color-primary'), surface)).toBeGreaterThanOrEqual(3)
  })

  it('el borde de los campos se distingue sobre fondo y tarjeta', () => {
    expect(contrast(c('color-border-strong'), bg)).toBeGreaterThanOrEqual(3)
    expect(contrast(c('color-border-strong'), surface)).toBeGreaterThanOrEqual(3)
  })
})
