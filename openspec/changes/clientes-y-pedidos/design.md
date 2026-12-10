# Design

## Context

Motivación y alcance en `proposal.md`; comportamiento esperado en `specs/customers`, `specs/products` y `specs/orders`.

Estado actual:

- **Backend:** Django 6.1 + DRF con una sola app (`accounts`). Todo endpoint bajo `/api/` exige sesión y correo autorizado por el permiso por defecto `accounts.permissions.IsAllowedUser` (401 sin sesión, 403 sin autorización). La zona horaria es `America/Santiago`.
- **Base de datos:** PostgreSQL 19, sin tablas de negocio.
- **Frontend:** React 19 + TypeScript, con React Router en modo declarativo (`<Routes>`). Usa el helper `request()` de `src/lib/api.ts`, que lanza `ServerUnavailableError` ante fallas, y la pantalla de estado `StatusScreen`. Los tokens CSS (`src/styles/tokens.css`) definen un tema oscuro y sus contrastes se verifican en `tokens.test.ts`. Los iconos son de Phosphor.
- **Navegación:** `sections.ts` declara las secciones. Las que no están en la página de inicio se muestran con `SectionPage` ("disponible próximamente").
- **Restricciones:** un solo usuario (el administrador), que usa la app sobre todo desde el teléfono. La demo local es el 21 de diciembre de 2026.

## Goals / Non-Goals

**Goals:**
- Que las reglas de negocio (celular único, transiciones, edición según el estado, total no negativo) se hagan cumplir en el backend, con restricciones de base de datos donde sea posible. El frontend las refleja, pero no es la fuente de verdad.
- Dejar el modelo listo para REQ-02 a REQ-05 sin migraciones de datos: precio por línea, peso por producto, historial de eventos, fechas de creación y de entrega real.
- Pantallas usables con una mano en 360 px, accesibles con teclado y lector de pantalla.

**Non-Goals:**
- Importar los clientes desde el Excel actual. Se registran a mano: son cerca de 50.
- Paginación, ordenamiento configurable y exportación de datos.
- Edición concurrente desde varios dispositivos, más allá de evitar estados inconsistentes.
- Modo sin conexión.

## Decisions

### 1. Tres apps de Django, una por capability

`customers`, `products` y `orders`. Cada una agrupa sus modelos, serializadores, vistas y pruebas, en paralelo a las specs. `orders` depende de las otras dos y ninguna depende de `orders`.

*Alternativa:* una sola app `ventas`. Es más simple al principio, pero mezcla tres specs que crecerán por separado (inventario sobre `products`, WhatsApp sobre `orders`).

### 2. Modelo de datos

```
 Customer                     Product                    DeliverySettings (fila única)
 - id                         - id                       - delivery_fee  int >= 0
 - name                       - brand                    - updated_at
 - name_search (sin tildes)   - weight_kg  decimal(5,2)
 - phone  UNIQUE              - unit_price int > 0
 - address                    - is_active
 - commune (TEMUCO | PLC)     UNIQUE(lower(trim(brand)), weight_kg)
 - weekday_from/to  (null)
 - weekend_from/to  (null)
 - is_active
 - created_at / updated_at
        |  1                         |  1
        |                            |
        |  N                         |  N
 Order -+-----------------< OrderLine >-+
 - id                         - order    FK CASCADE
 - customer  FK PROTECT       - product  FK PROTECT
 - address, commune           - quantity int > 0
 - delivery_date (null)       - unit_price int > 0  (copiado del producto)
 - window_from/to (null)      UNIQUE(order, product)
 - delivery_fee  int >= 0
 - adjustment    int          OrderEvent  (solo inserción)
 - is_paid                    - order  FK CASCADE
 - status                     - kind: STATUS_CHANGE | BAGS_ADDED
 - created_at                 - from_status, to_status (null)
 - delivered_at (null)        - detail  JSON (bolsas agregadas)
                              - created_at
```

- **Montos:** son enteros en pesos chilenos, porque el CLP no usa decimales.
- **Peso:** se guarda como `Decimal` para admitir bolsas de 15,5 kg.
- **Restricciones de base de datos:**
  - `CheckConstraint` para cantidades y precios mayores que cero, y para que las franjas cumplan `from < to`.
  - `UniqueConstraint` para el celular, el par producto–marca–peso y el par pedido–producto.
- **Integridad:** `PROTECT` en las claves foráneas hacia el cliente y el producto. Así, eliminar un cliente o producto que ya se usó falla en la base de datos y no solo en la vista.
- **Totales:** subtotal, bolsas y total no se guardan. Se calculan con anotaciones (`Sum(F("quantity") * F("unit_price"))`), para que nunca queden desincronizados. Con el volumen esperado (cientos de pedidos), el costo es despreciable.
- **Cargo por despacho:** `DeliverySettings` es una fila única (`pk=1`, creada en una migración de datos con $0) para que el administrador cambie el valor desde la app. *Alternativa descartada:* una variable de `.env`, que exigiría reiniciar el backend.

