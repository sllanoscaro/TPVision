import { ArrowClockwise, CheckCircle, ClockCountdown, LinkBreak, WarningCircle, WhatsappLogo } from '@phosphor-icons/react'
import type { Icon } from '@phosphor-icons/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { Button } from '../../components/Button'
import { LoadingScreen } from '../../components/StatusScreen'
import { formatCLP } from '../../lib/format'
import { anotherOrder, getLinkState, PUBLIC_ORDER_PATH } from '../../lib/publicOrder'
import type { LinkState } from '../../lib/publicOrder'
import { PublicOrderForm } from './PublicOrderForm'
import styles from './PublicOrder.module.css'

/**
 * Formulario de pedido que el cliente abre desde WhatsApp. Es pública: el token
 * va después de «#» en el enlace y es lo único que da acceso.
 */
export function PublicOrderPage() {
  const token = useLocation().hash.slice(1)
  // Con otro token se parte de cero.
  return <LinkPage key={token} token={token} />
}

function LinkPage({ token }: { token: string }) {
  const [state, setState] = useState<LinkState | null>(null)
  const [failed, setFailed] = useState(false)
  const [retrying, setRetrying] = useState(false)

  const load = useCallback(async () => {
    try {
      setState(await getLinkState(token))
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [token])

  useEffect(() => {
    void load()
  }, [load])

  const retry = async () => {
    setRetrying(true)
    await load()
    setRetrying(false)
  }

  if (failed) {
    return (
      <Layout title="No se pudo cargar el formulario" icon={WarningCircle} contactUrl="">
        <p>Revisa tu conexión a internet e inténtalo de nuevo.</p>
        <Button onClick={() => void retry()} busy={retrying} busyLabel="Cargando…" block>
          <ArrowClockwise weight="bold" aria-hidden="true" />
          Reintentar
        </Button>
      </Layout>
    )
  }
  if (!state) return <LoadingScreen />
  if (state.status === 'open') {
    const { order_id: orderId } = state.form
    return (
      <Layout
        title={orderId === null ? 'Haz tu pedido' : `Corrige tu pedido #${orderId}`}
        lead="Te enviaremos el resumen por WhatsApp para que lo revises."
        contactUrl={state.contact_url}
      >
        <PublicOrderForm token={token} form={state.form} onState={setState} />
      </Layout>
    )
  }
  // `key`: al cambiar de situación, el título recibe el foco.
  return <Outcome key={state.status} token={token} state={state} onState={setState} />
}

type ClosedState = Exclude<LinkState, { status: 'open' }>

function Outcome({ token, state, onState }: { token: string; state: ClosedState; onState: (state: LinkState) => void }) {
  if (state.status === 'used') {
    const { order } = state
    const title = !order
      ? 'Ya usaste este enlace'
      : state.correction
        ? `Guardamos tu pedido #${order.id}`
        : `Recibimos tu pedido #${order.id}`
    return (
      <Layout title={title} icon={CheckCircle} contactUrl={state.contact_url}>
        {order && (
          <p className={styles.total}>
            Total: <strong className="tabular">{formatCLP(order.total)}</strong>
          </p>
        )}
        <p>Vuelve a WhatsApp y revisa el resumen que te enviamos. Si está bien, toca «Es correcto».</p>
        {state.can_order_again && <AnotherOrder token={token} onState={onState} />}
      </Layout>
    )
  }
  const { icon, title, text } = MESSAGES[state.status]
  return (
    <Layout title={title} icon={icon} contactUrl={state.contact_url}>
      <p>{text}</p>
    </Layout>
  )
}

const MESSAGES: Record<Exclude<ClosedState['status'], 'used'>, { icon: Icon; title: string; text: string }> = {
  expired: {
    icon: ClockCountdown,
    title: 'Este enlace venció',
    text: 'Escríbenos de nuevo por WhatsApp, en la misma conversación, y te enviaremos otro.',
  },
  unknown: {
    icon: LinkBreak,
    title: 'Este enlace no es válido',
    text: 'Ábrelo desde el botón del mensaje de WhatsApp. Si lo copiaste, revisa que esté completo.',
  },
  unavailable: {
    icon: WarningCircle,
    title: 'Por ahora no puedes pedir por aquí',
    text: 'No registramos ningún cambio.',
  },
  changed: {
    icon: WarningCircle,
    title: 'Tu pedido cambió',
    text: 'Este enlace ya no sirve para corregirlo. Vuelve a WhatsApp y toca «Corregir» en el resumen más reciente.',
  },
  closed: {
    icon: WarningCircle,
    title: 'Este pedido ya no se puede corregir aquí',
    text: 'Ya no está pendiente, así que no registramos ningún cambio.',
  },
}

function AnotherOrder({ token, onState }: { token: string; onState: (state: LinkState) => void }) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  const start = async () => {
    setBusy(true)
    setFailed(false)
    try {
      const result = await anotherOrder(token)
      if ('token' in result) navigate({ pathname: PUBLIC_ORDER_PATH, hash: result.token })
      else onState(result.state)
    } catch {
      setFailed(true)
    }
    setBusy(false)
  }

  return (
    <>
      <Button variant="secondary" onClick={() => void start()} busy={busy} busyLabel="Abriendo…" block>
        Hacer otro pedido
      </Button>
      <p role="alert" className={styles.alert}>
        {failed && 'No se pudo abrir. Revisa tu conexión e inténtalo de nuevo.'}
      </p>
    </>
  )
}

/** Título, contenido y, siempre al final, el contacto del administrador. */
function Layout({
  title,
  lead,
  icon: IconComponent,
  contactUrl,
  children,
}: {
  title: string
  lead?: string
  icon?: Icon
  contactUrl: string
  children: ReactNode
}) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    document.title = title
    heading.current?.focus()
  }, [title])

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        {IconComponent && <IconComponent className={styles.icon} aria-hidden="true" />}
        <h1 ref={heading} tabIndex={-1} className={styles.title}>
          {title}
        </h1>
        {lead && <p className={styles.lead}>{lead}</p>}
      </header>
      {children}
      {contactUrl && (
        <footer className={styles.footer}>
          <p>¿Tienes dudas o necesitas otra cosa?</p>
          <a href={contactUrl} className={styles.contact} rel="noreferrer">
            <WhatsappLogo weight="bold" aria-hidden="true" />
            Escríbenos por WhatsApp
          </a>
        </footer>
      )}
    </main>
  )
}
