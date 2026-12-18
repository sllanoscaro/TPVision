# Design

## Context

La motivación y el alcance están en `proposal.md`. El comportamiento esperado está en `specs/inventory` y en los deltas de `specs/orders` y `specs/products`.

Estado actual:

- **Backend:** Django + DRF con las apps `accounts`, `customers`, `products`, `orders`, `geo` y `dispatch`.
  - `orders/services.py` concentra la máquina de estados. Cada operación corre en `transaction.atomic()` con el pedido bloqueado (`_lock()`, `select_for_update`).
  - Los rechazos usan `OrderConflict(message, code)`, que la vista traduce a 409 `{detail, code}`.
  - El historial es `OrderEvent`, inmutable, con los tipos `STATUS_CHANGE` y `BAGS_ADDED` y un campo `detail` JSON.
  - `update_order()` ya distingue las líneas actuales de las nuevas y calcula las bolsas agregadas en reparto (`_replace_lines`).
  - `dispatch` pasa pedidos a En reparto, Entregado o Reprogramado solo a través de `orders.services.transition()`.
- **Productos:** `Product` es solo catálogo. `OrderLine.product` usa `PROTECT`, y `ProductViewSet.destroy` traduce el `ProtectedError` en un 409 `used_in_orders`.
- **Lista de pedidos:** `Order.objects.with_totals()` anota `subtotal`, `bags` y `total` con `Sum` sobre `lines`. Admite los filtros `?status=`, `?from=`, `?to=` y `?customer=`.
- **Frontend:** React 19 + TypeScript, con `request()` y `useResource()` en `src/lib/` y componentes compartidos (`Dialog`, `ConfirmDialog`, `Field`, `ErrorSummary`, `LoadState`, `EmptyState`, `Tag`).
  - Tema oscuro con tokens verificados, entre ellos `--color-warning` y `--color-danger`. Iconos Phosphor.
  - `InventoryPage` muestra el catálogo como una lista de tarjetas que son botones, y la edición se hace en un `<dialog>`.
  - El detalle del pedido confirma con un `ConfirmDialog` que hoy dice "Revisa que haya stock […]: el sistema aún no controla el inventario".
- **Restricciones:** un solo usuario, que trabaja sobre todo desde el teléfono; unos 50 clientes, unos pocos productos y unos pocos cargamentos por semana. La demo es el 21 de diciembre de 2026.

## Goals / Non-Goals

**Goals:**
- Que el stock sea siempre coherente con los pedidos, sin contadores que haya que mantener sincronizados en cada transición o edición.
- Que la verificación de stock viva en las mismas operaciones de `orders/services.py` que ya aplican las reglas del pedido, dentro de su transacción.
- Que ninguna operación de inventario borre información: los errores se corrigen anulando.

**Non-Goals:**
- Stock por ubicación (bodega o camión) y lotes.
- Valorización del inventario o costo de lo vendido.
- Recalcular o "cerrar" el stock por período.

## Decisions

### 1. Una app nueva, `inventory`

`inventory` tiene los modelos de cargamento y ajuste, el cálculo del stock (`inventory/stock.py`), sus servicios y sus endpoints. Depende de `products` y lee `orders.models` para el cálculo.

`orders/services.py` importa una sola función de `inventory.stock` para verificar el stock. `inventory.stock` no importa `orders.services`, así que no hay ciclos de importación, aunque las dos apps se conozcan.

*Alternativas:*
- Ponerlo en `products`. Mezcla el catálogo con los movimientos y lo hace depender de `orders`.
- Que `orders` pregunte por una señal. Una señal sirve para avisar, no para recibir un "no alcanza" con detalle, y ocultaría una regla central del pedido.

### 2. Stock calculado, no guardado

Las tres cantidades se calculan en cada consulta con tres agregaciones agrupadas por producto:

```
entradas    = Σ ShipmentLine.quantity       (cargamento no anulado)
            + Σ StockAdjustment.difference  (ajuste no anulado)
salidas     = Σ OrderLine.quantity  donde order.status ∈ {OUT_FOR_DELIVERY, DELIVERED, FINALIZED}
comprometido= Σ OrderLine.quantity  donde order.status ∈ {CONFIRMED, RESCHEDULED}

en bodega   = entradas − salidas
disponible  = en bodega − comprometido
```

