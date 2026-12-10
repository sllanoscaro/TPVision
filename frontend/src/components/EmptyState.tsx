import type { Icon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import styles from './EmptyState.module.css'

/** Lista vacía: explica qué pasa y ofrece qué hacer. */
export function EmptyState({
  icon: StateIcon,
  title,
  children,
  action,
}: {
  icon: Icon
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className={styles.empty}>
      <StateIcon className={styles.icon} aria-hidden="true" />
      <h2 className={styles.title}>{title}</h2>
      {children && <p className={styles.text}>{children}</p>}
      {action}
    </div>
  )
}
