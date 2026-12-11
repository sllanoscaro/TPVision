# Design

## Context

La motivación y el alcance están en `proposal.md`. El comportamiento esperado está en `specs/address-location`, `specs/vehicles`, `specs/delivery-routes` y en los deltas de `specs/customers` y `specs/orders`.

Estado actual:

- **Backend:** Django 6.1 + DRF con las apps `accounts`, `customers`, `products` y `orders`.
  - `orders/services.py` concentra la máquina de estados, con `transaction.atomic()` y `select_for_update()`.
  - `Order` copia `address` y `commune` del cliente.
  - `DeliverySettings` es una fila única con el cargo por despacho.
  - No se usan servicios externos aparte del inicio de sesión con Google.
- **Datos disponibles:** `Product.weight_kg` da el peso de cada línea, y `Order.window_from`/`window_to` y `delivery_date` dan la franja y la fecha de la ruta.
- **Frontend:** React 19 + TypeScript, `request()` y `useResource()` en `src/lib/`, componentes compartidos (`Field`, `Dialog`, `StatusBadge`, `LoadState`, `EmptyState`), tema oscuro con tokens verificados en `tokens.test.ts` e iconos Phosphor. La sección Rutas se muestra hoy con `SectionPage` ("disponible próximamente").
- **Restricciones:**
  - Un solo usuario, que trabaja sobre todo desde el teléfono, y un solo vehículo en la calle a la vez.
  - Unos 50 clientes, así que una ruta diaria tiene a lo sumo unas decenas de paradas.
  - Google Maps Platform se usa con el proyecto de GCP que ya tiene facturación.

## Goals / Non-Goals

**Goals:**
- Dejar la decisión del orden de las paradas en código propio, determinista y probable sin red. Google solo entrega coordenadas y distancias.
- Llamar a Google lo menos posible: cada dirección se geocodifica una vez y cada distancia entre dos puntos se consulta una vez.
- Que una falla de Google nunca bloquee el registro de clientes o pedidos: queda una ubicación o unos kilómetros "pendientes" que se pueden reintentar.
- No duplicar reglas de estado del pedido: la ruta usa las transiciones de `orders/services.py`.

**Non-Goals:**
- Tiempos estimados de llegada a cada parada y tráfico en tiempo real.
- Seguimiento GPS del vehículo.
- Optimización global (TSP exacto o metaheurísticas). El vecino más cercano por franja es suficiente para decenas de paradas y es fácil de explicar.

## Decisions

### 1. Dos apps nuevas: `geo` y `dispatch`

- **`geo`:** cliente de Google Maps Platform (Geocoding y Route Matrix), caché de distancias, previsualización de direcciones y helpers de ubicación. No conoce clientes, pedidos ni rutas.
- **`dispatch`:** vehículos, configuración de despacho (origen y precio del diésel), rutas, paradas, heurística y costo. Depende de `geo` y de `orders`.

`customers` y `orders` usan `geo` para ubicar direcciones. Ninguna de las dos depende de `dispatch`.

*Alternativa:* poner todo en `orders`. Esa app ya es la más grande y las rutas tienen su propio ciclo de vida, así que se separan, como se separaron las capabilities.

### 2. Modelo de datos

```
Customer  + latitude, longitude   (Decimal 9,6, null)
          + formatted_address     (texto devuelto por Google, null)
          + location_status       LOCATED | PENDING

Order     + latitude, longitude, formatted_address, location_status   (copiados del cliente)

geo.LegDistance      from_lat, from_lng, to_lat, to_lng  -> meters, fetched_at
                     UNIQUE(from_lat, from_lng, to_lat, to_lng)

dispatch.Vehicle     name, capacity_kg (int > 0), km_per_liter (Decimal > 0), is_active
dispatch.DispatchSettings   fila única (pk=1): origin_address, origin_commune,
                     origin_lat, origin_lng, origin_formatted, diesel_price (int > 0, null hasta configurarlo)
dispatch.Route       date UNIQUE, status DRAFT | IN_PROGRESS | FINISHED,
                     vehicle -> Vehicle (PROTECT),
                     distance_m (null = pendiente),
                     al terminar: frozen_km_per_liter, frozen_diesel_price, frozen_cost
                     started_at, finished_at
dispatch.RouteStop   route -> Route (CASCADE), order -> Order (PROTECT), position
                     UNIQUE(route, position) DEFERRABLE, UNIQUE(route, order)
```