### 3. Celular normalizado en el backend, sin dependencias nuevas

Una función `normalize_cl_mobile()`:

1. quita todo lo que no sea dígito;
2. quita el prefijo `56` si queda con 11 dígitos;
3. exige 9 dígitos que empiecen con `9`;
4. devuelve `+569XXXXXXXX`.

Se aplica en el serializador al registrar y editar, y también en la búsqueda. *Alternativa:* la librería `phonenumbers`. Es más completa, pero agrega una dependencia para validar un solo formato.

El duplicado lo detecta la restricción `UNIQUE`, que también cubre las solicitudes simultáneas. La vista traduce el `IntegrityError` en un error del campo `phone` que incluye el id, el nombre y el estado activo del cliente existente. Con eso el frontend puede enlazarlo u ofrecer reactivarlo.

### 4. Búsqueda sin tildes con una columna normalizada

`name_search` guarda el nombre en minúsculas y sin tildes (`unicodedata.normalize("NFKD")`), y se recalcula en `save()`. La búsqueda usa `name_search__contains` sobre el texto normalizado de la misma forma. Si el texto buscado parece un celular, la búsqueda filtra por `phone` normalizado. *Alternativa:* la extensión `unaccent` de PostgreSQL con `django.contrib.postgres`. Funciona bien, pero agrega una extensión y una migración que no se justifican para cerca de 50 clientes.

### 5. Máquina de estados en un módulo de servicio

`orders/services.py` concentra las reglas:

```
TRANSITIONS = {
  PENDING:     {CONFIRMED, CANCELLED},
  CONFIRMED:   {OUT_FOR_DELIVERY, CANCELLED},
  OUT_FOR_DELIVERY: {DELIVERED, RESCHEDULED},
  RESCHEDULED: {CONFIRMED},
  DELIVERED:   {},          # solo FINALIZED, automático
  FINALIZED:   {}, CANCELLED: {},
}
```

- **Transacción y bloqueo:** cada operación (`transition`, `set_paid`, `update_order`) corre en `transaction.atomic()` con `select_for_update()` sobre el pedido. Así, dos solicitudes simultáneas no pueden saltarse una regla.
- **Validaciones:**
  - `CONFIRMED` exige fecha y franja.
  - `CANCELLED` exige que el pedido no esté pagado.
  - `DELIVERED` guarda `delivered_at = now()`.
  - Tras `DELIVERED` o `set_paid(True)`, si el pedido está entregado y pagado, se encadena `FINALIZED`.
- **Historial:** cada transición inserta un `OrderEvent`, también las automáticas.
- **Edición según el estado:** `update_order` compara las líneas nuevas con las existentes. En `OUT_FOR_DELIVERY` acepta solo líneas nuevas o cantidades mayores, rechaza cualquier otro campo y registra un evento `BAGS_ADDED` con el detalle. En `RESCHEDULED` acepta solo fecha y franja.

*Alternativa:* una librería de máquinas de estado (`django-fsm`). Agrega una dependencia y el estado protegido complica las pruebas, para siete estados que caben en un diccionario.

### 6. API REST

Todo queda bajo `/api/`, con el permiso por defecto, JSON y mensajes de error en español.

| Método y ruta | Uso |
| :--- | :--- |
| `GET/POST /api/customers/`, `GET/PATCH/DELETE /api/customers/{id}/` | `?q=` busca por nombre o celular; `?include_inactive=1` incluye los desactivados. `DELETE` responde 409 si el cliente tiene pedidos. |
| `GET/POST /api/products/`, `GET/PATCH/DELETE /api/products/{id}/` | Igual que clientes; `?active=1` para el formulario de pedidos. |
| `GET/POST /api/orders/`, `GET/PATCH /api/orders/{id}/` | `?status=A,B&from=YYYY-MM-DD&to=YYYY-MM-DD`; `?customer={id}` para los pedidos recientes en la ficha del cliente. No hay `DELETE` (405). `POST` y `PATCH` reciben las líneas anidadas. |
| `POST /api/orders/{id}/transition/` | `{ "to": "CONFIRMED" }`. Responde 409 si la transición no está permitida. |
| `POST /api/orders/{id}/payment/` | `{ "is_paid": true }` |
| `GET/PUT /api/settings/delivery-fee/` | Valor fijo del cargo por despacho. |

