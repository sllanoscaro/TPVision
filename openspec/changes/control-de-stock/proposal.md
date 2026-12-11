# Proposal

## Why

El administrador calcula hoy el stock a mano en una planilla Excel, y antes de confirmar un pedido revisa "de memoria" si alcanzan las bolsas. REQ-02 pide que el sistema calcule el stock disponible, descontando automáticamente lo vendido y sumando los cargamentos nuevos. Con los pedidos ya registrados (`clientes-y-pedidos`) y su ciclo de reparto en marcha (`rutas-de-despacho`), el sistema ya tiene todo lo necesario para saber cuántas bolsas salieron y cuántas están prometidas. Solo falta registrar lo que entra y conectar ese cálculo con la confirmación de pedidos, que hoy la spec `orders` prohíbe verificar.

## What Changes

- **Stock por producto, con tres números:**
  - **En bodega:** cargamentos más ajustes, menos las bolsas de los pedidos que ya salieron (En reparto, Entregado y Finalizado).
  - **Comprometido:** las bolsas de los pedidos Confirmados y Reprogramados.
  - **Disponible:** en bodega menos comprometido. Es el "stock disponible" de REQ-02 y puede quedar negativo.
- **Reserva al confirmar.** Un pedido reserva sus bolsas al pasar a Confirmado y las libera si se cancela. Al salir a reparto, sus bolsas dejan la bodega. Si se reprograma, las bolsas vuelven a la bodega y siguen comprometidas. Un pedido Pendiente no afecta el stock.
- **Validación con salida explícita.** Al confirmar un pedido, al subir bolsas de un pedido Confirmado y al agregar bolsas durante el reparto, el sistema verifica el disponible de cada producto afectado. Si no alcanza, rechaza la operación e indica cuántas bolsas faltan de cada producto. El administrador puede confirmar o guardar igual, y el historial del pedido registra el faltante. **BREAKING** respecto de la spec actual de `orders`, que dice que el sistema MUST NOT verificar el stock.
- **Cargamentos.** Se registra la fecha de llegada y, por cada producto, la cantidad de bolsas. No se guardan proveedor ni costo. Un cargamento no se edita ni se elimina: si estaba mal, se anula (queda a la vista y deja de sumar) y se vuelve a ingresar.
- **Ajustes por conteo.** El administrador indica cuántas bolsas contó en bodega para un producto. El sistema muestra la cantidad que esperaba y la diferencia antes de guardar, y guarda esa diferencia con una nota opcional. El stock inicial es el primer conteo. Un ajuste también se puede anular.
- **Pantalla Inventario.**
  - Cada producto muestra sus tres números, con el disponible negativo destacado con texto ("Faltan N bolsas").
  - Comprometido y las salidas de bodega son enlaces a Pedidos filtrados por ese producto y esos estados.
  - Una lista de movimientos reúne los cargamentos y ajustes, y desde ahí se anulan.
- **Filtro por producto en Pedidos**, usado por esos enlaces y útil por sí solo.
- **Productos.** Un producto con cargamentos o ajustes tampoco se elimina, solo se desactiva. A un producto desactivado no se le registran cargamentos, pero sí se le puede ajustar el stock, por ejemplo para dejarlo en cero.

Fuera de alcance:

- **Proveedores y costos de compra.** La relación con los proveedores la lleva el administrador fuera de la plataforma.
- **Alertas de stock bajo** y umbrales por producto.
- **Stock con fecha**, como reservar contra un cargamento que todavía no llega. Para eso está "confirmar igual".
- **Kardex por producto** con pedidos, cargamentos y ajustes en una sola línea de tiempo.

## Capabilities

### New Capabilities
- `inventory`: cálculo del stock por producto (en bodega, comprometido y disponible), registro y anulación de cargamentos, ajustes por conteo y su anulación, lista de movimientos y vista del stock en la sección Inventario.

### Modified Capabilities
- `orders`:
  - la confirmación verifica el disponible y permite confirmar igual;
  - subir bolsas en Confirmado o agregarlas en reparto también lo verifica;
  - el historial registra las operaciones hechas con stock insuficiente;
  - la lista se puede filtrar por producto.
- `products`: un producto con cargamentos o ajustes no se elimina; un producto desactivado no admite cargamentos; Inventario muestra el catálogo junto al stock.

`delivery-routes` no cambia: "Iniciar reparto" pasa pedidos de Confirmado a En reparto, y esas bolsas ya estaban reservadas, así que no se valida nada nuevo. `app-shell` tampoco cambia.

## Impact

- **Backend:**
  - Una app de Django `inventory` con los modelos de cargamento (con sus líneas) y de ajuste, el cálculo del stock y endpoints REST nuevos bajo `/api/inventory/`, protegidos por el permiso por defecto de `accounts`.
  - En `orders/services.py`, la verificación de stock en `transition()` y `update_order()`, con un nuevo tipo de evento en el historial y un 409 `insufficient_stock` que detalla los faltantes.
  - En `orders/views.py`, el filtro `?product=`.
  - En `products/views.py`, la regla de eliminación.
- **Frontend:**
  - La página Inventario con el stock, los diálogos de cargamento y de ajuste, y la lista de movimientos.
  - El diálogo "Confirmar igual" o "Guardar igual" en el detalle y el formulario del pedido, el nuevo evento en la línea de tiempo y el filtro por producto en Pedidos.
- **Datos:** sin migración de datos. Al desplegar, el stock parte en cero menos lo ya comprometido o entregado, hasta que el administrador registre el conteo inicial.
- **Dependencias:** ninguna nueva.