- **Coordenadas como `Decimal(9,6)`:** dan una precisión de unos 10 cm y permiten usar la tupla como clave exacta en `LegDistance`, sin comparar números de punto flotante. No se usa PostGIS: no hay consultas espaciales, solo distancias de manejo que entrega Google.
- **Un pedido en una sola ruta activa:** como un pedido reprogramado puede aparecer en una ruta terminada y en otra nueva, la regla no es un `UNIQUE` global. La verifica el servicio, con un bloqueo sobre el pedido: un pedido no puede estar en una ruta en `DRAFT` o en `IN_PROGRESS` y, a la vez, en otra.
- **El estado de la parada no se guarda:** se deriva del estado del pedido. En reparto significa pendiente, Entregado o Finalizado significa entregada y Reprogramado significa no entregada. Así no hay dos fuentes de verdad.
- **Valores congelados solo al terminar:** mientras la ruta no termina, el costo se calcula con el vehículo y el precio vigentes, como pide la spec de vehículos.
- **Lo cobrado no se guarda:** se calcula como la suma de `delivery_fee` de los pedidos entregados de la ruta. Desde Entregado el pedido ya no permite editar el cargo, así que el valor no cambia después.

### 3. Previsualización con un token firmado

```
POST /api/geo/preview  {address, commune}
  -> 200 {formatted_address, latitude, longitude, maps_url, location_token}
  -> 422 {code: NOT_FOUND | OTHER_COMMUNE, message}
  -> 503 {code: UNAVAILABLE, message}
```

- El `location_token` es un `django.core.signing.dumps` de `{address, commune, lat, lng, formatted_address}`, con una validez de 30 minutos.
- Al guardar un cliente, un pedido o el origen, el frontend envía el `location_token`, o `location_pending: true`. El backend verifica la firma y que la dirección y la comuna coincidan con las del formulario. Si el administrador cambió el texto después de previsualizar, el token se rechaza y hay que previsualizar de nuevo.
- Así las coordenadas siempre corresponden a la dirección guardada, sin una segunda llamada a Google al guardar.

*Alternativa:* geocodificar al guardar, sin previsualización. No permite revisar el resultado, que es justo lo que se decidió.

*Alternativa:* que el frontend envíe latitud y longitud sueltas. Es más simple, pero nada garantiza que correspondan a la dirección.

### 4. Cliente de Google: biblioteca estándar y un solo punto de entrada

`geo/google.py` expone `geocode(address, commune)` y `route_matrix(origins, destinations)` sobre `urllib.request`, con un timeout de 5 s. No se agregan dependencias. La key sale de la variable de entorno `GOOGLE_MAPS_API_KEY`. Si la variable falta, las dos funciones lanzan `MapsUnavailable` y la aplicación sigue funcionando con ubicaciones pendientes.

- **Geocoding:** `GET https://maps.googleapis.com/maps/api/geocode/json` con `address="<dirección>, <comuna>, Chile"`, `components=country:CL`, `region=cl` y `language=es`.
  - Se toma el primer resultado.
  - La comuna se valida comparando, sin tildes ni mayúsculas, los componentes `locality` o `administrative_area_level_3` con la comuna indicada. Si no coincide, se responde `OTHER_COMMUNE`.
  - La documentación de Geocoding no estaba en Context7, así que estos parámetros se verifican contra la documentación oficial al implementar (tarea 2.1).
- **Route Matrix:** `POST https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix` con `travelMode: DRIVE`, `routingPreference: TRAFFIC_UNAWARE` (la opción más barata, sin tráfico) y la field mask `originIndex,destinationIndex,distanceMeters,condition`.
  - El límite es de 625 elementos por solicitud (verificado en Context7). Si una consulta lo supera, se divide en bloques.
  - Los resultados se guardan en `LegDistance`.

### 5. Distancias: matriz con caché, sin `computeRoutes`

En la conversación se había previsto una llamada `computeRoutes` para los km. Se reemplaza por la **suma de los tramos de la matriz** en el orden de la ruta: origen → parada 1 → … → parada N → origen. Es el mismo dato de manejo por tramo y tiene tres ventajas:

- Reordenar no llama a Google: todos los tramos ya están en `LegDistance`.
- No existe el límite de 25 paradas intermedias de `computeRoutes`.
- Se usa un solo producto de Google para ordenar y para medir, así que no hay diferencias entre los dos.

