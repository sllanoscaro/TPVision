import { COMMUNES } from '../lib/customers'
import type { Commune } from '../lib/customers'
import formStyles from './Form.module.css'
import styles from './CommuneField.module.css'

/**
 * Comuna obligatoria como grupo de opciones. El primer botón lleva `id`, para
 * que el resumen de errores lleve el foco al grupo.
 */
export function CommuneField({
  id,
  name,
  value,
  error,
  disabled = false,
  onChange,
}: {
  id: string
  name: string
  value: Commune | ''
  error?: string
  disabled?: boolean
  onChange: (commune: Commune) => void
}) {
  const errorId = `${id}-error`
  return (
    <fieldset
      className={styles.group}
      disabled={disabled}
      aria-describedby={error ? errorId : undefined}
      aria-invalid={Boolean(error)}
    >
      <legend className={styles.legend}>
        Comuna
        <span className={formStyles.required} aria-hidden="true">
          {' '}
          *
        </span>
      </legend>
      <div className={styles.radios}>
        {COMMUNES.map((commune, index) => (
          <label key={commune.value} className={formStyles.checkbox}>
            <input
              type="radio"
              name={name}
              id={index === 0 ? id : undefined}
              value={commune.value}
              checked={value === commune.value}
              onChange={() => onChange(commune.value)}
            />
            {commune.label}
          </label>
        ))}
      </div>
      {error && (
        <p id={errorId} className={formStyles.error}>
          {error}
        </p>
      )}
    </fieldset>
  )
}
