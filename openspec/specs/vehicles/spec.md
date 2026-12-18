# vehicles Specification

## Purpose

Registra los vehículos de reparto del negocio con su capacidad de carga y su rendimiento, y el precio del combustible, para elegir el vehículo de cada ruta y estimar su gasto de despacho.

## Requirements

### Requirement: Registro de vehículos
El sistema SHALL permitir registrar un vehículo con nombre, capacidad de carga en kilogramos y rendimiento en kilómetros por litro, todos obligatorios. La capacidad MUST ser un número entero mayor que cero y el rendimiento un número mayor que cero.

#### Scenario: Registro de un vehículo
- **WHEN** el administrador registra "Kia Sorento 2013 (negro)" con 450 kg de capacidad y un rendimiento de 10 km/l
- **THEN** el sistema guarda el vehículo y lo muestra como activo en la lista de vehículos

#### Scenario: Datos inválidos
- **WHEN** el administrador ingresa una capacidad o un rendimiento vacío, cero o negativo
- **THEN** el sistema no guarda el vehículo e indica en español qué dato no es válido

### Requirement: Edición de vehículos
El sistema SHALL permitir editar el nombre, la capacidad y el rendimiento de un vehículo. Un cambio MUST NOT alterar los datos ya congelados en rutas terminadas.

#### Scenario: Cambio de rendimiento
- **WHEN** el administrador cambia el rendimiento de un vehículo que ya hizo rutas terminadas
- **THEN** las rutas nuevas usan el rendimiento nuevo y las rutas terminadas conservan su costo

### Requirement: Eliminación y desactivación de vehículos
El sistema SHALL permitir eliminar un vehículo solo si nunca se usó en una ruta. Un vehículo usado SHALL poder desactivarse y reactivarse. Un vehículo desactivado MUST NOT sugerirse ni ofrecerse para rutas nuevas.

#### Scenario: Vehículo en el taller por tiempo indefinido
- **WHEN** el administrador desactiva un vehículo que se usó en rutas pasadas
- **THEN** el sistema deja de ofrecerlo para rutas nuevas y las rutas pasadas lo conservan

#### Scenario: Eliminar un vehículo usado
- **WHEN** el administrador intenta eliminar un vehículo que se usó en una ruta
- **THEN** el sistema no lo elimina y ofrece desactivarlo

### Requirement: Precio del diésel
El sistema SHALL permitir configurar el precio del litro de diésel en pesos enteros mayores que cero, común a todos los vehículos. Un cambio de precio MUST aplicarse solo a las rutas que no han terminado.

#### Scenario: Subida del diésel
- **WHEN** el administrador cambia el precio del litro de $1.000 a $1.100
- **THEN** las rutas en Borrador o En curso estiman su costo con $1.100 y las rutas terminadas conservan el precio con que terminaron