`geo.distances.ensure(points)` consulta a Google solo los pares que faltan en la caché. Agregar un pedido o quitar una parada genera, como mucho, unos pocos tramos nuevos.

*Alternativa:* `computeRoutes` sin optimización. Entrega la misma distancia, pero agrega otra llamada por cada cambio y tiene el límite de 25 paradas.

### 6. Heurística de orden (función pura)

```
order_stops(origin, stops, dist) -> [stop]
  grupos = agrupar(stops, clave=(window_from, window_to)), ordenados por clave
  actual = origin
  para cada grupo:
     mientras queden paradas en el grupo:
        siguiente = min(grupo, clave=(dist(actual, p), p.order_id))
        agregar siguiente; actual = siguiente
```

- Es una función pura en `dispatch/heuristics.py`. `dist` es una función inyectada, de modo que las pruebas usan matrices inventadas y no tocan la red.
- El desempate por `order_id` hace que el resultado sea determinista, como pide la spec.
- Las franjas que se solapan (de 10:00 a 13:00 y de 11:00 a 14:00) se ordenan por su hora de inicio. No se fusionan.
- **Aviso de franja al reordenar:** una parada lleva el aviso si hay una parada anterior con `window_from` posterior al suyo. Es una comparación de posiciones, sin tiempos estimados.
- **Sin respuesta de Google al ordenar:** `dist` usa la distancia en línea recta entre las coordenadas para los tramos que no están en caché. La ruta se genera igual, con el mismo agrupamiento por franja, y sus km quedan pendientes hasta que Google responda.

### 7. Integración con pedidos mediante señales

`orders/services.py` emite una señal propia, `order_changed(order, fields)`, al final de `transition`, `update_order` y `set_paid`, dentro de la misma transacción. `dispatch` la escucha:

- **Ruta en `DRAFT`:** si el pedido dejó de cumplir los requisitos (no está Confirmado, cambió de fecha o quedó con ubicación pendiente), se borra su parada, se compactan las posiciones y `distance_m` vuelve a `null`. Los km se recalculan al leer la ruta, fuera de la transacción del pedido, para no llamar a Google mientras hay un pedido bloqueado.
- **Ruta en `IN_PROGRESS`:** si ya no quedan pedidos En reparto, la ruta pasa a `FINISHED` y se congelan el rendimiento, el precio y el costo. Esto funciona aunque el pedido se marque como entregado desde la pantalla de Pedidos.

Las acciones propias de la ruta (iniciar y marcar una parada) llaman a `orders.services.transition()`. No cambian el estado del pedido por su cuenta.

*Alternativa:* que `orders` llame directamente a `dispatch`. Crea una dependencia circular entre apps. La señal mantiene a `orders` ignorante de las rutas.

*Alternativa:* sincronizar solo al leer la ruta. Es más simple, pero la ruta no terminaría hasta que alguien la abriera.

### 8. Sugerencia de vehículo y carga

- **Carga:** `Σ quantity × product.weight_kg` sobre las líneas de los pedidos de las paradas, calculada con una anotación, sin guardarla, igual que los totales de pedido.
- **Sugerencia:** el vehículo activo de menor `capacity_kg` que sea mayor o igual que la carga. Si ninguno alcanza, se usa el de mayor capacidad y la ruta queda marcada `over_capacity` con los kg que sobran.
- **Validaciones:** `PATCH vehicle` rechaza con 409 un vehículo sin capacidad suficiente. "Iniciar" rechaza con 409 una ruta `over_capacity`, sin paradas o con los km pendientes.

### 9. Enlaces a Google Maps (función pura en el frontend)

`src/lib/maps.ts` arma los enlaces de Maps URLs, que no usan API key ni tienen costo:

- **Ubicación:** `https://www.google.com/maps/search/?api=1&query=<lat>,<lng>`
- **Ruta:** `https://www.google.com/maps/dir/?api=1&travelmode=driving&origin=<lat,lng>&destination=<lat,lng>&waypoints=<lat,lng>|...`

Para los tramos, la lista de puntos (origen, paradas y origen) se corta en segmentos de `MAX_WAYPOINTS + 2` puntos, y cada segmento empieza en el último punto del anterior. `MAX_WAYPOINTS = 9` es una constante a verificar con la documentación de Maps URLs al implementar (tarea 8.1), porque no se pudo confirmar en Context7. En una ruta en curso se omite `origin` y Google Maps parte desde la ubicación actual del teléfono.

