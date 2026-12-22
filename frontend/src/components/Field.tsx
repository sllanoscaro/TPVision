import { WarningCircle } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import styles from './Form.module.css'

export type ControlProps = {
  id: string
  name: string
  className: string
  required?: boolean
  'aria-invalid': boolean
  'aria-describedby'?: string
}

type Props = {
  id: string
  /** Nombre del dato (también la clave de sus errores). Por defecto, el id. */
  name?: string
  label: ReactNode
  required?: boolean
  hint?: ReactNode
  error?: string
  className?: string
  children: (control: ControlProps) => ReactNode
}

/**
 * Campo con etiqueta visible, ayuda y error. El error se enlaza con
 * `aria-describedby` solo mientras se muestra, y `aria-invalid` parte en false
 * (algunos lectores anuncian como inválido un campo obligatorio vacío).
 */
export function Field({ id, name = id, label, required = false, hint, error, className, children }: Props) {
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const describedBy = [hintId, errorId].filter(Boolean).join(' ') || undefined
  return (
    <div className={[styles.field, className].filter(Boolean).join(' ')}>
      <label htmlFor={id} className={styles.label}>
        {label}
        {required && (
          <span className={styles.required} aria-hidden="true">
            {' '}
            *
          </span>
        )}
      </label>
      <div className={styles.body}>
        {children({
          id,
          name,
          className: styles.control,
          required: required || undefined,
          'aria-invalid': Boolean(error),
          'aria-describedby': describedBy,
        })}
        {hint && (
          <p id={hintId} className={styles.hint}>
            {hint}
          </p>
        )}
        {error && (
          <p id={errorId} className={styles.error}>
            <WarningCircle weight="bold" aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}
      </div>
    </div>
  )
}

export function RequiredNote() {
  return (
    <p className={styles.note}>
      Los campos con <span aria-hidden="true">*</span>
      <span className="visually-hidden">asterisco</span> son obligatorios.
    </p>
  )
}
