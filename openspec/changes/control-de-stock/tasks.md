# Tasks

## 1. Preparación

- [x] 1.1 Trabajar en la rama `feature/control-de-stock`, creada desde `develop` según Gitflow. Verificar con `git branch --show-current`
- [x] 1.2 Crear la app de Django `inventory` y registrarla en `INSTALLED_APPS` y sus URLs bajo `/api/` en `config/urls.py`. Verificar que `docker compose exec backend uv run python manage.py check` termina sin errores

## 2. Modelos y cálculo del stock (backend)

- [x] 2.1 Crear `Shipment`, `ShipmentLine` y `StockAdjustment` con las restricciones de base de datos del design (`quantity > 0`, `counted >= 0`, `difference != 0`, `difference = counted − expected`, `UNIQUE(shipment, product)`, `PROTECT` hacia `Product`) y un `delete()` que lanza un error. Generar la migración. Verificar con `makemigrations --check` y con pruebas pytest que cada restricción rechaza un valor inválido
- [x] 2.2 Implementar `inventory/stock.py`: las constantes de estados de salida y de compromiso, y `levels(product_ids=None)` con tres agregaciones agrupadas por producto que ignoran lo anulado. Verificar con pruebas pytest todos los escenarios de "Stock por producto" de la spec `inventory`, y que los conjuntos de estados más Pendiente y Cancelado cubren todos los `OrderStatus`

## 3. Cargamentos y ajustes (backend)

- [x] 3.1 Implementar en `inventory/services.py` `register_shipment()` (fecha no futura, al menos una línea, productos activos sin repetir y cantidades enteras > 0, con errores en español por campo `lines.{i}.*`) y `void_shipment()` (bloqueo, `voided_at` y 409 `already_voided`). Verificar con pruebas los escenarios de "Registro de cargamentos" y "Anulación de cargamentos"
- [x] 3.2 Implementar `register_count()`: bloquea el producto, 409 `stock_changed` si `expected` no coincide con el valor actual en bodega, 409 `count_matches` si la diferencia es 0, y admite productos desactivados. Implementar también `void_adjustment()`. Verificar con pruebas los escenarios de "Ajuste por conteo" y "Anulación de ajustes", incluido un ajuste que se guarda mientras otro pedido sale a reparto
- [x] 3.3 Crear los endpoints `GET stock/`, `POST shipments/`, `POST shipments/{id}/void/`, `POST adjustments/`, `POST adjustments/{id}/void/` y `GET movements/?limit&offset` (mezcla ordenada por fecha y `created_at` descendentes, con `has_more`). Verificar con pruebas de API las respuestas 201, 400 y 409, el orden y la paginación de los movimientos, y 401/403 sin sesión
- [x] 3.4 Cambiar el mensaje del 409 de `ProductViewSet.destroy` a "Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo.", conservando el código `used_in_orders`. Verificar con pruebas los escenarios de eliminación de la spec `products`, incluido un producto con un solo cargamento anulado

## 4. Verificación de stock en pedidos (backend)

- [x] 4.1 Agregar `extra` a `OrderConflict` y a la respuesta 409 de `OrderViewSet`, el tipo `STOCK_SHORTAGE` en `OrderEventKind` (con su migración) e implementar `_check_stock(order, increases, allow_shortage)` con el bloqueo de productos ordenado por `pk` y el cálculo `faltan = min(aumento, max(0, aumento − disponible))`. Verificar con pruebas unitarias el cálculo de faltantes con disponible positivo, cero y negativo
- [x] 4.2 Integrar la verificación en `transition()` (solo de Pendiente a Confirmado, después de `delivery_required`) con `allow_shortage` y el evento `STOCK_SHORTAGE` con `action: "confirm"`. Aceptar `allow_shortage` en `TransitionSerializer`. Verificar con pruebas los escenarios de confirmación de la spec `orders`: sin stock, confirmar igual, aceptar el faltante cuando ya hay stock, reconfirmar un Reprogramado e iniciar el reparto de una ruta sin verificar
- [x] 4.3 Integrar la verificación en `update_order()` para Confirmado y En reparto, usando solo los aumentos por producto (incluido el cambio de producto en una línea), con el evento `action: "edit"` después de `BAGS_ADDED`. Aceptar `allow_shortage` en `OrderWriteSerializer`. Verificar con pruebas los escenarios de edición: más bolsas sin stock, guardar igual, bolsa adicional en reparto, cambios que no suben bolsas y pedido Pendiente
- [x] 4.4 Verificar con una prueba de concurrencia, usando dos transacciones con `TransactionTestCase` e hilos, el escenario "Dos confirmaciones simultáneas" de la spec `inventory`
- [x] 4.5 Agregar el filtro `?product=<id>` a la lista de pedidos con `Exists` sobre `OrderLine`. Verificar con pruebas que se combina con `status`, `from` y `to`, que el monto y las bolsas del pedido no cambian con el filtro y que un id inválido responde 400
- [x] 4.6 Verificar que todo el backend pasa con `docker compose exec backend uv run pytest`

## 5. Pedidos (frontend)