Se usan coordenadas y no el texto de la dirección, para que Google Maps vaya exactamente al punto que confirmó el administrador.

### 10. API REST

Todo queda bajo `/api/`, con el permiso por defecto y errores en español (400 por campos, 409 por reglas, 503 si Google no responde).

| Método y ruta | Uso |
| :--- | :--- |
| `POST /api/geo/preview/` | Previsualización (decisión 3). |
| `POST/PATCH /api/customers/…`, `PATCH /api/orders/{id}/` | Aceptan `location_token` o `location_pending`. El pedido acepta además `update_customer_address: bool`. |
| `GET /api/customers/?location=pending` | Filtro de clientes con ubicación pendiente. |
| `GET/POST /api/vehicles/`, `GET/PATCH/DELETE /api/vehicles/{id}/` | `DELETE` responde 409 si el vehículo se usó en rutas. |
| `GET/PUT /api/settings/dispatch/` | Origen (con `location_token`) y precio del diésel. |
| `GET /api/routes/` | Lista con fecha, estado, vehículo, paradas, km, costo, cobrado y diferencia. |
| `POST /api/routes/` | `{date}`. Genera la ruta, o responde 409 `route_exists` con la fecha de la que ya existe; el frontend abre esa ruta. |
| `GET /api/routes/{date}/` | Detalle: paradas, carga, vehículo sugerido, km, costo, avisos (`window_warning` por parada, `over_capacity`, pedidos fuera de la ruta y pedidos sin ubicación). Recalcula los km pendientes. |
| `PATCH /api/routes/{date}/` | `{vehicle}` o `{stop_order: [order_id…]}` (solo en `DRAFT`). |
| `POST /api/routes/{date}/stops/` · `DELETE /api/routes/{date}/stops/{order_id}/` | Agregar al final o quitar una parada (solo en `DRAFT`). |
| `POST /api/routes/{date}/regenerate/` · `/start/` | Regenerar e iniciar. |
| `POST /api/routes/{date}/stops/{order_id}/outcome/` | `{delivered: bool}`. Aplica la transición del pedido. |

- La ruta se identifica por su fecha, porque hay una por día y así la URL se puede compartir y leer.
- La respuesta del detalle incluye `allowed_actions`, para que el frontend no duplique las reglas, igual que `allowed_transitions` en los pedidos.

### 11. Diseño de pantallas (UI/UX)

Se aplican las pautas de ui-ux-pro-max sobre el sistema visual existente (tema oscuro, tarjetas, Outfit y Phosphor). Las pautas consultadas fueron *dragging alternative*, *primary action*, *touch targets*, *color not only*, *contextual live updates*, *confirmation dialogs* y *loading buttons*.

**Rutas (`/rutas`)**

```
 +--------------------------------------+
 | Rutas                 [Config] [+]   |   <- [+] "Generar ruta" (fecha, por defecto mañana)
 | HOY - jue 12 dic        (o) En curso |
 | 6 paradas - 3 pendientes - 41,2 km   |   <- tarjeta enlace a la ruta de hoy
 +--------------------------------------+
 | Rutas anteriores                     |
 | mie 11 dic  Kia Sorento  (v) Termin. |
 | 38,4 km   Costo $3.840               |
 | Cobrado $14.000    Diferencia +$10.160|  <- signo y texto, no solo color
 +--------------------------------------+
```

En pantallas de 768 px o más, la lista de rutas pasa a ser una tabla con las mismas columnas y cifras tabulares.

**Ruta en Borrador (`/rutas/2026-12-12`)**

```
 +--------------------------------------+
 | < Rutas   vie 12 dic   (o) Borrador  |
 | Vehiculo: [Kia Sorento (450 kg)  v]  |
 | Carga 222 / 450 kg  [#####.....] 49% |   <- <meter> con texto; aviso si excede
 | 38,4 km - Costo estimado $3.840      |
 | (!) 1 pedido confirmado fuera de la  |
 |     ruta  [Agregar al final]         |
 |--------------------------------------|
 | 10:00-13:00                          |   <- encabezado de grupo por franja
 |  1  Maria Jose Perez        [^] [v]  |
 |     Los Robles 123, PLC  - 10 bolsas |
 |     [Ver en Maps] [Quitar]           |
 | 18:00-21:00                          |
 |  2  Juan Soto  (!) Fuera de franja   |
 |  ...                                 |
 |--------------------------------------|
 | [Regenerar]   [Abrir en Google Maps] |
 | [        Iniciar reparto        ]    |   <- unica accion primaria
 +--------------------------------------+
```

