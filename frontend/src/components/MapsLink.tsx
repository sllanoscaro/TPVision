import { ArrowSquareOut, MapPin } from '@phosphor-icons/react'
import styles from './MapsLink.module.css'

/**
 * Enlace que abre Google Maps fuera de la aplicación: texto visible, icono de
 * enlace externo y el aviso "(abre Google Maps)" para lectores de pantalla.
 */
export function MapsLink({
  href,
  children = 'Ver en Google Maps',
  className,
}: {
  href: string
  children?: string
  className?: string
}) {
  return (
    <a className={className ? `${styles.link} ${className}` : styles.link} href={href} target="_blank" rel="noopener noreferrer">
      <MapPin aria-hidden="true" />
      {children}
      <ArrowSquareOut aria-hidden="true" />{' '}
      <span className="visually-hidden">(abre Google Maps)</span>
    </a>
  )
}
