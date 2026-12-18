# Tasks

## 1. Preparación

- [x] 1.1 Crear la rama `feature/clientes-y-pedidos` desde `develop` (Gitflow) y verificar con `git branch --show-current`
- [x] 1.2 Crear las apps de Django `customers`, `products` y `orders`, y registrarlas en `INSTALLED_APPS`. Verificar que `docker compose exec backend uv run python manage.py check` termina sin errores

## 2. Clientes (backend)

- [x] 2.1 Implementar `normalize_cl_mobile()` con pruebas pytest de todos los formatos aceptados y rechazados de la spec (`9 1234 5678`, `+56 9 1234-5678`, `56912345678`, fijos, largos incorrectos), y verificar que pasan
- [x] 2.2 Crear el modelo `Customer` con `name_search`, la comuna como opciones cerradas, las franjas opcionales y las restricciones (`UNIQUE` en el celular, `from < to` en las franjas), y su migración. Verificar con pruebas que la base rechaza celulares duplicados y franjas inválidas
- [x] 2.3 Implementar el serializador y el ViewSet de `/api/customers/` con búsqueda `?q=` (nombre sin tildes o celular), `?include_inactive=1` y la regla de que editar el cliente no afecta sus pedidos. Verificar con pruebas de API el alta, la edición, la búsqueda "jose" → "María José" y la búsqueda por celular en otro formato
- [x] 2.4 Traducir el celular duplicado en un error del campo `phone` con id, nombre y estado activo del cliente existente, y responder 409 al eliminar un cliente con pedidos. Verificar con pruebas, incluido el duplicado con un cliente desactivado
- [x] 2.5 Verificar con pruebas que `/api/customers/` responde 401 sin sesión y 403 con un correo no autorizado

## 3. Productos (backend)

- [x] 3.1 Crear el modelo `Product` (marca, `weight_kg` decimal, precio entero, `is_active`) con las restricciones de precio y peso mayores que cero y `UNIQUE(lower(trim(brand)), weight_kg)`, y su migración. Verificar con pruebas que "pellet sur" de 15 kg choca con "Pellet Sur" de 15 kg y no con el de 18 kg
- [x] 3.2 Implementar `/api/products/` con `?active=1`, edición, desactivación y 409 al eliminar un producto usado, con mensajes en español. Verificar con pruebas de API, incluidos 401 y 403

## 4. Pedidos (backend)

- [x] 4.1 Crear los modelos `Order`, `OrderLine` y `OrderEvent`, y `DeliverySettings` con una migración de datos que crea la fila única en $0. Incluir las restricciones de cantidad, precio y franja, `UNIQUE(order, product)` y `PROTECT` hacia cliente y producto. Verificar con `makemigrations --check` y con pruebas de las restricciones
- [x] 4.2 Implementar en `orders/services.py` la creación del pedido: copia la dirección y comuna del cliente, el precio de cada producto y el cargo configurado, y valida un cliente activo, al menos una línea, productos activos y un total no negativo. Verificar con pruebas
- [x] 4.3 Implementar en `orders/services.py` las transiciones con `select_for_update()`: la tabla `TRANSITIONS`, fecha y franja obligatorias para confirmar, `delivered_at` al entregar, bloqueo de cancelación si está pagado, eventos `STATUS_CHANGE` y finalización automática. Verificar con pruebas de cada transición válida e inválida y de la finalización en los dos órdenes
- [x] 4.4 Implementar `set_paid()`, que rechaza el cambio en Cancelado y Finalizado y encadena la finalización. Implementar también `update_order()` con las reglas de edición por estado: en reparto solo agregar bolsas, con evento `BAGS_ADDED`; en Reprogramado solo fecha y franja; desde Entregado, nada. Verificar con pruebas de cada regla
- [x] 4.5 Implementar `/api/orders/` (lista con `?status=` y `?from=`/`?to=`, orden por fecha de entrega, creación, detalle con historial y `PATCH` con líneas anidadas, sin `DELETE`), `/api/orders/{id}/transition/`, `/api/orders/{id}/payment/` y `/api/settings/delivery-fee/`. Las respuestas deben incluir `subtotal`, `bags`, `total`, `allowed_transitions` y `editable_fields`. Verificar con pruebas de API (400, 405 y 409 en español; 401 y 403 en cada endpoint)
- [x] 4.6 Verificar que todo el backend pasa con `docker compose exec backend uv run pytest`

## 5. Base del frontend

