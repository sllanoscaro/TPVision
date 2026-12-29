import { ArrowClockwise, CheckCircle, Checks, Clock, Funnel, PaperPlaneTilt, Prohibit, Users, WarningCircle } from '@phosphor-icons/react'
import { useId, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { Button } from '../../components/Button'
import { ButtonLink } from '../../components/ButtonLink'
import { ConfirmDialog } from '../../components/Dialog'
import { EmptyState } from '../../components/EmptyState'
import { Field } from '../../components/Field'
import flashStyles from '../../components/Flash.module.css'
import formStyles from '../../components/Form.module.css'
import { LoadError, LoadingState, LoadState } from '../../components/LoadState'
import { PageHeader } from '../../components/PageHeader'
import { Tag } from '../../components/StatusBadge'
import { ApiError } from '../../lib/api'
import { customersText, listBroadcasts, previewBroadcast, sendBroadcast } from '../../lib/broadcasts'
import type {
  BroadcastFilters,
  BroadcastPreview,
  BroadcastResult,
  BroadcastTarget,
  ExclusionReason,
} from '../../lib/broadcasts'
import { COMMUNES, communeLabel } from '../../lib/customers'
import { formatDateTime, formatShortDate } from '../../lib/format'
import { listProducts } from '../../lib/products'
import { useResource } from '../../lib/useResource'
import listStyles from '../List.module.css'
import styles from './Broadcast.module.css'

export function ShipmentNoticePage() {
  const { id } = useParams()
  return <BroadcastPage key={id} target={{ kind: 'SHIPMENT', shipment: Number(id) }} />
}

export function InvitationPage() {
  return <BroadcastPage target={{ kind: 'INVITATION' }} />
}

const COPY = {
  SHIPMENT: {
    title: 'Avisar del cargamento',
    back: { to: '/inventario', label: 'Inventario' },
    noun: 'el aviso',
    confirm: (n: number) => `¿Enviar el aviso a ${customersText(n)}?`,
  },
  INVITATION: {
    title: 'Invitar a recibir avisos',
    back: { to: '/clientes', label: 'Clientes' },
    noun: 'la invitación',
    confirm: (n: number) => `¿Enviar la invitación a ${customersText(n)}?`,
  },
}

function BroadcastPage({ target }: { target: BroadcastTarget }) {
  const history = useResource(() => listBroadcasts(target))
  /** Cambia al actualizar: los resultados también cambian a quién se puede enviar. */
  const [version, setVersion] = useState(0)
  const [message, setMessage] = useState('')
  const historyRef = useRef<HTMLHeadingElement>(null)
  const copy = COPY[target.kind]
  const shipment = history.data?.shipment

  const refresh = () => {
    history.reload()
    setVersion((value) => value + 1)
  }

  const sent = ({ created, skipped }: { created: number; skipped: number }) => {
    const left =
      skipped === 0
        ? ''
        : skipped === 1
          ? ' 1 cliente quedó fuera porque ya no podía recibir el mensaje.'
          : ` ${skipped} clientes quedaron fuera porque ya no podían recibir el mensaje.`
    setMessage(`Se está enviando ${copy.noun} a ${customersText(created)}.${left}`)
    refresh()
    // El botón de enviar desaparece: el foco pasa al resultado.
    requestAnimationFrame(() => historyRef.current?.focus())
  }

  return (
    <div className={listStyles.page}>
      <PageHeader title={copy.title} back={copy.back}>
        <p className={listStyles.count}>
          {target.kind === 'INVITATION'
            ? 'Pregunta por WhatsApp a tus clientes si quieren saber cuando llega un cargamento. Cada uno recibe la invitación una sola vez.'
            : shipment
              ? `Cargamento del ${formatShortDate(shipment.date)}: ${shipment.lines.map((line) => line.product).join(', ')}.`
              : 'Aviso por WhatsApp a los clientes que aceptaron recibirlo.'}
        </p>
      </PageHeader>

      <p className={flashStyles.flash} role="status">
        {message && (
          <>
            <CheckCircle weight="bold" aria-hidden="true" />
            <span>{message}</span>
          </>
        )}
      </p>

      <LoadState resource={history}>
        {({ results }) => (
          <>
            <section className={styles.section} aria-labelledby="broadcast-history">
              <div className={styles.header}>
                <h2 id="broadcast-history" ref={historyRef} tabIndex={-1} className={styles.title}>
                  Envíos anteriores
                </h2>
                {results.length > 0 && (
                  <Button variant="ghost" onClick={refresh} busy={history.refreshing} busyLabel="Actualizando…">
                    <ArrowClockwise aria-hidden="true" />
                    Actualizar
                  </Button>
                )}
              </div>
              {results.length === 0 ? (
                <p className={styles.muted}>Todavía no envías {copy.noun}.</p>
              ) : (
                <ol className={styles.sends} aria-labelledby="broadcast-history">
                  {results.map((result) => (
                    <Send key={result.id} result={result} />
                  ))}
                </ol>
              )}
            </section>

            {shipment?.voided_at ? (
              <EmptyState icon={Prohibit} title="Este cargamento está anulado">
                Ya no se puede avisar a los clientes.
              </EmptyState>
            ) : (
              <Composer target={target} version={version} onSent={sent} onFailed={refresh} />
            )}
          </>
        )}
      </LoadState>
    </div>
  )
}

/** Un envío con su resultado: el texto y el icono dicen el estado, no solo el color. */
function Send({ result }: { result: BroadcastResult }) {
  return (
    <li className={styles.send}>
      <p className={styles.sendDate}>
        <time dateTime={result.created_at}>{formatDateTime(result.created_at)}</time>
        {` · ${customersText(result.total)}`}
      </p>
      <p className={styles.counts}>
        <Tag tone="success" icon={Checks}>{`Llegó a ${result.reached}`}</Tag>
        <Tag tone="info" icon={Clock}>{`En camino ${result.on_the_way}`}</Tag>
        <Tag tone={result.failed ? 'danger' : 'neutral'} icon={WarningCircle}>{`No llegó a ${result.failed}`}</Tag>
      </p>
      {result.simulated && <p className={styles.muted}>Envío simulado: no salió de este equipo.</p>}
      {result.failures.length > 0 && (
        <details className={styles.details}>
          <summary>Ver a quiénes no llegó</summary>
          <ul className={styles.people}>
            {result.failures.map((failure) => (
              <li key={failure.id}>
                {failure.customer === null ? failure.name : <Link to={`/clientes/${failure.customer}`}>{failure.name}</Link>}
                {`: ${failure.reason}`}
              </li>
            ))}
          </ul>
        </details>
      )}
    </li>
  )
}

/** Filtros en la dirección: `?comuna=TEMUCO&producto=3&desde=2026-12-01&hasta=2026-12-31`. */
const PARAMS: Record<keyof BroadcastFilters, string> = {
  commune: 'comuna',
  product: 'producto',
  last_order_from: 'desde',
  last_order_to: 'hasta',
}

function useFilters() {
  const [params, setParams] = useSearchParams()
  const filters = Object.fromEntries(
    Object.entries(PARAMS).map(([name, param]) => [name, params.get(param) ?? '']),
  ) as BroadcastFilters
  const update = (changes: Partial<BroadcastFilters>) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        for (const [name, value] of Object.entries(changes)) {
          const param = PARAMS[name as keyof BroadcastFilters]
          if (value) next.set(param, value)
          else next.delete(param)
        }
        return next
      },
      { replace: true },
    )
  const clear = () => update({ commune: '', product: '', last_order_from: '', last_order_to: '' })
  return { filters, update, clear, active: Object.values(filters).some(Boolean) }
}