`inventory.stock.levels(product_ids=None) -> dict[int, Levels]` devuelve un `Levels(in_warehouse, committed, available)` por producto, con ceros para los productos sin movimientos. Los conjuntos de estados viven en `inventory/stock.py` como constantes, junto a una prueba que verifica que cubren todos los `OrderStatus` (Pendiente y Cancelado no cuentan).

*Alternativa:* un campo `stock` en `Product`, que se actualiza en cada evento. Obliga a escribir una compensación para cada transición, para cada edición de líneas (incluido el cambio de producto en una línea) y para cada anulación. Además, cualquier error deja el número desviado sin forma de detectarlo. Con unos pocos productos y unos miles de líneas, el cálculo es despreciable.

### 3. Modelos

```
Shipment                      ShipmentLine                   StockAdjustment
+--------------------+        +---------------------+        +--------------------------+
| arrival_date       | 1    n | shipment  CASCADE   |        | product     PROTECT      |
| created_at         |--------| product   PROTECT   |        | counted     >= 0         |
| voided_at   (null) |        | quantity  > 0       |        | expected                 |
+--------------------+        | UNIQUE(shipment,    |        | difference  != 0         |
                              |        product)     |        | note        (<= 200)     |
                              +---------------------+        | created_at               |
                                                             | voided_at   (null)       |
                                                             +--------------------------+
```

- Las restricciones (`quantity > 0`, `counted >= 0`, `difference != 0`, `difference = counted − expected`, `UNIQUE`) son `CheckConstraint`/`UniqueConstraint` de base de datos, igual que en `Product` y `OrderLine`.
- `PROTECT` hacia `Product` hace que el `destroy` existente rechace eliminar un producto con movimientos, incluso anulados, sin código nuevo. Solo cambia el mensaje del 409.
- No hay edición ni eliminación: los endpoints no exponen `PATCH` ni `DELETE`, y `delete()` de los modelos lanza un error, como en `OrderEvent`. La única escritura posterior es fijar `voided_at` una vez.
- `expected` guarda el valor en bodega con el que se calculó la diferencia, para que un ajuste se entienda solo ("contadas 117, esperadas 120").

### 4. Verificación de stock en `orders/services.py`

Se agrega `_check_stock(order, increases, allow_shortage) -> list[Shortage]`:

1. `increases` es `{product_id: bolsas}` y contiene solo los productos que suben:
   - al pasar de Pendiente a Confirmado, todas las líneas;
   - en una edición de un pedido Confirmado o En reparto, `max(0, nueva − anterior)` por producto, donde un producto nuevo cuenta desde 0.
   Al volver de Reprogramado a Confirmado, al iniciar el reparto y en las ediciones en Pendiente, `increases` queda vacío y no se consulta nada.
2. Bloquea las filas de esos productos con `Product.objects.select_for_update().filter(pk__in=…).order_by("pk")`. El orden por `pk` evita bloqueos cruzados. El pedido ya está bloqueado antes, así que el orden global es siempre pedido → productos.
3. Calcula `levels()` para esos productos con el pedido en su estado actual, es decir, antes de aplicar el cambio. Para cada uno, `faltan = min(aumento, max(0, aumento − disponible))`. Así, "disponible 12, pide 20" da 8, y un producto que ya estaba en −4 informa como faltantes solo las bolsas de esta operación.
4. Si hay faltantes y `allow_shortage` es falso, lanza `OrderConflict(…, "insufficient_stock", shortages=[…])`. Si `allow_shortage` es verdadero, devuelve los faltantes para registrarlos.

`OrderConflict` gana un argumento opcional `extra: dict`, que la vista agrega a la respuesta 409:

```json
{"detail": "No hay stock suficiente para confirmar: faltan 8 bolsas de Pellet Sur 15 kg.",
 "code": "insufficient_stock",
 "shortages": [{"product_id": 3, "product": "Pellet Sur 15 kg",
                "requested": 20, "available": 12, "missing": 8}]}
```

