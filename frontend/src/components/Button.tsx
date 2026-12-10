import type { ButtonHTMLAttributes, Ref } from 'react'
import styles from './Button.module.css'

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  ref?: Ref<HTMLButtonElement>
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
  /** Envío en curso: se deshabilita y muestra `busyLabel`. */
  busy?: boolean
  busyLabel?: string
  iconOnly?: boolean
  block?: boolean
}

export function Button({
  variant = 'primary',
  busy = false,
  busyLabel,
  iconOnly = false,
  block = false,
  type = 'button',
  className,
  disabled,
  children,
  ...props
}: Props) {
  const classes = [styles.button, styles[variant], iconOnly && styles.icon, block && styles.block, className]
  return (
    <button
      {...props}
      type={type}
      className={classes.filter(Boolean).join(' ')}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
    >
      {busy && busyLabel ? busyLabel : children}
    </button>
  )
}
