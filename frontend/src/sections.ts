import { ChartLineUp, House, MapTrifold, Package, Receipt, Users } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'

export type Section = {
  path: string
  label: string
  icon: Icon
  /** Aparece en la barra inferior (pantallas angostas). Máximo cinco. */
  inBottomNav: boolean
}

export const SECTIONS: Section[] = [
  { path: '/', label: 'Inicio', icon: House, inBottomNav: true },
  { path: '/pedidos', label: 'Pedidos', icon: Receipt, inBottomNav: true },
  { path: '/clientes', label: 'Clientes', icon: Users, inBottomNav: true },
  { path: '/inventario', label: 'Inventario', icon: Package, inBottomNav: true },
  { path: '/rutas', label: 'Rutas', icon: MapTrifold, inBottomNav: true },
  // En pantallas angostas se abre desde Inicio.
  { path: '/proyeccion', label: 'Proyección', icon: ChartLineUp, inBottomNav: false },
]

export const UPCOMING_SECTIONS = SECTIONS.filter((section) => section.path !== '/')
