# Tasks

## 1. Preparación

- [x] 1.1 Crear la rama `feature/rutas-de-despacho` desde `develop` (Gitflow) y verificar con `git branch --show-current`
- [x] 1.2 Crear las apps de Django `geo` y `dispatch` y registrarlas en `INSTALLED_APPS`. Agregar `GOOGLE_MAPS_API_KEY` a `settings.py` (leída del entorno, vacía por defecto) y a `.env.example` sin valor. Verificar que `docker compose exec backend uv run python manage.py check` termina sin errores
- [x] 1.3 En el proyecto de GCP, habilitar Geocoding API y Routes API, crear una API key restringida a esas dos APIs, configurar una alerta de presupuesto y un tope diario de cuota, y guardar la key en `.env`. Verificar con una solicitud de geocodificación de prueba hecha a mano desde el contenedor del backend (con Python, porque la imagen no trae `curl`), que debe responder `OK`

## 2. Google Maps y ubicación (backend)

- [x] 2.1 Verificar los parámetros de Geocoding API (`components`, `region`, `language` y los tipos `locality`/`administrative_area_level_3`) en la documentación oficial. Implementar `geo/google.py::geocode()` sobre `urllib.request` con timeout, la validación de comuna sin tildes y los errores `NOT_FOUND`, `OTHER_COMMUNE` y `MapsUnavailable` (también cuando falta la key). Verificar con pruebas pytest usando respuestas grabadas, sin red
- [x] 2.2 Crear el modelo `LegDistance` (coordenadas `Decimal(9,6)` y `UNIQUE` del par) con su migración, e implementar `route_matrix()` (`TRAFFIC_UNAWARE`, field mask mínima, bloques de hasta 625 elementos) y `geo.distances.ensure(points)`, que consulta solo los pares que faltan. Verificar con pruebas que una segunda llamada con los mismos puntos no consulta a Google y que 30 puntos se dividen en varios bloques
- [x] 2.3 Implementar el `location_token` firmado (30 minutos, con dirección y comuna) y `POST /api/geo/preview/` (200, 422 y 503 con mensajes en español). Verificar con pruebas el token vencido, el token con la dirección cambiada, los tres errores y 401/403

## 3. Ubicación en clientes y pedidos (backend)

- [x] 3.1 Agregar a `Customer` y `Order` los campos `latitude`, `longitude`, `formatted_address` y `location_status`, con una migración que deja las filas existentes en `PENDING`. Verificar con `makemigrations --check` y con una prueba de la migración
- [x] 3.2 Hacer que alta y edición de clientes acepten `location_token` o `location_pending`, que lo exijan solo cuando cambian la dirección o la comuna, y agregar el filtro `?location=pending`. Verificar con pruebas de API los escenarios de la spec `customers`, incluido el cambio de celular que conserva la ubicación
- [x] 3.3 En `orders/services.py`, copiar la ubicación del cliente al crear el pedido, aceptar `location_token` al cambiar la dirección según `editable_fields` y aplicar `update_customer_address` a la dirección habitual del cliente sin afectar sus otros pedidos. Verificar con pruebas los escenarios de la spec `orders`
- [x] 3.4 Crear el comando `manage.py geocode_pending_customers`: ubica a los clientes pendientes, descarta los resultados de otra comuna y copia la ubicación a sus pedidos Pendientes y Confirmados con la misma dirección. Verificar con pruebas usando el doble de Google, y que una segunda ejecución no vuelve a consultar a los ya ubicados

## 4. Vehículos y configuración de despacho (backend)

- [x] 4.1 Crear `Vehicle` (capacidad entera mayor que 0 y rendimiento decimal mayor que 0, como restricciones de base de datos) y `/api/vehicles/` con desactivación, y responder 409 al eliminar un vehículo usado. Verificar con pruebas los escenarios de la spec `vehicles` y 401/403
- [x] 4.2 Crear `DispatchSettings`, una fila única con el origen y el precio del diésel, con su migración de datos, y `GET/PUT /api/settings/dispatch/`, que exige un `location_token` para el origen. Verificar con pruebas, incluido el precio no positivo y un token inválido

