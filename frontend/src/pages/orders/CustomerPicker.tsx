import { ArrowsClockwise, UserPlus } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Button } from '../../components/Button'
import formStyles from '../../components/Form.module.css'
import { communeLabel, formatPhone, listCustomers } from '../../lib/customers'
import type { Customer } from '../../lib/customers'
import type { OrderCustomer } from '../../lib/orders'
import styles from './OrderForm.module.css'

const SEARCH_DELAY_MS = 300
const MAX_RESULTS = 6

type Props = {
  id: string
  value: OrderCustomer | null
  error?: string
  /** En edición el cliente no se cambia. */
  locked?: boolean
  onChange: (customer: Customer | null) => void
}

/** Buscador de clientes activos por nombre o celular. */
export function CustomerPicker({ id, value, error, locked = false, onChange }: Props) {
  const [text, setText] = useState('')
  const [results, setResults] = useState<Customer[] | null>(null)
  const [failed, setFailed] = useState(false)
  const changeRef = useRef<HTMLButtonElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const focusAfterPick = useRef<'change' | 'search' | null>(null)
  const errorId = error ? `${id}-error` : undefined
  const q = text.trim()

  useEffect(() => {
    if (!q) return
    let current = true
    const timer = setTimeout(() => {
      listCustomers({ q })
        .then((list) => {
          if (!current) return
          setFailed(false)
          setResults(list)
        })
        .catch(() => {
          if (current) setFailed(true)
        })
    }, SEARCH_DELAY_MS)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [q])

  // Tras elegir (o cambiar) el cliente, el foco sigue en el mismo bloque.
  useEffect(() => {
    if (focusAfterPick.current === 'change') changeRef.current?.focus()
    if (focusAfterPick.current === 'search') inputRef.current?.focus()
    focusAfterPick.current = null
  }, [value])

  if (value) {
    return (
      <div className={formStyles.field}>
        <span className={formStyles.label}>Cliente</span>
        <div className={styles.chosen}>
          <div className={styles.chosenText}>
            <strong>{value.name}</strong>
            <span className={styles.meta}>{formatPhone(value.phone)}</span>
          </div>
          {!locked && (
            <Button
              id={id}
              ref={changeRef}
              variant="secondary"
              aria-describedby={errorId}
              onClick={() => {
                focusAfterPick.current = 'search'
                setText('')
                setResults(null)
                onChange(null)
              }}
            >
              <ArrowsClockwise aria-hidden="true" />
              Cambiar cliente
            </Button>
          )}
        </div>
        {error && (
          <p id={errorId} className={formStyles.error}>
            {error}
          </p>
        )}
      </div>
    )
  }

  const shown = q && results ? results.slice(0, MAX_RESULTS) : null
  const status = !q
    ? ''
    : failed
      ? 'No se pudo buscar. Revisa la conexión e inténtalo de nuevo.'
      : shown === null
        ? ''
        : shown.length === 0
          ? 'No hay clientes activos que coincidan.'
          : results!.length === 1
            ? '1 cliente encontrado'
            : results!.length > MAX_RESULTS
              ? `${results!.length} clientes encontrados; se muestran los primeros ${MAX_RESULTS}. Escribe más para acotar.`
              : `${results!.length} clientes encontrados`

  return (
    <div className={formStyles.field}>
      <label htmlFor={id} className={formStyles.label}>
        Cliente
        <span className={formStyles.required} aria-hidden="true">
          {' '}
          *
        </span>
      </label>
      <input
        id={id}
        ref={inputRef}
        type="search"
        className={formStyles.control}
        value={text}
        required
        aria-invalid={Boolean(error)}
        aria-describedby={[`${id}-hint`, errorId].filter(Boolean).join(' ')}
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        enterKeyHint="search"
        onChange={(event) => setText(event.target.value)}
      />
      <p id={`${id}-hint`} className={formStyles.hint}>
        Busca por nombre o celular.
      </p>
      {error && (
        <p id={errorId} className={formStyles.error}>
          {error}
        </p>
      )}
      <p role="status" className={styles.muted}>
        {status}
      </p>
      {shown && shown.length > 0 && (
        <ul className={styles.results} aria-label="Clientes encontrados">
          {shown.map((customer) => (
            <li key={customer.id}>
              <button
                type="button"
                className={styles.result}
                onClick={() => {
                  focusAfterPick.current = 'change'
                  onChange(customer)
                }}
              >
                <span className={styles.resultName}>{customer.name}</span>
                <span className={styles.meta}>
                  <span>{formatPhone(customer.phone)}</span>
                  <span>{communeLabel(customer.commune)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {shown && shown.length === 0 && (
        <Link to="/clientes/nuevo" className={styles.muted}>
          <UserPlus aria-hidden="true" /> Registrar un cliente nuevo
        </Link>
      )}
    </div>
  )
}
