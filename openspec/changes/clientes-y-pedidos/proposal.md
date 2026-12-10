# Proposal

## Why

El administrador registra hoy clientes y ventas en planillas Excel, con datos duplicados y sin un estado claro de cada pedido. REQ-01 pide registrar cada pedido con su cliente, dirección, cantidad de bolsas, monto total y estado. REQ-07 pide que no existan clientes duplicados y que se conserve el historial. Este change es la base de datos comercial sobre la que se construirán el inventario (REQ-02), las rutas (REQ-03), los avisos por WhatsApp (REQ-04) y la proyección (REQ-05). Por eso debe quedar listo antes de la demo del 21 de diciembre de 2026.

## What Changes

- **Registro de clientes.** Cada cliente tiene un celular obligatorio y único, normalizado a `+569XXXXXXXX`, que lo identifica y evita duplicados. También guarda nombre, dirección y comuna (Temuco o Padre Las Casas) habituales, y un horario habitual opcional para días laborales y para fin de semana. Un cliente con pedidos no se elimina: se desactiva.
- **Catálogo de productos.** Cada producto guarda marca, peso por bolsa y precio por bolsa, y el precio lo define el administrador. Un producto que se usó en algún pedido no se elimina: se desactiva. El catálogo vive en la sección Inventario.
- **Registro de pedidos.** Cada pedido pertenece a un cliente registrado y tiene líneas de detalle (producto, cantidad y precio por bolsa al momento de la venta). Al crearse copia la dirección y la comuna del cliente, que se pueden cambiar solo para ese pedido. También guarda la fecha y la franja horaria de entrega, el cargo por despacho, un ajuste manual (descuento o recargo), si está pagado, la fecha de creación y la fecha real de entrega.
- **Monto total.** Se calcula como la suma de cantidad × precio de cada línea, más el cargo por despacho, más el ajuste. El cargo por despacho toma un valor fijo configurable, igual para las dos comunas, y se puede cambiar en cada pedido.
- **Estados del pedido.** Pendiente, Confirmado, En reparto, Entregado, Finalizado, Cancelado y Reprogramado, con transiciones definidas y un historial con fecha y hora de cada cambio. Un pedido no se elimina: se cancela.
  - La confirmación y la vuelta desde Reprogramado son manuales por ahora.
  - Un pedido entregado y pagado pasa solo a Finalizado.
- **Edición según el estado.** En Pendiente y Confirmado se puede editar todo. En En reparto solo se pueden agregar bolsas. Desde Entregado en adelante, nada.
- **Pantallas.** Se habilitan las secciones Pedidos (con filtros por estado y por fecha de entrega) y Clientes (con búsqueda por nombre o teléfono). La sección Inventario se habilita solo con el catálogo de productos.

Fuera de alcance:

- **Stock (REQ-02).** Hasta que exista el inventario, el administrador comprueba el stock a mano antes de confirmar un pedido.
- **Rutas (REQ-03).** Cuando existan, se revisará cómo informar al administrador el gasto real de despacho según la ruta.
- **Avisos por WhatsApp (REQ-04)**, la **proyección (REQ-05)**, los **reembolsos** y las **comunas distintas** de Temuco y Padre Las Casas.

## Capabilities

### New Capabilities
- `customers`: registro de clientes identificados por su celular normalizado y único, con dirección, comuna y horario habitual de entrega, y desactivación en lugar de borrado cuando tienen pedidos.
- `products`: catálogo de productos con marca, peso y precio por bolsa definido por el administrador, y desactivación en lugar de borrado cuando se usaron en pedidos.
- `orders`: registro de pedidos asociados a un cliente, con líneas de detalle, cálculo del monto total, cargo por despacho configurable, ajuste manual, pago, ciclo de estados con historial y reglas de edición según el estado.

### Modified Capabilities

Ninguna. Los requisitos de `app-shell` siguen siendo válidos:

- Las secciones Pedidos, Clientes e Inventario pasan a tener contenido, que definen las specs nuevas.
- Rutas y Proyección siguen indicando que estarán disponibles próximamente.

## Impact

- **Backend:** nuevas apps de Django con sus modelos, migraciones y endpoints REST bajo `/api/`, todos protegidos por el permiso por defecto de `accounts`.
- **Frontend:** nuevas páginas para Pedidos, Clientes e Inventario (catálogo), nuevas funciones de API y un ajuste en `sections.ts` y `App.tsx` para que esas secciones dejen de mostrar "disponible próximamente".
- **Base de datos:** nuevas tablas en PostgreSQL con restricciones de unicidad (celular del cliente) y de integridad (pedido–cliente, línea–producto).
- **Dependencias:** se espera no agregar dependencias nuevas, más allá de las que justifique el diseño.