- `transition()` y `update_order()` reciben `allow_shortage: bool = False`. `TransitionSerializer` y `OrderWriteSerializer` aceptan `allow_shortage` (booleano, por defecto falso).
- Con faltantes aceptados, después del evento de cambio de estado (o de `BAGS_ADDED`) se crea un `OrderEvent` de tipo nuevo `STOCK_SHORTAGE`, con `detail = {"action": "confirm" | "edit", "shortages": [...]}`. Si al repetir la operación ya no faltan bolsas, no se crea el evento (spec: "Aceptar el faltante cuando sí hay stock").
- La verificación se hace dentro de la misma transacción, después de las validaciones de datos (400) y de estado (409 `transition_not_allowed`, `delivery_required`, etc.). Así, un pedido inválido nunca pide "confirmar igual".

*Alternativa:* un endpoint aparte, `POST /api/orders/{id}/stock-check/`, que el frontend consulta antes de confirmar. Deja una carrera entre la consulta y la confirmación, y duplica la regla. Hacer que la operación misma lo rechace es atómico.

### 5. Operaciones de inventario

`inventory/services.py`:

- `register_shipment(arrival_date, lines)`: valida la fecha (no futura según `timezone.localdate()`), que haya al menos una línea, que los productos sean activos y no se repitan, y que las cantidades sean enteras y mayores que cero. Devuelve los errores en español por campo (400), con las mismas claves `lines.{i}.product`/`lines.{i}.quantity` que usa el formulario de pedidos.
- `register_count(product, counted, expected, note)`: bloquea el producto y recalcula su valor en bodega.
  - Si difiere de `expected`, el que vio el administrador, responde 409 `stock_changed` con el valor actual. Así, el diálogo nunca guarda una diferencia distinta de la que mostró.
  - Si `counted == en bodega`, responde 409 `count_matches`.
  - Admite productos desactivados.
- `void_shipment(id)` y `void_adjustment(id)`: bloquean la fila y fijan `voided_at`. Si ya estaba anulado, responden 409 `already_voided`. Anular puede dejar el valor en bodega negativo: se muestra tal cual, sin bloquear.

*Alternativa para el ajuste:* calcular la diferencia en el servidor sin comparar con lo que vio el usuario. Es más simple, pero si entretanto se entregó un pedido, se guardaría una diferencia que el administrador no vio. Con un solo usuario es raro, pero el control cuesta una comparación.

### 6. API

Todo va bajo `/api/inventory/`, con el permiso por defecto de `accounts`:

| Método y ruta | Uso |
|---|---|
| `GET stock/` | `[{product_id, in_warehouse, committed, available}]` para todos los productos |
| `POST shipments/` | `{arrival_date, lines: [{product, quantity}]}` → 201 |
| `POST shipments/{id}/void/` | 200 con el cargamento anulado |
| `POST adjustments/` | `{product, counted, expected, note}` → 201 con `difference` |
| `POST adjustments/{id}/void/` | 200 con el ajuste anulado |
| `GET movements/?limit=50&offset=0` | Cargamentos y ajustes mezclados, del más reciente al más antiguo |

- **`movements/`:** cada elemento tiene `type` (`shipment` o `adjustment`), `id`, `date`, `created_at`, `voided_at` y, según el tipo, `lines` o `product`/`counted`/`expected`/`difference`/`note`. El orden es por fecha (la de llegada en los cargamentos y la local de `created_at` en los ajustes) y luego por `created_at`, ambos descendentes. Se leen `offset + limit` de cada tabla, se mezclan en Python y se corta. Para el volumen esperado no hace falta un cursor. La respuesta incluye `has_more`.
- **`stock/`** es un endpoint aparte de `/api/products/` para no hacer que `products` dependa de `inventory`. El frontend cruza las dos listas por `id`.
- **Filtro de pedidos:** `GET /api/orders/?product=<id>` usa `Exists(OrderLine.objects.filter(order=OuterRef("pk"), product_id=…))` en vez de `filter(lines__product=…)`. Un `JOIN` sobre `lines` duplicaría filas y alteraría las sumas de `with_totals()`; con `Exists`, la lista muestra el monto y las bolsas completos del pedido, como pide la spec.
- **Productos:** el mensaje del 409 de `destroy` pasa a "Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo." El código `used_in_orders` se mantiene porque el frontend ya lo usa para ofrecer la desactivación.

### 7. Pantalla Inventario