- **Reordenar:** botones "Subir" y "Bajar" de 44 px, con nombre accesible ("Subir parada 2, Juan Soto"). No se usa arrastrar: el arrastre exige una alternativa de un solo toque y en el teléfono compite con el desplazamiento. Después de mover una parada, el foco sigue al botón de esa parada en su nueva posición y una región `role="status"` anuncia "Juan Soto ahora es la parada 3".
- **Avisos:** cada aviso lleva icono (`Warning`) y texto: el fuera de franja, la carga excedida y los pedidos fuera de la ruta o sin ubicación. Ninguno depende solo del color.
- **Carga:** un `<meter>` con el texto "222 / 450 kg". Al exceder la capacidad pasa al token de peligro y muestra "Excede en 70 kg".
- **Regenerar:** pide confirmación con un `<dialog>`, avisando que se perderán los ajustes manuales. "Quitar" no pide confirmación, porque el pedido aparece en "fuera de la ruta" y se puede volver a agregar.
- **Iniciar reparto:** pide confirmación ("Los 6 pedidos pasarán a En reparto"). Si está deshabilitado, el motivo se muestra junto al botón.

**Ruta en curso**

```
 +--------------------------------------+
 | < Rutas   jue 12 dic   (o) En curso  |
 | 3 de 6 entregadas  [######......]    |
 | [   Abrir en Google Maps (tramo 1)  ]|   <- primaria; un boton por tramo si hay varios
 |--------------------------------------|
 | (v) 1 Maria Jose Perez    Entregado  |   <- atenuadas, al final o colapsadas
 | ( ) 4 Ana Muñoz  18:00-21:00         |
 |     Av. Alemania 0671 - 8 bolsas     |
 |     [Ver en Maps]                    |
 |     [Entregado]   [No se pudo]       |
 +--------------------------------------+
```

- La siguiente parada pendiente queda destacada arriba y las completadas se agrupan al final, para usarla con una mano.
- "Entregado" es la acción principal de la parada. "No se pudo entregar" pide confirmación, porque reprograma el pedido.
- Los botones muestran progreso y se deshabilitan mientras se envía la acción, para evitar marcar dos veces con mala señal.

**Previsualización de dirección** (en los formularios de cliente, pedido y origen)

```
 Direccion [ Av. Alemania 0671        ]  Comuna [Temuco v]
 [Previsualizar ubicacion]
 +--------------------------------------+
 | (pin) Google la entendio como:       |
 | Av. Alemania 0671, Temuco, Araucania |
 | [Ver en Google Maps ->]              |   <- se abre fuera de la app (icono de enlace externo)
 | [Confirmar]   [Volver a editar]      |
 +--------------------------------------+
 [ ] Actualizar tambien la direccion habitual del cliente   <- solo en pedidos
```

- Si el administrador edita la dirección después de previsualizar, la confirmación se descarta y el formulario lo indica junto al campo.
- Los errores `NOT_FOUND`, `OTHER_COMMUNE` y `UNAVAILABLE` se muestran bajo el campo, con dos salidas: corregir o "Guardar con ubicación pendiente".
- "Ver en Google Maps" es un enlace (`<a target="_blank" rel="noopener">`) con texto visible y el icono `ArrowSquareOut`, para que se note que sale de la aplicación.

**Configuración (`/rutas/configuracion`)**

Tiene tres bloques, cada uno una sección con título y su propio formulario: Origen (con previsualización), Precio del diésel (`inputmode="numeric"`) y Vehículos (lista de tarjetas con alta y edición en un `<dialog>`, igual que el catálogo de Inventario). Si falta el origen o el precio, la página Rutas muestra un estado vacío con un enlace a la configuración, en lugar del botón de generar ruta.

**Iconos Phosphor:** `MapTrifold` (sección y abrir ruta), `MapPin` (ubicación), `Truck` (vehículo), `GasPump` (costo), `ArrowUp`/`ArrowDown` (reordenar), `Warning` (avisos), `ArrowSquareOut` (enlace externo).