## 5. Rutas (backend)

- [x] 5.1 Implementar en `dispatch/heuristics.py` la función pura `order_stops()` (grupos por franja, vecino más cercano, desempate por `order_id`) y el cálculo de avisos de franja. Verificar con pruebas usando matrices inventadas, que incluyan los dos escenarios de la spec, franjas solapadas y un resultado igual en ejecuciones repetidas
- [x] 5.2 Crear `Route` y `RouteStop` (`UNIQUE(date)`, posición diferible y `PROTECT` hacia el pedido) con su migración. Implementar la carga en kg, la sugerencia de vehículo, `over_capacity` y los km como suma de tramos con regreso al origen (pendientes si Google falla). Verificar con pruebas el escenario de 222 kg, las sugerencias de 380 kg y 520 kg y el exceso de 9.200 kg
- [x] 5.3 Implementar la generación (`POST /api/routes/`, solo Confirmados de la fecha que no están en otra ruta activa, exclusión de los pedidos sin ubicación, 409 si la ruta existe, error sin origen) y `GET /api/routes/{date}/` con avisos y `allowed_actions`. Verificar con pruebas los escenarios de generación de la spec `delivery-routes`
- [x] 5.4 Implementar las operaciones de Borrador: cambiar el vehículo (409 si la capacidad no alcanza), reordenar (`stop_order`), agregar al final, quitar y regenerar. Verificar con pruebas que reordenar no llama a Google y que recalcula los km con el regreso al origen
- [x] 5.5 Emitir la señal `order_changed` desde `transition`, `update_order` y `set_paid` de `orders/services.py`, y hacer que `dispatch` la reciba: sacar el pedido del Borrador y terminar la ruta En curso cuando no quedan pedidos En reparto, congelando el rendimiento, el precio y el costo. Verificar con pruebas la cancelación, el cambio de fecha y la entrega marcada desde la pantalla de Pedidos
- [x] 5.6 Implementar `start` (todas las transiciones a En reparto en una transacción, con 409 si no hay paradas, la carga excede o faltan los km) y `stops/{order_id}/outcome/` a través de `orders.services.transition()`. Verificar con pruebas el historial de cada pedido y la finalización automática de un pedido que ya estaba pagado
- [x] 5.7 Agregar a la lista y al detalle el costo (km ÷ rendimiento × precio, redondeado), lo cobrado (cargos de los pedidos entregados) y la diferencia. Verificar con pruebas los escenarios de $3.840, de -$1.200 y del pedido reprogramado que no suma, y que el costo de una ruta terminada no cambia al subir el diésel
- [x] 5.8 Verificar que todo el backend pasa con `docker compose exec backend uv run pytest`

## 6. Ubicación (frontend)

- [x] 6.1 Crear `src/lib/geo.ts` (`previewLocation()` y mapeo de 422/503) y el enlace de ubicación en `src/lib/maps.ts` (`locationUrl(lat, lng)`). Verificar con pruebas de Vitest
- [x] 6.2 Crear el componente `AddressPreview`, usando ui-ux-pro-max:
  - botón "Previsualizar ubicación";
  - tarjeta con la dirección interpretada, el enlace "Ver en Google Maps" con el icono de enlace externo, y las opciones de confirmar o volver a editar;
  - descarte de la confirmación al editar el texto;
  - errores bajo el campo con la salida "Guardar con ubicación pendiente".

  Verificar con pruebas de Vitest cada estado y los nombres accesibles
- [x] 6.3 Integrar `AddressPreview` en el formulario de clientes y agregar en la lista la marca y el filtro de "Ubicación pendiente", y en la ficha el enlace "Ver en Google Maps". Verificar con pruebas que el formulario exige confirmar solo cuando cambia la dirección o la comuna
- [x] 6.4 Integrar `AddressPreview` en el formulario de pedidos, con la casilla "Actualizar también la dirección habitual del cliente" desmarcada, y en el detalle del pedido el enlace "Ver en Google Maps" o el aviso de ubicación pendiente. Verificar con pruebas de Vitest

