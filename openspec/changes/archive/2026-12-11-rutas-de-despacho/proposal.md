# Proposal

## Why

El administrador organiza hoy los despachos "en el momento", según el día y la cercanía, sin saber cuánto le cuesta realmente cada salida. REQ-03 pide generar una secuencia de entrega diaria para Temuco y Padre Las Casas, según los pedidos y la capacidad de carga del vehículo. Con clientes y pedidos ya registrados (change `clientes-y-pedidos`), el sistema tiene los datos necesarios para proponer la ruta del día: dirección, franja horaria y peso de cada pedido. También puede informar el gasto en combustible de cada despacho, que quedó pendiente en ese change.

## What Changes

- **Ubicación de direcciones.** Las direcciones se ubican con Google Geocoding. Antes de guardarse, el administrador ve la dirección tal como Google la interpretó y un enlace "Ver en Google Maps", y la confirma. Esto se aplica al registrar o editar un cliente y al corregir la dirección de un pedido.
- **Coordenadas en clientes y pedidos.** El cliente guarda las coordenadas de su dirección habitual y el pedido las copia al crearse, junto con la dirección. Al corregir la dirección de un pedido, el administrador puede marcar "Actualizar también la dirección habitual del cliente", que viene desmarcada. Los clientes que ya existen se ubican una vez y los que Google no logre ubicar quedan marcados para revisión.
- **Ver en Google Maps.** El detalle del pedido ofrece un enlace que abre la ubicación en la app de Google Maps. La aplicación no incrusta mapas.
- **Vehículos.** Se registran los vehículos con nombre, capacidad de carga en kg y rendimiento en km por litro, todos editables. También se configuran el precio del litro de diésel y una dirección de origen fija, desde donde sale y adonde vuelve el vehículo.
- **Ruta del día.** El administrador genera la ruta de una fecha con los pedidos Confirmados para ese día.
  - La aplicación agrupa las paradas por franja horaria y, dentro de cada franja, las ordena por cercanía con una heurística propia, usando distancias de Google.
  - Sugiere el vehículo más chico que puede llevar la carga total. El administrador puede elegir otro vehículo con capacidad suficiente, y si la carga excede a todos, el sistema lo avisa.
  - Hay una ruta por fecha y se guarda, con los estados Borrador, En curso y Terminada.
  - En Borrador se puede reordenar (con aviso si una parada queda fuera de su franja), agregar o quitar pedidos y regenerar el orden.
  - "Iniciar reparto" pasa todos sus pedidos a En reparto. La ruta termina sola cuando todas sus paradas quedan entregadas o reprogramadas.
- **Navegación.** La ruta se abre en la app de Google Maps con un enlace que sigue el orden decidido por la aplicación, dividido en tramos si hay muchas paradas.
- **Costo de despacho.** Cada ruta calcula sus kilómetros reales, con el regreso al origen, y estima el gasto en combustible: km ÷ rendimiento × precio del diésel. Al terminar la ruta, el costo queda congelado y se muestra junto a lo cobrado en cargos por despacho y la diferencia. Una lista muestra las rutas pasadas con esos valores.
- **Pantalla Rutas.** Se habilita la sección Rutas, que hoy indica que estará disponible próximamente.

Fuera de alcance:

- **Dos vehículos en paralelo.** El administrador reparte solo, con un vehículo por día.
- **Mapas incrustados** en la aplicación y el **optimizador de paradas de Google** (`optimizeWaypointOrder` o Route Optimization API).
- **Reportes de costo por período**, que encajan mejor con la proyección (REQ-05).
- **Costos distintos del combustible**, como peajes, desgaste o tiempo.

## Capabilities

### New Capabilities
- `address-location`: ubicación de direcciones con Google Geocoding, previsualización de la dirección interpretada antes de confirmarla y enlace para abrir una ubicación en Google Maps.
- `vehicles`: vehículos de reparto con capacidad y rendimiento, y precio del litro de diésel configurable.
- `delivery-routes`: origen de los despachos, generación de la ruta diaria (agrupación por franja, orden por cercanía y sugerencia de vehículo), ciclo de vida Borrador, En curso y Terminada, enlace de navegación en Google Maps y costo de combustible de cada ruta.

### Modified Capabilities
- `customers`: la dirección habitual se ubica y se confirma con previsualización al registrar o editar, y los clientes sin ubicación quedan marcados para revisión.
- `orders`: el pedido copia las coordenadas del cliente, ofrece "Ver en Google Maps" y permite corregir su dirección con previsualización y la opción de actualizar también la del cliente. La cancelación o el cambio de fecha de un pedido lo sacan de su ruta en Borrador.

`app-shell` no cambia: la sección Rutas pasa a tener contenido, que define `delivery-routes`, y Proyección sigue indicando que estará disponible próximamente.

## Impact

- **Backend:**
  - Una app de Django para vehículos y rutas, y un módulo cliente de Google Maps Platform para Geocoding y Routes (Compute Routes y Compute Route Matrix).
  - Campos nuevos de coordenadas y estado de ubicación en `Customer` y `Order`, y una migración de datos que ubica a los clientes existentes.
  - Endpoints REST nuevos bajo `/api/`, protegidos por el permiso por defecto de `accounts`.
- **Frontend:** la página Rutas (generar, revisar, reordenar, iniciar y seguir la ruta del día, y la lista de rutas pasadas), la configuración de vehículos, origen y precio del diésel, y la previsualización de direcciones en los formularios de cliente y pedido.
- **Servicios externos:** Google Maps Platform, en el proyecto de GCP que ya tiene facturación. Hay que habilitar Geocoding API y Routes API y crear una API key restringida a esas dos APIs. La key vive solo en el backend, en una variable de entorno nueva de `.env`.
- **Dependencias:** se espera no agregar dependencias nuevas, más allá de las que justifique el diseño.
