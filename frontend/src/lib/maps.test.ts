import { describe, expect, it } from 'vitest'
import { locationUrl, MAX_WAYPOINTS, routeLinks } from './maps'
import type { LatLng } from './maps'

describe('locationUrl', () => {
  it('abre las coordenadas en Google Maps, con la coma codificada', () => {
    expect(locationUrl('-38.735912', '-72.610123')).toBe(
      'https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123',
    )
  })

  it('acepta números', () => {
    expect(locationUrl(-38.7, -72.6)).toBe('https://www.google.com/maps/search/?api=1&query=-38.7%2C-72.6')
  })
})

const ORIGIN: LatLng = { latitude: '-38.7', longitude: '-72.6' }
const stop = (n: number): LatLng => ({ latitude: `-38.${n}`, longitude: `-72.${n}` })
const stops = (count: number) => Array.from({ length: count }, (_, index) => stop(index + 1))
/** Origen, paradas y vuelta al origen. */
const plan = (count: number) => [ORIGIN, ...stops(count), ORIGIN]

const text = (point: LatLng) => `${point.latitude},${point.longitude}`

/** Lee un enlace como origen, paradas intermedias y destino. */
function parse(url: string) {
  const parsed = new URL(url)
  expect(`${parsed.origin}${parsed.pathname}`).toBe('https://www.google.com/maps/dir/')
  expect(parsed.searchParams.get('api')).toBe('1')
  expect(parsed.searchParams.get('travelmode')).toBe('driving')
  const waypoints = parsed.searchParams.get('waypoints')
  return {
    origin: parsed.searchParams.get('origin'),
    waypoints: waypoints ? waypoints.split('|') : [],
    destination: parsed.searchParams.get('destination'),
  }
}

describe('routeLinks', () => {
  it('la documentación admite 9 paradas intermedias por enlace', () => {
    expect(MAX_WAYPOINTS).toBe(9)
  })

  it('6 paradas: un enlace del origen, por las seis en orden, de vuelta al origen', () => {
    const links = routeLinks(plan(6))

    expect(links).toHaveLength(1)
    expect(links[0]).toMatchObject({ start: 0, end: 7 })
    expect(parse(links[0].url)).toEqual({
      origin: text(ORIGIN),
      waypoints: stops(6).map(text),
      destination: text(ORIGIN),
    })
    // Coma y separador codificados, como pide Maps URLs.
    expect(links[0].url).toContain('waypoints=-38.1%2C-72.1%7C-38.2%2C-72.2')
  })

  it('9 paradas: todavía caben en un enlace', () => {
    const links = routeLinks(plan(9))

    expect(links).toHaveLength(1)
    expect(parse(links[0].url).waypoints).toHaveLength(9)
  })

  it('10 paradas: dos tramos, el segundo parte donde terminó el primero', () => {
    const links = routeLinks(plan(10))

    expect(links.map(({ start, end }) => [start, end])).toEqual([
      [0, 10],
      [10, 11],
    ])
    expect(parse(links[0].url)).toEqual({
      origin: text(ORIGIN),
      waypoints: stops(9).map(text),
      destination: text(stop(10)),
    })
    expect(parse(links[1].url)).toEqual({ origin: text(stop(10)), waypoints: [], destination: text(ORIGIN) })
  })

  it('20 paradas: tramos encadenados y el último vuelve al origen', () => {
    const points = plan(20)
    const links = routeLinks(points)

    expect(links.map(({ start, end }) => [start, end])).toEqual([
      [0, 10],
      [10, 20],
      [20, 21],
    ])
    links.forEach((link, index) => {
      const { origin, waypoints, destination } = parse(link.url)
      expect(waypoints.length).toBeLessThanOrEqual(MAX_WAYPOINTS)
      expect(origin).toBe(text(points[link.start]))
      expect(destination).toBe(text(points[link.end]))
      if (index > 0) expect(link.start).toBe(links[index - 1].end)
    })
    // Todas las paradas aparecen una vez y en orden.
    const visited = links.flatMap((link) => {
      const { waypoints, destination } = parse(link.url)
      return [...waypoints, destination]
    })
    expect(visited).toEqual([...stops(20), ORIGIN].map(text))
  })

  it('en curso: parte desde la ubicación del teléfono, sin origin', () => {
    const pending = [...stops(3), ORIGIN]
    const links = routeLinks(pending, { fromCurrentLocation: true })

    expect(links).toHaveLength(1)
    expect(links[0]).toMatchObject({ start: 0, end: 3 })
    expect(parse(links[0].url)).toEqual({ origin: null, waypoints: stops(3).map(text), destination: text(ORIGIN) })
    expect(links[0].url).not.toContain('origin=')
  })

  it('en curso con muchas paradas: el primer tramo no tiene origin y los siguientes sí', () => {
    const pending = [...stops(12), ORIGIN]
    const links = routeLinks(pending, { fromCurrentLocation: true })

    expect(links.map(({ start, end }) => [start, end])).toEqual([
      [0, 9],
      [9, 12],
    ])
    expect(parse(links[0].url)).toEqual({ origin: null, waypoints: stops(9).map(text), destination: text(stop(10)) })
    expect(parse(links[1].url)).toEqual({
      origin: text(stop(10)),
      waypoints: [stop(11), stop(12)].map(text),
      destination: text(ORIGIN),
    })
  })

  it('sin paradas no hay enlaces', () => {
    expect(routeLinks([ORIGIN])).toEqual([])
    expect(routeLinks([], { fromCurrentLocation: true })).toEqual([])
  })
})