- [x] 5.1 Agregar los tokens semánticos `--color-success`, `--color-info` y `--color-warning` (con sus versiones suaves) en `tokens.css`, y sus pares de contraste en `tokens.test.ts`. Verificar que `npm test` pasa con contraste ≥ 4.5:1
- [x] 5.2 Crear `src/lib/format.ts` (CLP, fechas y horas es-CL) y `suggestWindow(customer, date)`. Verificar con pruebas de Vitest, incluidos un miércoles, un sábado y un cliente sin franja
- [x] 5.3 Crear los módulos `src/lib/customers.ts`, `products.ts` y `orders.ts` sobre `request()`, con el envío de CSRF y el mapeo de errores 400/409 a errores por campo, y el hook `useResource()` para carga, error y recarga. Verificar con pruebas del mapeo de errores y del estado de error con reintentar
- [x] 5.4 Crear los componentes compartidos usando ui-ux-pro-max:
  - insignia de estado con icono y texto;
  - campo de formulario con etiqueta, ayuda y error enlazado por `aria-describedby`;
  - resumen de errores enfocable;
  - `<dialog>` de confirmación;
  - estado vacío.

  Verificar con pruebas de accesibilidad (nombres accesibles y foco en el resumen)
- [x] 5.5 Marcar en `sections.ts` las secciones implementadas y registrar en `App.tsx` las rutas de la tabla del design. Verificar con pruebas que Pedidos, Clientes e Inventario ya no muestran "disponible próximamente" y que Rutas y Proyección sí

## 6. Clientes (frontend)

- [x] 6.1 Crear la lista `/clientes` con búsqueda (nombre o celular, con espera breve tras escribir), alternancia de clientes desactivados y estado vacío. Verificar con pruebas y a mano en 360 px sin desplazamiento horizontal
- [x] 6.2 Crear el formulario `/clientes/nuevo` y `/clientes/:id`:
  - `type="tel"`, comuna como selector y franjas con `type="time"`;
  - errores del backend en sus campos;
  - enlace al cliente existente si el celular está duplicado, u opción de reactivarlo si está desactivado;
  - desactivar o eliminar con confirmación.

  Verificar con pruebas de Vitest

## 7. Catálogo en Inventario (frontend)

- [x] 7.1 Crear `/inventario` con la lista de productos (marca, peso, precio y estado) y un `<dialog>` para alta, edición, desactivación y eliminación, siguiendo ui-ux-pro-max. Verificar con pruebas el alta, el error de producto repetido y la oferta de desactivar ante un 409

## 8. Pedidos (frontend)

- [x] 8.1 Crear la lista `/pedidos`: tarjetas en teléfono y tabla desde 768 px, chips de estado y rango de fechas guardados en la URL, y estado vacío. Verificar con pruebas que los filtros se conservan al volver desde el detalle, y a mano en 360 px y en escritorio
- [x] 8.2 Crear el diálogo "Cargo por despacho" en la cabecera de Pedidos, que lee y guarda `/api/settings/delivery-fee/`. Verificar con una prueba que un pedido nuevo toma el valor guardado
- [x] 8.3 Crear el formulario `/pedidos/nuevo` y `/pedidos/:id/editar`. Debe tener:
  - bloques Cliente (buscador), Entrega (dirección y comuna copiadas, fecha, franja sugerida), Productos (líneas sin productos repetidos) y Montos (subtotal, despacho, ajuste y total en vivo);
  - campos habilitados según `editable_fields`.

  Verificar con pruebas el total en vivo, la sugerencia de franja y los errores del backend
- [x] 8.4 Crear el detalle `/pedidos/:id`:
  - acción primaria según `allowed_transitions` y acciones secundarias;
  - confirmación antes de Entregado y de Cancelado;
  - aviso de revisar el stock al confirmar;
  - casilla de pagado;
  - "Agregar bolsas" en reparto;
  - historial en línea de tiempo.

  Verificar con pruebas que los botones corresponden al estado y que el estado se actualiza tras cada acción

## 9. Integración y documentación

- [x] 9.1 Recorrer a mano en la app levantada con Docker el flujo completo: registrar un cliente y dos productos; crear un pedido con dos líneas; confirmar, salir a reparto, agregar una bolsa, marcar no entregado, reprogramar, entregar y pagar hasta Finalizado. Verificar en 360 px y en escritorio, con teclado
- [x] 9.2 Actualizar `README.md` (estructura con las apps nuevas y comando de validación del change). Verificar que los comandos documentados funcionan tal como están escritos
- [x] 9.3 Verificar que `openspec validate clientes-y-pedidos --strict`, `uv run pytest`, `npm test` y `npm run build` pasan sin errores

## Workflow follow-up

- Integrar `feature/clientes-y-pedidos` en `develop` con `--no-ff` tras la revisión.
- Archivar el change con `openspec archive clientes-y-pedidos` para crear las specs `customers`, `products` y `orders`.