- **Respuesta de un pedido:** incluye `subtotal`, `bags`, `total`, `allowed_transitions` y `editable_fields`. El frontend muestra solo las acciones posibles sin duplicar las reglas.
- **Errores:** 400 por validación de campos (formato estándar de DRF), 409 por reglas de estado o de integridad.
- **Precio de las líneas:** sale siempre del producto en el servidor. El frontend no lo envía, para que nadie pueda fijar un precio a mano.
- **Orden de la lista:** por fecha de entrega ascendente, con los pedidos sin fecha al final, y luego por creación descendente.

*Alternativa:* `PATCH status` directamente. Es más genérico, pero mezcla edición con transiciones y dificulta los errores 409 específicos.

### 7. Frontend: rutas y obtención de datos

Cada pantalla tiene su propia dirección (enlaces directos y botón atrás predecibles):

```
/clientes              lista + busqueda           /pedidos               lista + filtros
/clientes/nuevo        formulario                 /pedidos/nuevo         formulario
/clientes/:id          editar + pedidos recientes /pedidos/:id           detalle + acciones + historial
/inventario            catalogo (+ dialogo)       /pedidos/:id/editar    formulario
```

- **Navegación:** `sections.ts` marca qué secciones ya están implementadas, y `App.tsx` deja de pasar Pedidos, Clientes e Inventario por `SectionPage`.
- **Llamadas al backend:** se agregan módulos `src/lib/customers.ts`, `products.ts` y `orders.ts` sobre `request()`, junto con un hook `useResource()` que maneja carga, error y recarga. El componente `LoadState` muestra la carga y, si falla, `LoadError` con un botón para reintentar, dentro de la pantalla: la cabecera y la navegación siguen visibles. `StatusScreen` queda para los estados de pantalla completa (sesión y servidor caído). No se agrega una librería de datos (TanStack Query, por ejemplo): con un usuario y pocas pantallas no compensa. Si REQ-03 o REQ-04 la requieren, se evaluará entonces.
- **Filtros:** los de la lista de pedidos viven en la URL (`useSearchParams`), así se conservan al volver desde el detalle.
- **Formato:** montos con `Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP" })` y fechas con `Intl.DateTimeFormat("es-CL")`, en funciones de `src/lib/format.ts`.
- **Sugerencia de franja:** una función pura `suggestWindow(customer, date)` decide entre día laboral (lunes a viernes) y fin de semana. Se ejecuta en el frontend porque es solo una sugerencia; el backend valida la franja final.
- **Total en el formulario:** se calcula en vivo mientras el administrador edita. El valor que se guarda es el que devuelve el backend.

### 8. Diseño de pantallas (UI/UX)

Se aplican las pautas de ui-ux-pro-max sobre el sistema visual existente (tema oscuro, tarjetas, Outfit, Phosphor). El sistema no se reemplaza.

**Lista de pedidos**

```
 +--------------------------------------+
 | Pedidos            [$ Despacho] [+]  |   <- [+] "Nuevo pedido" es la accion primaria
 | [Todos][Pendiente][Confirmado]...  > |   <- chips de estado (envuelven en varias lineas)
 | Entrega: [desde] [hasta]             |
 +--------------------------------------+
 | Maria Jose Perez        (o) Confirm. |   <- insignia: icono + texto, no solo color
 | Padre Las Casas - jue 12 - 18-21 h   |
 | 15 bolsas              $69.500  Pag. |
 +--------------------------------------+
 | ...                                  |
```

- En teléfono la lista es de tarjetas. Desde 768 px pasa a una tabla con las mismas columnas, para que no haya desplazamiento horizontal.
- Cada tarjeta es un solo enlace al detalle, con un área táctil de al menos 44 px.
- Los números usan cifras tabulares.

**Insignias de estado**

Cada estado tiene icono y texto, y el color solo refuerza. Se agregan tokens semánticos (`--color-success`, `--color-info`, `--color-warning` y sus versiones suaves) verificados en `tokens.test.ts` con contraste ≥ 4.5:1.

| Estado | Icono Phosphor |
| :--- | :--- |
| Pendiente | `Clock` |
| Confirmado | `CalendarCheck` |
| En reparto | `Truck` |
| Reprogramado | `ArrowCounterClockwise` |
| Entregado | `Package` |
| Finalizado | `CheckCircle` |
| Cancelado | `XCircle` |

**Detalle del pedido**

```
 +--------------------------------------+
 | < Pedidos     #124   (o) En reparto  |
 | Cliente, celular, direccion, comuna  |
 | Entrega: jue 12 dic, 18:00-21:00     |
 | Lineas:  10 x Pellet Sur 15 kg ...   |
 | Subtotal / Despacho / Ajuste / Total |
 | [ ] Pagado                           |
 | [ Marcar entregado ]    <- primaria  |
 | [ No se pudo entregar ] [Agregar bolsas]
 | Historial (linea de tiempo)          |
 +--------------------------------------+
```

