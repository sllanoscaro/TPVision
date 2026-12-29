import { SignOut } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import { usePendingWhatsAppOrders } from '../lib/pendingOrders'
import { SECTIONS } from '../sections'
import type { Section } from '../sections'
import styles from './AppShell.module.css'

function SectionLink({ section, className, pending }: { section: Section; className: string; pending: number }) {
  const SectionIcon = section.icon
  return (
    <NavLink to={section.path} end={section.path === '/'} className={className}>
      {({ isActive }) => (
        <>
          <SectionIcon weight={isActive ? 'fill' : 'regular'} aria-hidden="true" />
          <span>{section.label}</span>
          {section.path === '/pedidos' && pending > 0 && <PendingBadge count={pending} />}
        </>
      )}
    </NavLink>
  )
}

/** Se ve "3" y se anuncia "Pedidos, 3 pedidos de WhatsApp pendientes". */
function PendingBadge({ count }: { count: number }) {
  return (
    <>
      <span className={styles.badge} aria-hidden="true">
        {count > 99 ? '99+' : count}
      </span>
      <span className="visually-hidden">
        , {count === 1 ? '1 pedido de WhatsApp pendiente' : `${count} pedidos de WhatsApp pendientes`}
      </span>
    </>
  )
}

/**
 * Estructura común de las pantallas internas.
 * - Desde 1024 px: barra superior con las seis secciones.
 * - Bajo 1024 px: barra inferior con cinco; Proyección se abre desde Inicio.
 * "Cerrar sesión" queda separado, a la derecha del encabezado.
 */
export function AppShell() {
  const { logout, revalidate } = useAuth()
  const { pathname } = useLocation()
  const pending = usePendingWhatsAppOrders(pathname)
  const mainRef = useRef<HTMLElement>(null)
  const previousPath = useRef(pathname)
  const [loggingOut, setLoggingOut] = useState(false)

  // Al cambiar de pantalla: comprobar la sesión y llevar el foco al título.
  // Se compara con la ruta anterior (no con "primer render") para que el doble
  // efecto de StrictMode no mueva el foco al cargar.
  useEffect(() => {
    if (previousPath.current === pathname) return
    previousPath.current = pathname
    revalidate()
    mainRef.current?.querySelector<HTMLElement>('h1')?.focus()
  }, [pathname, revalidate])

  const onLogout = async () => {
    setLoggingOut(true)
    await logout()
  }

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#contenido">
        Saltar al contenido
      </a>

      <header className={styles.header}>
        <div className={styles.headerInner}>
          <Link to="/" className={styles.brand}>
            <svg viewBox="0 0 32 32" aria-hidden="true">
              <path
                d="M16 5c1.5 4.5 7 7.4 7 13a7 7 0 0 1-14 0c0-3.3 1.8-5.4 3.6-7.2.3 2 1.3 3.4 2.6 4C14.6 11.6 15 8 16 5Z"
                fill="currentColor"
              />
            </svg>
            <span>TPVision</span>
          </Link>

          <nav className={styles.topNav} aria-label="Secciones">
            <ul>
              {SECTIONS.map((section) => (
                <li key={section.path}>
                  <SectionLink section={section} className={styles.topLink} pending={pending} />
                </li>
              ))}
            </ul>
          </nav>

          <button type="button" className={styles.logout} onClick={onLogout} disabled={loggingOut}>
            <SignOut aria-hidden="true" />
            <span>{loggingOut ? 'Cerrando sesión…' : 'Cerrar sesión'}</span>
          </button>
        </div>
      </header>

      <main id="contenido" ref={mainRef} className={styles.main}>
        <Outlet />
      </main>

      <nav className={styles.bottomNav} aria-label="Secciones">
        <ul>
          {SECTIONS.filter((section) => section.inBottomNav).map((section) => (
            <li key={section.path}>
              <SectionLink section={section} className={styles.bottomLink} pending={pending} />
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )
}
