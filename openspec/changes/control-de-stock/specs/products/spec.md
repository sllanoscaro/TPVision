# Spec Delta

## MODIFIED Requirements

### Requirement: Eliminación y desactivación de productos
El sistema SHALL permitir eliminar un producto solo si nunca se usó en un pedido, en un cargamento ni en un ajuste de stock. Un producto usado SHALL poder desactivarse y reactivarse. Un producto desactivado MUST NOT ofrecerse al agregar líneas a un pedido ni a un cargamento, pero los pedidos, cargamentos y ajustes que lo usan MUST conservarlo.

#### Scenario: Eliminar un producto usado
- **WHEN** el administrador intenta eliminar un producto que aparece en algún pedido
- **THEN** el sistema no lo elimina y ofrece desactivarlo

#### Scenario: Eliminar un producto con movimientos de stock
- **WHEN** el administrador intenta eliminar un producto que nunca se usó en pedidos pero aparece en un cargamento o en un ajuste, aunque esté anulado
- **THEN** el sistema no lo elimina y ofrece desactivarlo

#### Scenario: Producto desactivado al registrar un pedido
- **WHEN** el administrador agrega una línea a un pedido
- **THEN** el sistema ofrece solo los productos activos

### Requirement: Catálogo en Inventario
El sistema SHALL mostrar el catálogo de productos en la sección Inventario, con marca, peso, precio y si está activo, junto al stock de cada producto.

#### Scenario: Abrir Inventario
- **WHEN** la persona autenticada abre la sección Inventario
- **THEN** el sistema muestra el catálogo de productos con su stock, la opción de agregar un producto, registrar un cargamento y ajustar el stock, y la lista de movimientos