Se rediseña con ui-ux-pro-max sobre los componentes y tokens existentes. Es móvil primero (390 px) y crece con el mismo patrón de container query que la lista de rutas.

```
+-- Inventario -----------------------------------------------+
| [+ Registrar cargamento]  [Ajustar stock]  [Agregar producto]|   1 primaria, 2 secundarias
|                                                              |
| ## Stock                                                     |
| +----------------------------------------------------------+ |
| | Pellet Sur 15 kg                  $4.500   [Editar][Contar]| |
| |  En bodega      Comprometido      Disponible               | |
| |  120            40                80                        | |
| |  Ver salidas    Ver pedidos                                  | |
| +----------------------------------------------------------+ |
| | Pellet Andes 18 kg  [Desactivado]  $5.200  [Editar][Contar]| |
| |  10             14                -4                        | |
| |                                   (!) Faltan 4 bolsas       | |
| +----------------------------------------------------------+ |
|                                                              |
| ## Movimientos                                               |
|  [camión] Cargamento - 11 dic             [Anular]           |
|           Pellet Sur 15 kg  +80 bolsas                       |
|  [lista]  Ajuste - 10 dic 18:40           Anulado el 11 dic  |
|           Pellet Sur 15 kg  -3 (contadas 117 de 120)         |
|           "3 bolsas mojadas"                                 |
|  [Mostrar más]                                               |
+--------------------------------------------------------------+
```

- **Encabezado:** "Registrar cargamento" es la única acción primaria. "Ajustar stock" y "Agregar producto" son secundarias. El texto "El control de stock llegará más adelante" desaparece.
- **Tarjeta de producto:**
  - Deja de ser un botón completo, porque ahora contiene enlaces y acciones. El título es un `h3` y tiene dos botones con texto: "Editar" (abre el diálogo actual) y "Contar" (abre el ajuste con el producto ya elegido).
  - Las cifras van en un `<dl>` de tres columnas con números tabulares (`font-variant-numeric: tabular-nums`) y caben en 390 px.
  - El disponible negativo lleva el icono `WarningCircle` (decorativo, `aria-hidden`) y el texto "Faltan N bolsas" en `--color-warning`. El color nunca es el único indicador.
  - "Ver pedidos" (comprometido) y "Ver salidas" (en bodega) son enlaces a Pedidos con los filtros en la dirección. Se muestran solo cuando la cantidad correspondiente es mayor que cero, y su nombre accesible incluye el producto ("Ver pedidos que comprometen Pellet Sur 15 kg").
  - Los productos desactivados con stock en cero no se muestran, según la spec.
- **Diálogo Registrar cargamento** (`Dialog` existente):
  - Fecha de llegada (`type="date"`, por defecto hoy, `max` hoy).
  - Un `fieldset` "Productos" con filas producto + bolsas (`inputmode="numeric"`), "Agregar producto" y un botón para quitar cada fila con nombre accesible ("Quitar Pellet Sur 15 kg"). Las filas repiten el patrón de líneas del formulario de pedidos.
  - Un resumen "Total: 120 bolsas".
  - `ErrorSummary` enfocable al fallar el envío y los errores bajo cada campo.
- **Diálogo Ajustar stock:**
  - Producto (con el valor ya elegido si se abrió desde "Contar").
  - El texto fijo "Según el sistema hay 120 bolsas en bodega".
  - El campo "Bolsas contadas", con una línea de diferencia que se recalcula al escribir: "Diferencia: −3 bolsas" o "El conteo coincide con el stock". Va en un `<output aria-live="polite">` que anuncia la frase completa, no solo el número.
  - La nota opcional.
  - "Guardar ajuste" queda deshabilitado mientras la diferencia es 0.
  - Ante un 409 `stock_changed`, el diálogo actualiza el valor esperado y avisa: "El stock cambió mientras contabas: revisa la diferencia".
- **Movimientos:**
  - Es una lista con `h2`. Cada elemento tiene un icono decorativo (`Truck` o `ClipboardText`), la fecha, el detalle y la nota.
  - Un movimiento anulado muestra un `Tag` "Anulado el 11 dic" y su texto atenuado. No se usa tachado como único indicador.
  - "Anular" es un botón secundario que abre un `ConfirmDialog` de tono `danger` con el efecto concreto ("Pellet Sur 15 kg dejará de sumar 80 bolsas. No se puede deshacer.").
  - "Mostrar más" carga la página siguiente.
  - Estado vacío: "Aún no hay movimientos. Empieza contando las bolsas que tienes hoy en bodega", con el botón "Ajustar stock".