- [x] 5.1 En `src/lib/orders.ts`, agregar `allow_shortage` a `transitionOrder()` y a la actualización, el tipo `Shortage`, la lectura de `shortages` desde un `ApiError` 409 `insufficient_stock`, el tipo de evento `STOCK_SHORTAGE` y el parámetro `product` en `listOrders()`. Verificar con pruebas de Vitest
- [x] 5.2 Crear el componente `ShortageDialog`, usando ui-ux-pro-max: título, una línea por producto ("pides 20 y hay 12 disponibles. Faltan 8."), la explicación de la consecuencia, "Volver" con el foco inicial y "Confirmar igual" o "Guardar igual". Verificar con pruebas de Vitest el contenido, el foco inicial y el cierre con Escape
- [x] 5.3 En el detalle del pedido, cambiar el texto del diálogo de confirmación a "Se reservarán N bolsas del stock", abrir `ShortageDialog` ante `insufficient_stock` y repetir con `allow_shortage`, y dibujar el evento `STOCK_SHORTAGE` en el historial. Verificar con pruebas de Vitest el flujo completo de confirmar igual y el texto del historial
- [x] 5.4 En el formulario del pedido, al guardar un pedido Confirmado o En reparto, abrir `ShortageDialog` ante `insufficient_stock` y repetir el `PATCH` con `allow_shortage`. Verificar con pruebas de Vitest
- [x] 5.5 Agregar el filtro "Producto" (`<select>` con "Todos" y los desactivados marcados) a Pedidos, leído y escrito en `?producto=` y conservado por `rememberOrdersSearch`. Verificar con pruebas de Vitest que la dirección `?estado=CONFIRMED,RESCHEDULED&producto=3` muestra los filtros aplicados

## 6. Inventario (frontend)

- [x] 6.1 Crear `src/lib/inventory.ts` (stock, cargamentos, ajustes, anulaciones y movimientos) sobre `request()`, con el mapeo de los 409 `stock_changed`, `count_matches` y `already_voided`. Verificar con pruebas de Vitest
- [x] 6.2 Rediseñar la sección Stock de `InventoryPage`, usando ui-ux-pro-max:
  - encabezado con "Registrar cargamento" como acción primaria y "Ajustar stock" y "Agregar producto" como secundarias;
  - tarjeta con `h3`, botones "Editar" y "Contar", y las tres cifras en un `<dl>` con números tabulares;
  - "Faltan N bolsas" con icono y texto, no solo con color;
  - enlaces "Ver pedidos" y "Ver salidas" con nombre accesible que incluye el producto;
  - productos desactivados sin stock ocultos.

  Verificar con pruebas de Vitest las cifras, el disponible negativo, el destino de los enlaces y que el diálogo de edición sigue funcionando
- [x] 6.3 Crear el diálogo "Registrar cargamento": fecha por defecto hoy con `max` hoy, filas de producto y bolsas para agregar y quitar con nombres accesibles, total de bolsas, `ErrorSummary` y errores por campo. Verificar con pruebas de Vitest el registro con dos productos, los errores del servidor por línea y el aviso de éxito
- [x] 6.4 Crear el diálogo "Ajustar stock": producto ya elegido desde "Contar", "Según el sistema hay N bolsas en bodega", diferencia en vivo en un `<output>` que anuncia la frase completa, nota opcional, guardar deshabilitado con diferencia 0 y manejo de `stock_changed`. Verificar con pruebas de Vitest la diferencia −3, el conteo igual y el stock que cambió
- [x] 6.5 Crear la sección Movimientos: lista con cargamentos y ajustes, `Tag` "Anulado el …" con el texto atenuado, "Anular" con un `ConfirmDialog` de tono `danger` que describe el efecto, "Mostrar más" y el estado vacío que invita al primer conteo. Verificar con pruebas de Vitest la anulación de un cargamento y de un ajuste, la paginación y el estado vacío

## 7. Integración y documentación

- [x] 7.1 Con la app levantada en Docker, recorrer el flujo en el navegador con el MCP de Playwright:
  - conteo inicial de dos productos;
  - un cargamento, que luego se anula y se vuelve a ingresar;
  - un pedido que se confirma sin stock y se confirma igual;
  - las bolsas de un pedido Confirmado, que se suben;
  - una ruta que se inicia y una parada que se reprograma;
  - las cifras en Inventario después de cada paso, y los enlaces a Pedidos.

  Verificar en 390 px, en tablet y en escritorio, con teclado y sin errores propios en la consola. Al terminar, restaurar la base desde un respaldo tomado antes
- [x] 7.2 Actualizar `README.md` con la app `inventory`, sus endpoints y el primer uso (conteo inicial). Verificar que los comandos documentados funcionan tal como están escritos
- [x] 7.3 Verificar que `openspec validate control-de-stock --strict`, `uv run pytest`, `npm test`, `npm run lint` y `npm run build` pasan sin errores

## Workflow follow-up

- Integrar `feature/control-de-stock` en `develop` con `--no-ff` tras la revisión.
- Archivar el change con `openspec archive control-de-stock` para crear la spec `inventory` y actualizar `orders` y `products`.
