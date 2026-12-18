import { useCallback, useEffect, useRef, useState } from 'react'

export type Resource<T> = {
  status: 'loading' | 'error' | 'ready'
  data: T | undefined
  error: unknown
  /** Hay una recarga en curso mientras se siguen mostrando los datos anteriores. */
  refreshing: boolean
  reload: () => void
  /** Reemplaza los datos sin volver a pedirlos (por ejemplo, con la respuesta de una acción). */
  setData: (data: T) => void
}

type State<T> = Pick<Resource<T>, 'status' | 'data' | 'error' | 'refreshing'>

/**
 * Carga datos del backend con estados de carga, error y recarga.
 * Se vuelve a cargar cuando cambia `key` (por ejemplo, el texto de búsqueda).
 * Una respuesta que llega tarde no pisa a una más reciente.
 */
export function useResource<T>(load: () => Promise<T>, key = ''): Resource<T> {
  const loadRef = useRef(load)
  const [version, setVersion] = useState(0)
  const [state, setState] = useState<State<T>>({
    status: 'loading',
    data: undefined,
    error: null,
    refreshing: false,
  })

  useEffect(() => {
    loadRef.current = load
  })

  useEffect(() => {
    let current = true
    setState((previous) =>
      previous.data === undefined
        ? { status: 'loading', data: undefined, error: null, refreshing: false }
        : { ...previous, refreshing: true },
    )
    loadRef.current().then(
      (data) => {
        if (current) setState({ status: 'ready', data, error: null, refreshing: false })
      },
      (error: unknown) => {
        if (current) setState((previous) => ({ status: 'error', data: previous.data, error, refreshing: false }))
      },
    )
    return () => {
      current = false
    }
  }, [key, version])

  const reload = useCallback(() => setVersion((value) => value + 1), [])
  const setData = useCallback(
    (data: T) => setState({ status: 'ready', data, error: null, refreshing: false }),
    [],
  )

  return { ...state, reload, setData }
}