- **Avisos:** después de cada operación se usa el `flash` con `role="status"` que ya tiene la página ("Cargamento registrado: +120 bolsas"), y se recargan el stock y los movimientos.

### 8. Stock insuficiente en Pedidos

- **Componente `ShortageDialog`** (sobre `Dialog`):
  - Título "No hay stock suficiente".
  - Una lista con una línea por producto: "Pellet Sur 15 kg: pides 20 y hay 12 disponibles. Faltan 8."
  - El texto "Si sigues, el disponible quedará negativo y el historial del pedido lo registrará."
  - Dos acciones: "Volver", que recibe el foco inicial para que la salida segura sea la predeterminada, y "Confirmar igual" o "Guardar igual", según la operación.
- **Detalle del pedido:**
  - El `ConfirmDialog` de confirmación reemplaza el aviso de revisar el stock por "Se reservarán N bolsas del stock".
  - Si `transitionOrder` responde `insufficient_stock`, se abre `ShortageDialog`. "Confirmar igual" repite la llamada con `allow_shortage: true`.
- **Formulario del pedido:** al guardar un pedido Confirmado o En reparto, el mismo flujo repite el `PATCH` con `allow_shortage: true`.
- **Historial:** `STOCK_SHORTAGE` se dibuja con el icono `Warning` y el texto "Confirmado con stock insuficiente: faltan 8 bolsas de Pellet Sur 15 kg", o "Guardado con stock insuficiente: […]".
- **Lista de pedidos:**
  - Un `<select>` "Producto" en los filtros, con la opción "Todos" y los productos desactivados marcados "(desactivado)". Se lee y escribe en `?producto=` junto a `estado`, `desde` y `hasta`, y se conserva con `rememberOrdersSearch`.
  - El estado vacío con filtros sigue ofreciendo "Quitar filtros".

## Risks / Trade-offs

- **[Riesgo] Al desplegar, los pedidos ya entregados dejan el valor en bodega negativo hasta el primer conteo.** → El primer ajuste por conteo lo corrige solo, porque la diferencia se calcula contra ese valor. El estado vacío de Movimientos y el texto del ajuste guían a contar primero. En la base de hoy hay un único pedido finalizado.
- **[Riesgo] El disponible negativo por "confirmar igual" puede volverse normal y perder valor de alerta.** → Queda en el historial de cada pedido y destacado con texto en Inventario. Es la decisión acordada para no frenar los acuerdos con clientes mientras llega un cargamento.
- **[Riesgo] Bloqueos cruzados entre transacciones que bloquean pedidos y productos.** → El orden es siempre pedido → productos por `pk`, y las operaciones de inventario bloquean solo productos.
- **[Trade-off] Calcular en cada consulta** cuesta tres agregaciones por pantalla o por verificación. Con el volumen del negocio es despreciable. Si creciera, se puede materializar sin cambiar la API.
- **[Trade-off] No se modela el camión.** Las bolsas En reparto ya no cuentan en bodega, y si se reprograma el pedido vuelven a contar aunque físicamente sigan en el vehículo hasta el regreso. Para un solo vehículo que vuelve el mismo día, basta.
- **[Riesgo] Un `OrderEvent` de tipo nuevo en datos, si se revierte el código.** → El frontend anterior ignoraría ese tipo de evento. Revertir no exige borrar datos.

## Migration Plan

1. Migraciones nuevas de `inventory` (tablas y restricciones), sin migración de datos. La lista de `choices` de `OrderEvent.kind` cambia, lo que en Django genera una migración sin efecto en la base.
2. Desplegar el backend y el frontend juntos con `docker compose up -d --build`.
3. Primer uso: el administrador registra un ajuste por conteo de cada producto con lo que tiene en bodega.
4. Reversión: volver al commit anterior. Las tablas de `inventory` quedan sin uso y se pueden eliminar revirtiendo sus migraciones (`migrate inventory zero`).
