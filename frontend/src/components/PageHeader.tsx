import { CaretLeft } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import styles from './PageHeader.module.css'

type Props = {
  title: ReactNode
  /** Enlace para volver (por ejemplo, del detalle a la lista). */
  back?: { to: string; label: string }
  actions?: ReactNode
  children?: ReactNode
}

/** Título de la pantalla (recibe el foco al navegar) con sus acciones. */
export function PageHeader({ title, back, actions, children }: Props) {
  return (
    <div className={styles.header}>
      {back && (
        <Link to={back.to} className={styles.back}>
          <CaretLeft weight="bold" aria-hidden="true" />
          {back.label}
        </Link>
      )}
      <div className={styles.row}>
        <h1 className={styles.title} tabIndex={-1}>
          {title}
        </h1>
        {actions && <div className={styles.actions}>{actions}</div>}
      </div>
      {children}
    </div>
  )
}