- Solo hay una acción primaria, la siguiente transición natural. Las demás acciones son secundarias.
- "Cancelar pedido" usa el color de peligro, queda separada del resto y pide confirmación en un `<dialog>` nativo.
- Las transiciones que no se pueden deshacer (Entregado, Cancelado) también piden confirmación.
- Si al confirmar falta la fecha o la franja, el sistema abre el formulario de edición con el foco en la fecha de entrega y un aviso, en lugar de fallar en silencio.

**Formularios** (cliente, producto, pedido)

- Cada campo tiene una etiqueta visible y los obligatorios llevan marca.
- Los errores se muestran bajo el campo, enlazados con `aria-describedby`. Tras un envío fallido aparece un resumen enfocable con enlaces a cada campo con error.
- La validación corre al salir de cada campo, no en cada tecla.
- Teclados adecuados en el teléfono:
  - `type="tel"` para el celular;
  - `inputmode="numeric"` para cantidades y montos;
  - `type="date"` y `type="time"` nativos para la entrega.
- Los campos miden al menos 44 px de alto.
- El botón de guardar se deshabilita y muestra progreso mientras se envía, y un mensaje breve confirma el éxito.
- El formulario de pedido se ordena en bloques (`fieldset` con `legend`): Cliente, Entrega, Productos y Montos.
  - El bloque Montos muestra en vivo el subtotal, el despacho, el ajuste y el total.
  - "Agregar producto" suma una línea. El selector de producto excluye los productos ya elegidos.
  - El cliente se elige con un buscador por nombre o celular.

**Catálogo en Inventario**

Lista de tarjetas con marca, peso, precio y estado. El alta y la edición se hacen en un `<dialog>` con un formulario corto. Desactivar y reactivar está en el mismo diálogo.

**Estados vacíos**

Cada lista vacía explica qué hacer: por ejemplo, "Aún no hay clientes" con un botón "Registrar cliente". En el formulario de pedidos, un catálogo vacío lleva a Inventario.

### 9. Pruebas

- **Backend (pytest):**
  - normalización del celular (tabla de casos de la spec);
  - restricciones únicas, incluido el duplicado con un cliente desactivado;
  - todas las transiciones, válidas e inválidas;
  - finalización automática en los dos órdenes posibles;
  - cancelación con el pedido pagado;
  - reglas de edición en reparto y cálculo del total no negativo;
  - 401/403 en cada endpoint nuevo.
- **Frontend (Vitest + Testing Library):**
  - `suggestWindow` y los formateadores;
  - el formulario de pedido (total en vivo, errores del backend en sus campos);
  - las acciones del detalle según `allowed_transitions`;
  - los filtros en la URL.

## Risks / Trade-offs

- **[Riesgo] Plazo corto antes de la demo (21-12-2026).** → Las tareas se ordenan para tener primero un flujo completo de punta a punta: cliente, producto, pedido y estados. Las mejoras (tabla de escritorio, estados vacíos, resumen de errores) quedan al final.
- **[Riesgo] Confirmar sin validar el stock puede comprometer bolsas que no hay.** → La pantalla de confirmación recuerda revisar el stock. REQ-02 agregará la validación sobre la misma transición.
- **[Riesgo] Sin paginación, la lista de pedidos crecerá con el tiempo.** → Con el volumen del negocio (decenas de pedidos al mes) no es un problema para la demo. La API ya filtra por estado y por fecha, y agregar paginación después no cambia el contrato de los filtros.
- **[Trade-off] Los totales se calculan con anotaciones y no se guardan.** → Siempre son correctos, pero REQ-05 tendrá que agregarlos con consultas. Es aceptable con el volumen esperado.
- **[Riesgo] Números con formatos inesperados** (por ejemplo, con un `0` inicial antiguo). → Se rechazan con un mensaje claro y la normalización se cubre con pruebas. Si aparecen casos reales nuevos, se amplía la función.
- **[Trade-off] Reglas de estado expuestas como `allowed_transitions`.** → El frontend no las duplica, pero depende del backend para mostrar los botones. Es lo deseado, porque el backend es la fuente de verdad.

## Migration Plan

- Migraciones nuevas de las tres apps, más una migración de datos que crea `DeliverySettings` con $0. No se modifican tablas existentes.
- El trabajo se hace en la rama `feature/clientes-y-pedidos` desde `develop` (Gitflow), y se integra con `--no-ff` al terminar.
- **Reversión:** `migrate customers zero` / `products zero` / `orders zero`, o `docker compose down -v` en el entorno local.
