import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router'
import { AuthProvider } from './auth/AuthContext'
import { LoadingScreen } from './components/StatusScreen'
import { PUBLIC_ORDER_PATH } from './lib/publicOrder'
import { PublicOrderPage } from './pages/public/PublicOrderPage'

// Aparte: el cliente que abre su enlace no descarga la aplicación completa.
const App = lazy(() => import('./App').then((module) => ({ default: module.App })))

/** La página de pedido es pública y no consulta la sesión; el resto la exige. */
export function Root() {
  return (
    <Routes>
      <Route path={PUBLIC_ORDER_PATH} element={<PublicOrderPage />} />
      <Route
        path="*"
        element={
          <Suspense fallback={<LoadingScreen />}>
            <AuthProvider>
              <App />
            </AuthProvider>
          </Suspense>
        }
      />
    </Routes>
  )
}
