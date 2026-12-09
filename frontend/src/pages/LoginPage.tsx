import { CheckCircle, GoogleLogo, WarningCircle } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { Navigate, useSearchParams } from 'react-router'
import { useAuth } from '../auth/AuthContext'
import type { AuthNotice } from '../auth/AuthContext'
import { ConnectionErrorScreen, LoadingScreen } from '../components/StatusScreen'
import { startGoogleLogin } from '../lib/api'
import styles from './LoginPage.module.css'

type Message = { kind: 'error' | 'info'; text: string }

/** Mensajes para los códigos ?error= con que allauth vuelve desde Google. */
const ERROR_MESSAGES: Record<string, string> = {
  not_allowed: 'Esta cuenta de Google no tiene acceso. Ingresa con una cuenta autorizada.',
  email_not_verified:
    'El correo de esta cuenta de Google no está verificado. Usa una cuenta con el correo verificado.',
  cancelled: 'Cancelaste el ingreso con Google. No se inició la sesión.',
}
const GENERIC_ERROR = 'No se pudo iniciar la sesión con Google. Inténtalo de nuevo.'

const NOTICE_MESSAGES: Record<AuthNotice, Message> = {
  not_allowed: { kind: 'error', text: ERROR_MESSAGES.not_allowed },
  expired: { kind: 'info', text: 'Tu sesión expiró. Vuelve a ingresar.' },
  logged_out: { kind: 'info', text: 'Cerraste la sesión.' },
}

export function LoginPage() {
  const { state, retry } = useAuth()
  const [searchParams] = useSearchParams()
  const [redirecting, setRedirecting] = useState(false)

  // Si se vuelve desde Google con "Atrás", el navegador puede restaurar la
  // página desde caché con el botón aún deshabilitado.
  useEffect(() => {
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) setRedirecting(false)
    }
    window.addEventListener('pageshow', onPageShow)
    return () => window.removeEventListener('pageshow', onPageShow)
  }, [])

  if (state.status === 'loading') return <LoadingScreen />
  if (state.status === 'error') return <ConnectionErrorScreen onRetry={retry} />
  if (state.status === 'authenticated') return <Navigate to="/" replace />

  const errorCode = searchParams.get('error')
  const message: Message | null = errorCode
    ? { kind: 'error', text: ERROR_MESSAGES[errorCode] ?? GENERIC_ERROR }
    : state.notice
      ? NOTICE_MESSAGES[state.notice]
      : null

  const onContinue = () => {
    setRedirecting(true)
    startGoogleLogin()
  }

  return (
    <main className={styles.page}>
      <section className={styles.card} aria-labelledby="login-title">
        <div className={styles.brand}>
          <svg className={styles.logo} viewBox="0 0 32 32" aria-hidden="true">
            <path
              d="M16 5c1.5 4.5 7 7.4 7 13a7 7 0 0 1-14 0c0-3.3 1.8-5.4 3.6-7.2.3 2 1.3 3.4 2.6 4C14.6 11.6 15 8 16 5Z"
              fill="currentColor"
            />
          </svg>
          <h1 id="login-title" className={styles.title}>
            TPVision
          </h1>
          <p className={styles.subtitle}>Ingresa con tu cuenta de Google autorizada.</p>
        </div>

        <div className={styles.actions}>
          <button
            type="button"
            className={styles.google}
            onClick={onContinue}
            disabled={redirecting}
            aria-describedby={message ? 'login-message' : undefined}
          >
            <GoogleLogo weight="bold" aria-hidden="true" />
            {redirecting ? 'Redirigiendo a Google…' : 'Continuar con Google'}
          </button>

          {message && (
            <p
              id="login-message"
              className={message.kind === 'error' ? styles.error : styles.info}
              role={message.kind === 'error' ? 'alert' : 'status'}
            >
              {message.kind === 'error' ? (
                <WarningCircle aria-hidden="true" />
              ) : (
                <CheckCircle aria-hidden="true" />
              )}
              <span>{message.text}</span>
            </p>
          )}
        </div>
      </section>
    </main>
  )
}
