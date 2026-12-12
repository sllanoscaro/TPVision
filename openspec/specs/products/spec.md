# products Specification

## Purpose

Mantiene el catálogo de los tipos de bolsa de pellet que vende el negocio, con el precio que define el administrador, para usarlos al registrar pedidos.

## Requirements

### Requirement: Registro de productos
El sistema SHALL permitir registrar un producto con marca, peso por bolsa en kilogramos y precio por bolsa en pesos chilenos, todos obligatorios. El peso MUST ser mayor que cero y el precio MUST ser un número entero mayor que cero.

#### Scenario: Registro de un producto
- **WHEN** el administrador registra la marca "Pellet Sur" de 15 kg a $4.500 por bolsa
- **THEN** el sistema guarda el producto como activo y lo muestra en el catálogo

#### Scenario: Datos inválidos
- **WHEN** el administrador ingresa un peso o un precio vacío, cero o negativo, o un precio con decimales
- **THEN** el sistema no guarda el producto e indica en español qué dato corregir

### Requirement: Productos sin duplicados
El sistema MUST impedir dos productos con la misma marca y el mismo peso por bolsa, comparando la marca sin distinguir mayúsculas ni espacios al inicio o al final.

#### Scenario: Producto repetido
- **WHEN** el administrador registra "pellet sur" de 15 kg y ya existe "Pellet Sur" de 15 kg
- **THEN** el sistema no lo guarda e informa que ese producto ya existe

#### Scenario: Misma marca con otro peso
- **WHEN** el administrador registra "Pellet Sur" de 18 kg y ya existe "Pellet Sur" de 15 kg
- **THEN** el sistema guarda el producto nuevo

### Requirement: Cambio de precio
El sistema SHALL permitir cambiar el precio y los demás datos de un producto. Un cambio de precio MUST aplicarse solo a las líneas de pedido que se agreguen después, sin alterar los precios guardados en pedidos existentes.

#### Scenario: Precio actualizado
- **WHEN** el administrador cambia el precio de un producto de $4.500 a $4.800
- **THEN** las líneas nuevas usan $4.800 y los pedidos ya registrados conservan $4.500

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