## 7. Configuración de despacho (frontend)

- [x] 7.1 Crear `src/lib/dispatch.ts` (vehículos, configuración y rutas) sobre `request()`. Verificar con pruebas el mapeo de errores 409
- [x] 7.2 Crear `/rutas/configuracion` con los bloques Origen (con `AddressPreview`), Precio del diésel y Vehículos (tarjetas y un `<dialog>` de alta y edición con desactivación), siguiendo ui-ux-pro-max. Verificar con pruebas el alta de un vehículo, la oferta de desactivar ante un 409 y el guardado del origen

## 8. Rutas (frontend)

- [x] 8.1 Verificar en la documentación oficial de Maps URLs el máximo de paradas intermedias por enlace y fijarlo en `MAX_WAYPOINTS`. Implementar `routeLinks(points, {fromCurrentLocation})` en `src/lib/maps.ts` con tramos encadenados. Verificar con pruebas de Vitest con 6, 9, 10 y 20 paradas, y una ruta en curso sin `origin`
- [x] 8.2 Marcar Rutas como implementada en `sections.ts` y registrar en `App.tsx` `/rutas`, `/rutas/configuracion` y `/rutas/:fecha`. Crear `/rutas` con la tarjeta de hoy, "Generar ruta" (fecha, por defecto mañana), la lista de rutas pasadas (tarjetas, y tabla desde 768 px) y el estado vacío con un enlace a la configuración si falta el origen o el precio. Verificar con pruebas que Rutas ya no muestra "disponible próximamente"
- [x] 8.3 Crear la ruta en Borrador:
  - selector de vehículo y `<meter>` de carga con texto;
  - km y costo, o el estado pendiente con reintentar;
  - paradas agrupadas por franja, con botones "Subir" y "Bajar" (foco que sigue a la parada y anuncio en `role="status"`);
  - avisos de franja, de exceso y de pedidos fuera de la ruta o sin ubicación;
  - quitar, agregar al final y regenerar con confirmación;
  - "Iniciar reparto" con confirmación y el motivo visible si está deshabilitado.

  Verificar con pruebas de Vitest, incluido el uso con teclado
- [x] 8.4 Crear la ruta En curso: progreso de entregas, botón por tramo para abrir Google Maps, la siguiente parada pendiente destacada, "Entregado" y "No se pudo entregar" (este último con confirmación) con estado de envío, y la ruta Terminada con costo, cobrado y diferencia (con signo y texto). Verificar con pruebas que las acciones corresponden a `allowed_actions` y que la pantalla se actualiza tras cada marca

## 9. Integración y documentación

- [x] 9.1 Con la app levantada en Docker y la key real, recorrer a mano el flujo completo: configurar el origen, el diésel y los dos vehículos; registrar tres clientes (uno con una dirección que Google no encuentra); crear y confirmar pedidos para mañana con distintas franjas; generar la ruta, reordenar, cancelar un pedido y confirmar otro; iniciar; abrir el tramo en Google Maps en el teléfono; marcar una parada entregada y otra no entregada; revisar el costo final. Verificar en 360 px, en escritorio y con teclado
- [x] 9.2 Actualizar `README.md`: apps nuevas, variable `GOOGLE_MAPS_API_KEY`, APIs que hay que habilitar en GCP y el comando `geocode_pending_customers`. Verificar que los comandos documentados funcionan tal como están escritos
- [x] 9.3 Verificar que `openspec validate rutas-de-despacho --strict`, `uv run pytest`, `npm test` y `npm run build` pasan sin errores

## Workflow follow-up

- Integrar `feature/rutas-de-despacho` en `develop` con `--no-ff` tras la revisión.
- Archivar el change con `openspec archive rutas-de-despacho` para crear las specs `address-location`, `vehicles` y `delivery-routes` y actualizar `customers` y `orders`.
