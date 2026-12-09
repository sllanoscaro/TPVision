import { Link } from 'react-router'
import type { LinkProps } from 'react-router'
import styles from './ButtonLink.module.css'

type Props = LinkProps & { variant?: 'primary' | 'secondary' }

/** Enlace a otra sección con forma de botón (nunca texto subrayado). */
export function ButtonLink({ variant = 'primary', className, ...props }: Props) {
  return <Link {...props} className={[styles.button, styles[variant], className].filter(Boolean).join(' ')} />
}
