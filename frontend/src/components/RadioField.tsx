import formStyles from './Form.module.css'
import styles from './RadioField.module.css'

/**
 * Dato obligatorio con pocas opciones, todas a la vista. El primer botón lleva
 * `id`, para que el resumen de errores lleve el foco al grupo.
 */
export function RadioField<V extends string>({
  id,
  name,
  legend,
  options,
  value,
  error,
  disabled = false,
  onChange,
}: {
  id: string
  name: string
  legend: string
  options: { value: V; label: string }[]
  value: V | ''
  error?: string
  disabled?: boolean
  onChange: (value: V) => void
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
        {legend}
        <span className={formStyles.required} aria-hidden="true">
          {' '}
          *
        </span>
      </legend>
      <div className={styles.radios}>
        {options.map((option, index) => (
          <label key={option.value} className={formStyles.checkbox}>
            <input
              type="radio"
              name={name}
              id={index === 0 ? id : undefined}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
            />
            {option.label}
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