### 12. Pruebas

- **Backend (pytest), sin red:** `geo/google.py` se reemplaza en las pruebas por un doble con respuestas grabadas.
  - Heurística: franjas, desempate determinista y franjas solapadas.
  - Suma de km con caché, sin llamadas repetidas.
  - Token de ubicación: firma, vencimiento y dirección cambiada.
  - Validación de comuna en geocoding.
  - Sugerencia de vehículo y `over_capacity`.
  - Señales: cancelar o cambiar la fecha saca el pedido del borrador, y el último pedido terminado cierra la ruta.
  - Inicio y marcas de parada a través de `orders.services`.
  - Costo y valores congelados.
  - 401/403 en cada endpoint nuevo.
- **Frontend (Vitest + Testing Library):**
  - `maps.ts`: tramos con 6, 9, 10 y 20 paradas, y ruta en curso sin `origin`.
  - Flujo de previsualización: confirmar, volver a editar y descartar al cambiar el texto.
  - Reordenar con foco y anuncio.
  - Acciones según `allowed_actions`.

## Risks / Trade-offs

- **[Riesgo] Geocodificación imprecisa en direcciones chilenas** (numeración como "0671", pasajes, parcelas, villas). → La previsualización y la verificación de comuna detectan la mayoría de los casos. El administrador corrige el texto y, si no se logra, guarda con ubicación pendiente y el pedido queda fuera de la ruta con un aviso visible.
- **[Riesgo] Costos inesperados de Google.** → La key se restringe a Geocoding API y Routes API, se configura una alerta de presupuesto y un tope diario de cuota en GCP, se guardan en caché las coordenadas y los tramos, y la matriz usa `TRAFFIC_UNAWARE`.
- **[Riesgo] Google no responde durante el reparto.** → Iniciar exige los km calculados, pero una vez iniciada la ruta, marcar paradas y abrir los enlaces de Maps no depende de la API. Los enlaces solo necesitan coordenadas, que ya están guardadas.
- **[Riesgo] El límite de paradas por enlace de Maps URLs no está verificado.** → Es una constante única (`MAX_WAYPOINTS`) con pruebas de tramos. Si el valor real es menor, basta con cambiarla.
- **[Trade-off] La heurística del vecino más cercano no es óptima.** → Para decenas de paradas agrupadas por franja, la diferencia con el óptimo es menor que lo que el administrador gana al poder reordenar. Es explicable y probable.
- **[Trade-off] Las señales esconden el acoplamiento.** → Hay una sola señal, `order_changed`, documentada en `orders/services.py`, y pruebas de integración que cubren cada efecto en `dispatch`.
- **[Trade-off] Sin tiempos estimados, el aviso de franja es solo de orden.** → Detecta el error más común (atender una franja tardía antes que una temprana) sin depender de horarios de salida que el administrador no registra.

## Migration Plan

1. El trabajo se hace en la rama `feature/rutas-de-despacho` desde `develop` (Gitflow) y se integra con `--no-ff`.
2. En GCP se habilitan Geocoding API y Routes API, se crea una key restringida a ambas y se configuran la alerta de presupuesto y la cuota. La key se agrega como `GOOGLE_MAPS_API_KEY` en `.env` y en `.env.example`, sin valor.
3. Migraciones:
   - **`customers` y `orders`:** columnas nuevas con valores nulos, y `location_status=PENDING` para las filas existentes.
   - **`geo` y `dispatch`:** tablas nuevas, más una migración de datos que crea `DispatchSettings` vacío.
4. Se ejecuta una vez `manage.py geocode_pending_customers`, que ubica a los clientes pendientes sin aceptar resultados de otra comuna y luego copia la ubicación a sus pedidos Pendientes y Confirmados que tengan la misma dirección. Se hace con un comando y no dentro de la migración, para que `migrate` no dependa de la red.
5. El administrador configura el origen, el precio del diésel y los dos vehículos con su rendimiento real.
6. **Reversión:** `migrate dispatch zero`, `migrate geo zero` y las migraciones inversas de `customers` y `orders`, que eliminan las columnas nuevas. Los datos de pedidos y clientes previos no se tocan.

## Open Questions

- El **rendimiento real** (km/l) de la Kia Sorento 2013 y de la Hyundai Mighty 2022, y el precio del diésel. Son datos que el administrador ingresa desde la configuración y no cambian el diseño.
