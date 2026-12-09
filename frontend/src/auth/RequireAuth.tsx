import type { ReactNode } from 'react'
import { Navigate } from 'react-router'
import { ConnectionErrorScreen, LoadingScreen } from '../components/StatusScreen'
import { LOGIN_PATH } from '../lib/api'
import { useAuth } from './AuthContext'

/** Muestra el contenido solo con una sesión válida; si no, la pantalla de ingreso. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { state, retry } = useAuth()

  switch (state.status) {
    case 'loading':
      return <LoadingScreen />
    case 'error':
      return <ConnectionErrorScreen onRetry={retry} />
    case 'anonymous':
      return <Navigate to={LOGIN_PATH} replace />
    case 'authenticated':
      return children
  }
}
