/**
 * Los filtros de la lista de pedidos viven en la dirección. Se recuerda la
 * última búsqueda para que el enlace "Pedidos" del detalle vuelva a la misma
 * lista filtrada (el botón atrás del navegador ya lo hace por sí solo).
 */
const KEY = 'tpvision:pedidos-filtros'

export function rememberOrdersSearch(search: string): void {
  try {
    sessionStorage.setItem(KEY, search)
  } catch {
    // Sin almacenamiento disponible: el enlace vuelve a la lista sin filtros.
  }
}

export function ordersListPath(): string {
  let search = ''
  try {
    search = sessionStorage.getItem(KEY) ?? ''
  } catch {
    search = ''
  }
  return search ? `/pedidos?${search}` : '/pedidos'
}
