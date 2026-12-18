import { House, MapPinSimpleArea } from '@phosphor-icons/react'
import { ButtonLink } from '../components/ButtonLink'
import styles from './Page.module.css'

export function NotFoundPage() {
  return (
    <div className={styles.page}>
      <div className={styles.notice}>
        <MapPinSimpleArea className={styles.noticeIcon} aria-hidden="true" />
        <h1 className={styles.title} tabIndex={-1}>
          Página no encontrada
        </h1>
        <p className={styles.noticeText}>La dirección que abriste no corresponde a ninguna pantalla.</p>
        <ButtonLink to="/">
          <House aria-hidden="true" />
          Volver a Inicio
        </ButtonLink>
      </div>
    </div>
  )
}
