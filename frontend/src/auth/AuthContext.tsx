import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import * as api from '../lib/api'
import type { User } from '../lib/api'

/** Motivo por el que se muestra la pantalla de ingreso a alguien que estaba dentro. */
export type AuthNotice = 'expired' | 'not_allowed' | 'logged_out'

export type AuthState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'anonymous'; notice?: AuthNotice }
  | { status: 'authenticated'; user: User }

type AuthContextValue = {
  state: AuthState
  /** Vuelve a consultar la sesión mostrando el estado de carga (botón Reintentar). */
  retry: () => void
  /** Comprueba la sesión sin interrumpir la pantalla; expulsa si expiró. */
  revalidate: () => void
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: 'loading' })
  const stateRef = useRef(state)
  useEffect(() => {
    stateRef.current = state
  }, [state])

  const applyResult = useCallback(async (result: api.MeResult, wasAuthenticated: boolean) => {
    if (result.status === 'authenticated') {
      setState({ status: 'authenticated', user: result.user })
    } else if (result.status === 'forbidden') {
      // El correo ya no está autorizado: se cierra la sesión que quedó abierta.
      await api.logout().catch(() => undefined)
      setState({ status: 'anonymous', notice: 'not_allowed' })
    } else {
      setState({ status: 'anonymous', notice: wasAuthenticated ? 'expired' : undefined })
    }
  }, [])

  const load = useCallback(async () => {
    setState({ status: 'loading' })
    try {
      await applyResult(await api.fetchMe(), false)
    } catch {
      setState({ status: 'error' })
    }
  }, [applyResult])

  const revalidate = useCallback(async () => {
    if (stateRef.current.status !== 'authenticated') return
    try {
      const result = await api.fetchMe()
      // Una respuesta tardía no debe pisar un cierre de sesión hecho mientras tanto.
      if (stateRef.current.status !== 'authenticated') return
      await applyResult(result, true)
    } catch {
      // Un corte momentáneo no expulsa a la persona; la próxima consulta lo resolverá.
    }
  }, [applyResult])

  const logout = useCallback(async () => {
    try {
      await api.logout()
      setState({ status: 'anonymous', notice: 'logged_out' })
    } catch {
      setState({ status: 'error' })
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  // Si una llamada de negocio responde 401/403, se comprueba la sesión (y se
  // muestra el ingreso si expiró o si la cuenta perdió el acceso).
  useEffect(() => {
    api.setUnauthorizedHandler(() => void revalidate())
    return () => api.setUnauthorizedHandler(() => undefined)
  }, [revalidate])

  // Al volver a la pestaña se comprueba que la sesión siga vigente.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible') void revalidate()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [revalidate])

  const value = useMemo<AuthContextValue>(
    () => ({
      state,
      retry: () => void load(),
      revalidate: () => void revalidate(),
      logout,
    }),
    [state, load, revalidate, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth debe usarse dentro de <AuthProvider>.')
  return context
}
