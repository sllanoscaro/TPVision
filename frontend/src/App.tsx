import { Route, Routes } from 'react-router'
import { RequireAuth } from './auth/RequireAuth'
import { AppShell } from './components/AppShell'
import { LOGIN_PATH } from './lib/api'
import { CustomerFormPage } from './pages/customers/CustomerFormPage'
import { CustomersPage } from './pages/customers/CustomersPage'
import { HomePage } from './pages/HomePage'
import { InventoryPage } from './pages/inventory/InventoryPage'
import { LoginPage } from './pages/LoginPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { OrderDetailPage } from './pages/orders/OrderDetailPage'
import { OrderFormPage } from './pages/orders/OrderFormPage'
import { OrdersPage } from './pages/orders/OrdersPage'
import { SectionPage } from './pages/SectionPage'
import { UPCOMING_SECTIONS } from './sections'

export function App() {
  return (
    <Routes>
      <Route path={LOGIN_PATH} element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<HomePage />} />
        <Route path="pedidos" element={<OrdersPage />} />
        <Route path="pedidos/nuevo" element={<OrderFormPage />} />
        <Route path="pedidos/:id" element={<OrderDetailPage />} />
        <Route path="pedidos/:id/editar" element={<OrderFormPage />} />
        <Route path="clientes" element={<CustomersPage />} />
        <Route path="clientes/nuevo" element={<CustomerFormPage />} />
        <Route path="clientes/:id" element={<CustomerFormPage />} />
        <Route path="inventario" element={<InventoryPage />} />
        {UPCOMING_SECTIONS.map((section) => (
          <Route key={section.path} path={section.path} element={<SectionPage section={section} />} />
        ))}
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
