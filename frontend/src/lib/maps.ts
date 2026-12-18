/**
 * Enlaces de Google Maps URLs (https://developers.google.com/maps/documentation/urls/get-started):
 * no usan API key ni tienen costo, y en el teléfono abren la app de Google Maps
 * si está instalada. Se usan coordenadas, no el texto de la dirección, para que
 * Google Maps vaya exactamente al punto que confirmó el administrador.
 */

export type LatLng = { latitude: string | number; longitude: string | number }

const SEARCH_URL = 'https://www.google.com/maps/search/'

/** "lat,lng" con la coma codificada (%2C), como pide la documentación. */
function coordinates(point: LatLng): string {
  return encodeURIComponent(`${point.latitude},${point.longitude}`)
}

/** Abre una ubicación en Google Maps. */
export function locationUrl(latitude: string | number, longitude: string | number): string {
  return `${SEARCH_URL}?api=1&query=${coordinates({ latitude, longitude })}`
}

const DIRECTIONS_URL = 'https://www.google.com/maps/dir/'

/**
 * Paradas intermedias (`waypoints`) que admite un enlace de Maps URLs. La
 * documentación oficial fija 9; en un navegador móvil sin la app de Google
 * Maps solo se respetan 3 (la app los admite todos).
 */
export const MAX_WAYPOINTS = 9

/** Un enlace de navegación: recorre `points[start]` hasta `points[end]` (incluidos). */
export type RouteLink = { url: string; start: number; end: number }

function directionsUrl(origin: LatLng | null, waypoints: LatLng[], destination: LatLng): string {
  const params = ['api=1', 'travelmode=driving']
  if (origin) params.push(`origin=${coordinates(origin)}`)
  params.push(`destination=${coordinates(destination)}`)
  if (waypoints.length) params.push(`waypoints=${waypoints.map(coordinates).join('%7C')}`)
  return `${DIRECTIONS_URL}?${params.join('&')}`
}

/**
 * Enlaces de Google Maps para recorrer `points` en orden (origen, paradas y
 * vuelta al origen). Si no caben en un enlace, se dividen en tramos
 * consecutivos: cada uno empieza en el último punto del anterior.
 *
 * `fromCurrentLocation` (ruta en curso): `points` son las paradas pendientes y
 * la vuelta al origen, y el primer tramo omite `origin` para que Google Maps
 * parta desde la ubicación actual del teléfono.
 */
export function routeLinks(points: LatLng[], { fromCurrentLocation = false } = {}): RouteLink[] {
  const links: RouteLink[] = []
  // Primer punto del tramo actual; -1 es "la ubicación actual" (sin origin).
  let start = fromCurrentLocation ? -1 : 0
  const last = points.length - 1
  if (last < (fromCurrentLocation ? 0 : 1)) return links
  while (start < last) {
    const end = Math.min(start + MAX_WAYPOINTS + 1, last)
    const origin = start < 0 ? null : points[start]
    links.push({
      url: directionsUrl(origin, points.slice(start + 1, end), points[end]),
      start: Math.max(start, 0),
      end,
    })
    start = end
  }
  return links
}
