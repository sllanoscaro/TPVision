import { ChatText, ClipboardText, MagnifyingGlass, MapPin, Plus, Users } from '@phosphor-icons/react'
import { useEffect, useId, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ButtonLink } from '../../components/ButtonLink'
import { EmptyState } from '../../components/EmptyState'
import { Flash } from '../../components/Flash'
import formStyles from '../../components/Form.module.css'
import { LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { Tag } from '../../components/StatusBadge'
import { communeLabel, formatPhone, listCustomers } from '../../lib/customers'
import type { Customer } from '../../lib/customers'
import { useResource } from '../../lib/useResource'
import styles from '../List.module.css'

/** Espera tras la última tecla antes de buscar. */
const SEARCH_DELAY_MS = 300

export function CustomersPage() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const showInactive = params.get('desactivados') === '1'
  const onlyPending = params.get('ubicacion') === 'pendiente'
  const onlyAccepting = params.get('avisos') === 'aceptan'
  const onlyReview = params.get('revision') === 'pendiente'
  const [text, setText] = useState(q)
  const searchId = useId()

  // La búsqueda vive en la dirección: se conserva al volver desde un cliente.
  useEffect(() => {
    const timer = setTimeout(() => {
      if (text.trim() === q) return
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          if (text.trim()) next.set('q', text.trim())
          else next.delete('q')
          return next
        },
        { replace: true },
      )
    }, SEARCH_DELAY_MS)
    return () => clearTimeout(timer)
  }, [text, q, setParams])

  const toggle = (name: string, value: string) => (checked: boolean) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (checked) next.set(name, value)
        else next.delete(name)
        return next
      },
      { replace: true },
    )

  const customers = useResource(
    () =>
      listCustomers({
        q,
        includeInactive: showInactive,
        locationPending: onlyPending,
        acceptsNotices: onlyAccepting,
        needsReview: onlyReview,
      }),
    `${q}|${showInactive}|${onlyPending}|${onlyAccepting}|${onlyReview}`,
  )

  return (
    <div className={styles.page}>
      <PageHeader
        title="Clientes"
        actions={
          <>
            <ButtonLink to="/clientes/nuevo">
              <Plus weight="bold" aria-hidden="true" />
              Registrar cliente
            </ButtonLink>
            <ButtonLink to="/clientes/invitacion" variant="secondary">
              <ChatText aria-hidden="true" />
              Invitar a recibir avisos
            </ButtonLink>
          </>
        }
      />
      <Flash />

      <search className={styles.toolbar}>
        <div className={styles.searchField}>
          <label htmlFor={searchId} className={formStyles.label}>
            Buscar por nombre o celular
          </label>
          <input
            id={searchId}
            type="search"
            className={formStyles.control}
            value={text}
            onChange={(event) => setText(event.target.value)}
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            enterKeyHint="search"
          />
        </div>
        <label className={formStyles.checkbox}>
          <input
            type="checkbox"
            checked={showInactive}
            onChange={(event) => toggle('desactivados', '1')(event.target.checked)}
          />
          Mostrar clientes desactivados
        </label>
        <label className={formStyles.checkbox}>
          <input
            type="checkbox"
            checked={onlyPending}
            onChange={(event) => toggle('ubicacion', 'pendiente')(event.target.checked)}
          />
          Solo con ubicación pendiente
        </label>
        <label className={formStyles.checkbox}>
          <input
            type="checkbox"
            checked={onlyAccepting}
            onChange={(event) => toggle('avisos', 'aceptan')(event.target.checked)}
          />
          Solo quienes aceptan avisos de cargamento
        </label>
        <label className={formStyles.checkbox}>
          <input
            type="checkbox"
            checked={onlyReview}
            onChange={(event) => toggle('revision', 'pendiente')(event.target.checked)}
          />
          Solo por revisar
        </label>
      </search>

      <LoadState resource={customers}>
        {(list) => (
          <CustomerList
            customers={list}
            searching={Boolean(q)}
            onlyPending={onlyPending}
            onlyAccepting={onlyAccepting}
            onlyReview={onlyReview}
          />
        )}
      </LoadState>
    </div>
  )
}

function CustomerList({
  customers,
  searching,
  onlyPending,
  onlyAccepting,
  onlyReview,
}: {
  customers: Customer[]
  searching: boolean
  onlyPending: boolean
  onlyAccepting: boolean
  onlyReview: boolean
}) {
  const count = customers.length === 1 ? '1 cliente' : `${customers.length} clientes`
  if (customers.length === 0) {
    if (onlyReview && !searching) {
      return (
        <EmptyState icon={ClipboardText} title="No hay clientes por revisar">
          {onlyPending || onlyAccepting
            ? 'Ninguno cumple además los otros filtros.'
            : 'Aquí aparecen quienes se registran al hacer un pedido por WhatsApp.'}
        </EmptyState>
      )
    }
    if (onlyAccepting && !searching) {
      return (
        <EmptyState icon={ChatText} title="Ningún cliente aceptó recibir avisos">
          {onlyPending
            ? 'No hay clientes con ubicación pendiente que acepten avisos de cargamento.'
            : 'Invítalos por WhatsApp, o marca la casilla en la ficha de quienes te lo pidan.'}
        </EmptyState>
      )
    }
    if (onlyPending && !searching) {
      return (
        <EmptyState icon={MapPin} title="Todos los clientes están ubicados">
          No hay clientes con ubicación pendiente.
        </EmptyState>
      )
    }
    return searching ? (
      <>
        <p className="visually-hidden" role="status">
          No hay resultados
        </p>
        <EmptyState icon={MagnifyingGlass} title="No hay clientes que coincidan">
          Revisa el nombre o el celular, o registra al cliente si es nuevo.
        </EmptyState>
      </>
    ) : (
      <EmptyState
        icon={Users}
        title="Aún no hay clientes"
        action={
          <ButtonLink to="/clientes/nuevo">
            <Plus weight="bold" aria-hidden="true" />
            Registrar cliente
          </ButtonLink>
        }
      >
        Registra a tus clientes con su celular para evitar duplicados.
      </EmptyState>
    )
  }
  return (
    <>
      <p className={styles.count} role="status">
        {count}
      </p>
      <ul className={styles.list} aria-label="Clientes">
        {customers.map((customer) => (
          <li key={customer.id}>
            <Link
              to={`/clientes/${customer.id}`}
              className={[styles.card, !customer.is_active && styles.inactive].filter(Boolean).join(' ')}
            >
              <span className={styles.cardTop}>
                <span className={styles.cardTitle}>{customer.name}</span>
                {!customer.is_active && <Tag>Desactivado</Tag>}
                {customer.needs_review && (
                  <Tag tone="info" icon={ClipboardText}>
                    Por revisar
                  </Tag>
                )}
                {customer.location_status === 'PENDING' && (
                  <Tag tone="warning" icon={MapPin}>
                    Ubicación pendiente
                  </Tag>
                )}
              </span>
              <span className={styles.meta}>
                <span>{formatPhone(customer.phone)}</span>
                <span>{communeLabel(customer.commune)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}