const CONNECTION_ERROR =
  'No se pudo confirmar el envío. Revisa los envíos anteriores: si no aparece, inténtalo de nuevo. Nadie recibe el mismo mensaje dos veces.'

function Composer({
  target,
  version,
  onSent,
  onFailed,
}: {
  target: BroadcastTarget
  version: number
  onSent: (result: { created: number; skipped: number }) => void
  onFailed: () => void
}) {
  const { filters, update, clear, active } = useFilters()
  const products = useResource(() => listProducts())
  const preview = useResource(() => previewBroadcast(target, filters), JSON.stringify([filters, version]))
  const [confirming, setConfirming] = useState(false)
  const [sending, setSending] = useState(false)
  const [problem, setProblem] = useState('')
  const fieldId = useId()

  const { data } = preview
  const failure = preview.status === 'error' && !preview.refreshing ? preview.error : null
  const rangeError = failure instanceof ApiError ? failure.fieldErrors.last_order_to?.[0] : undefined
  const ready = preview.status === 'ready' && !preview.refreshing
  const count = data?.recipients.length ?? 0
  const change = (changes: Partial<BroadcastFilters>) => {
    setProblem('')
    update(changes)
  }

  const send = async () => {
    setConfirming(false)
    if (!data || !ready) return
    setProblem('')
    setSending(true)
    try {
      onSent(await sendBroadcast(target, filters, data.recipients.map((recipient) => recipient.id)))
    } catch (reason) {
      setProblem(reason instanceof ApiError ? reason.message : CONNECTION_ERROR)
      onFailed()
    }
    setSending(false)
  }

  return (
    <>
      {data && (
        <section className={styles.section} aria-labelledby="broadcast-message">
          <h2 id="broadcast-message" className={styles.title}>
            Mensaje
          </h2>
          <blockquote className={styles.message}>
            <p className={styles.messageText}>{data.text}</p>
            <p className={styles.messageButton}>Botón: {data.button}</p>
          </blockquote>
          <p className={styles.muted}>Cada cliente lo recibe con su nombre.</p>
        </section>
      )}

      <section className={styles.section} aria-labelledby="broadcast-recipients">
        <h2 id="broadcast-recipients" className={styles.title}>
          Destinatarios
        </h2>
        <search className={styles.filters} aria-label="Filtrar destinatarios">
          <div className={formStyles.pair}>
            <Field id={`${fieldId}-commune`} name="commune" label="Comuna">
              {(control) => (
                <select {...control} disabled={sending} value={filters.commune} onChange={(event) => change({ commune: event.target.value })}>
                  <option value="">Todas</option>
                  {COMMUNES.map((commune) => (
                    <option key={commune.value} value={commune.value}>
                      {commune.label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field id={`${fieldId}-product`} name="product" label="Compró el producto">
              {(control) => (
                <select {...control} disabled={sending} value={filters.product} onChange={(event) => change({ product: event.target.value })}>
                  <option value="">Cualquiera</option>
                  {(products.data ?? []).map((product) => (
                    <option key={product.id} value={product.id}>
                      {product.label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
          <div className={`${formStyles.pair} ${styles.dates}`}>
            <Field id={`${fieldId}-from`} name="last_order_from" label="Último pedido desde">
              {(control) => (
                <input
                  {...control}
                  type="date"
                  disabled={sending}
                  value={filters.last_order_from}
                  onChange={(event) => change({ last_order_from: event.target.value })}
                />
              )}
            </Field>
            <Field id={`${fieldId}-to`} name="last_order_to" label="Último pedido hasta" error={rangeError}>
              {(control) => (
                <input
                  {...control}
                  type="date"
                  disabled={sending}
                  value={filters.last_order_to}
                  onChange={(event) => change({ last_order_to: event.target.value })}
                />
              )}
            </Field>
          </div>
        </search>

        <p className={styles.count} role="status">
          {ready &&
            (count === 0
              ? 'Ningún cliente recibirá el mensaje'
              : `${customersText(count)} recibirá${count === 1 ? '' : 'n'} ${COPY[target.kind].noun}`)}
        </p>

        {rangeError ? null : failure ? (
          <LoadError error={failure} onRetry={preview.reload} />
        ) : !data ? (
          <LoadingState />
        ) : (
          <Recipients kind={target.kind} preview={data} filtered={active} onClear={clear} />
        )}

        <p className={styles.problem} role="alert">
          {problem}
        </p>
        {count > 0 && !failure && (
          <Button
            className={styles.submit}
            disabled={!ready}
            busy={sending}
            busyLabel="Enviando…"
            onClick={() => {
              setProblem('')
              setConfirming(true)
            }}
          >
            <PaperPlaneTilt weight="bold" aria-hidden="true" />
            Enviar a {customersText(count)}
          </Button>
        )}
      </section>

      <ConfirmDialog
        open={confirming}
        title={COPY[target.kind].confirm(count)}
        confirmLabel={`Enviar a ${customersText(count)}`}
        tone="danger"
        cancelLabel="No enviar"
        onConfirm={() => void send()}
        onCancel={() => setConfirming(false)}
      >
        <p>Una vez enviado no se puede deshacer. Meta cobra cada mensaje entregado.</p>
      </ConfirmDialog>
    </>
  )
}

const EXCLUDED: Record<BroadcastTarget['kind'], [ExclusionReason, string][]> = {
  SHIPMENT: [
    ['ALREADY_SENT', 'Ya se les envió este aviso'],
    ['UNSET', 'No han dicho si quieren recibir avisos'],
    ['WITHDRAWN', 'Se dieron de baja'],
    ['LIMITED', 'Meta limitó sus mensajes; se puede reintentar después de 24 horas'],
  ],
  INVITATION: [
    ['ALREADY_SENT', 'Ya se les envió la invitación'],
    ['GRANTED', 'Ya aceptan los avisos'],
    ['WITHDRAWN', 'Se dieron de baja'],
    ['LIMITED', 'Meta limitó sus mensajes; se puede reintentar después de 24 horas'],
  ],
}

function Recipients({
  kind,
  preview,
  filtered,
  onClear,
}: {
  kind: BroadcastTarget['kind']
  preview: BroadcastPreview
  filtered: boolean
  onClear: () => void
}) {
  const { recipients, excluded } = preview
  const reasons = EXCLUDED[kind].filter(([reason]) => excluded[reason])
  return (
    <>
      {recipients.length > 0 ? (
        <details className={styles.details} open>
          <summary>Lista de destinatarios</summary>
          <ul className={styles.people} aria-label="Destinatarios">
            {recipients.map((recipient) => (
              <li key={recipient.id}>
                {recipient.name} <span className={styles.muted}>· {communeLabel(recipient.commune)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : (
        <NoRecipients kind={kind} excluded={excluded} filtered={filtered} onClear={onClear} />
      )}
      {reasons.length > 0 && (
        <div>
          <p className={styles.muted}>Quedan fuera:</p>
          <ul className={styles.excluded}>
            {reasons.map(([reason, label]) => (
              <li key={reason}>{`${label}: ${excluded[reason]}`}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

/** Explica por qué no hay a quién enviar y ofrece la salida útil. */
function NoRecipients({
  kind,
  excluded,
  filtered,
  onClear,
}: {
  kind: BroadcastTarget['kind']
  excluded: BroadcastPreview['excluded']
  filtered: boolean
  onClear: () => void
}) {
  if (filtered) {
    return (
      <EmptyState
        icon={Funnel}
        title="Nadie más con estos filtros"
        action={
          <Button variant="secondary" onClick={onClear}>
            Quitar filtros
          </Button>
        }
      >
        Ningún cliente que cumpla estos filtros puede recibir el mensaje.
      </EmptyState>
    )
  }
  if (kind === 'INVITATION') {
    return (
      <EmptyState icon={CheckCircle} title="No queda nadie por invitar">
        Cuando registres un cliente nuevo, podrás invitarlo desde aquí.
      </EmptyState>
    )
  }
  if (excluded.ALREADY_SENT || excluded.LIMITED) {
    return (
      <EmptyState icon={CheckCircle} title="No queda nadie por avisar">
        Ya enviaste este aviso a los clientes que aceptan recibirlo.
      </EmptyState>
    )
  }
  return (
    <EmptyState
      icon={Users}
      title="Ningún cliente acepta avisos todavía"
      action={
        <ButtonLink to="/clientes/invitacion" variant="secondary">
          Invitar a recibir avisos
        </ButtonLink>
      }
    >
      Invítalos por WhatsApp, o marca la casilla en la ficha de quienes te lo pidan.
    </EmptyState>
  )
}
