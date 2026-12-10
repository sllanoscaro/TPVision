import { ChartLineUp, House, MapTrifold, Package, Receipt, Users } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'

export type Section = {
  path: string
  label: string
  icon: Icon
  /** Aparece en la barra inferior (pantallas angostas). Máximo cinco. */
  inBottomNav: boolean
  /** Ya tiene contenido; si no, muestra "disponible próximamente". */
  implemented: boolean
}

export const SECTIONS: Section[] = [
  { path: '/', label: 'Inicio', icon: House, inBottomNav: true, implemented: true },
  { path: '/pedidos', label: 'Pedidos', icon: Receipt, inBottomNav: true, implemented: true },
  { path: '/clientes', label: 'Clientes', icon: Users, inBottomNav: true, implemented: true },
  // Por ahora solo el catálogo de productos; el stock llega con REQ-02.
  { path: '/inventario', label: 'Inventario', icon: Package, inBottomNav: true, implemented: true },
  { path: '/rutas', label: 'Rutas', icon: MapTrifold, inBottomNav: true, implemented: false },
  // En pantallas angostas se abre desde Inicio.
  { path: '/proyeccion', label: 'Proyección', icon: ChartLineUp, inBottomNav: false, implemented: false },
]

/** Secciones con acceso desde Inicio (todas menos Inicio). */
export const HOME_SECTIONS = SECTIONS.filter((section) => section.path !== '/')

export const UPCOMING_SECTIONS = HOME_SECTIONS.filter((section) => !section.implemented)
