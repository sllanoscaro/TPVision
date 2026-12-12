# Spec Delta

## MODIFIED Requirements

### Requirement: Confirmación manual
El paso a Confirmado SHALL ser manual: el administrador confirma que se acordó la entrega con el cliente. El sistema MUST exigir fecha y franja de entrega para confirmar, y MUST verificar el stock según el requisito "Verificación de stock al reservar bolsas".

#### Scenario: Confirmar con entrega acordada
- **WHEN** el administrador confirma un pedido Pendiente que tiene fecha y franja de entrega, y hay disponible suficiente para todas sus líneas
- **THEN** el pedido pasa a Confirmado

#### Scenario: Confirmar sin entrega acordada
- **WHEN** el administrador intenta confirmar un pedido sin fecha o sin franja de entrega
- **THEN** el sistema no lo confirma e informa que falta acordar la entrega

### Requirement: Historial del pedido
El sistema SHALL registrar cada cambio de estado del pedido con el estado anterior, el nuevo y la fecha y hora, y también las bolsas agregadas durante el reparto y cada operación hecha con stock insuficiente, con las bolsas faltantes por producto. El historial MUST NOT poder modificarse ni eliminarse, y SHALL mostrarse en el detalle del pedido.

#### Scenario: Consulta del historial
- **WHEN** el administrador abre el detalle de un pedido que pasó por Pendiente, Confirmado y En reparto
- **THEN** el sistema muestra esos cambios en orden, con su fecha y hora

#### Scenario: Operación con stock insuficiente en el historial
- **WHEN** el administrador abre el detalle de un pedido que se confirmó igual con 8 bolsas faltantes de Pellet Sur 15 kg
- **THEN** el historial muestra, junto al paso a Confirmado, que se confirmó con 8 bolsas faltantes de Pellet Sur 15 kg

### Requirement: Lista de pedidos
La sección Pedidos SHALL mostrar los pedidos con cliente, comuna, fecha y franja de entrega, cantidad de bolsas, monto total, estado y si está pagado. La lista SHALL poder filtrarse por estado, por rango de fechas de entrega y por producto, y los filtros SHALL poder combinarse.

#### Scenario: Filtrar por estado
- **WHEN** el administrador filtra la lista por el estado Confirmado
- **THEN** el sistema muestra solo los pedidos confirmados

#### Scenario: Filtrar por fecha de entrega
- **WHEN** el administrador filtra por la fecha de entrega de mañana
- **THEN** el sistema muestra solo los pedidos con entrega en esa fecha

#### Scenario: Filtrar por producto
- **WHEN** el administrador filtra por Pellet Sur 15 kg y por los estados Confirmado y Reprogramado
- **THEN** el sistema muestra solo los pedidos en esos estados que tienen una línea de Pellet Sur 15 kg, con su monto total y su cantidad de bolsas completos

#### Scenario: Abrir Pedidos
- **WHEN** la persona autenticada abre la sección Pedidos
- **THEN** el sistema muestra la lista de pedidos y la opción de registrar uno nuevo, en lugar del aviso de sección disponible próximamente

## ADDED Requirements

### Requirement: Verificación de stock al reservar bolsas
El sistema MUST verificar el disponible de cada producto cuyas bolsas comprometidas o salidas aumentan, en tres operaciones: al pasar un pedido de Pendiente a Confirmado, al aumentar las bolsas de un producto en un pedido Confirmado y al agregar bolsas a un pedido En reparto. Si el disponible no alcanza, MUST rechazar la operación e indicar cuántas bolsas faltan de cada producto.

#### Scenario: Confirmar sin stock suficiente
- **WHEN** el administrador intenta confirmar un pedido de 20 bolsas de Pellet Sur 15 kg y el disponible de ese producto es 12
- **THEN** el sistema no lo confirma, informa que faltan 8 bolsas de Pellet Sur 15 kg y ofrece confirmar igual

#### Scenario: Más bolsas en un pedido confirmado sin stock
- **WHEN** el administrador sube de 10 a 15 las bolsas de Pellet Sur 15 kg de un pedido Confirmado y el disponible de ese producto es 3
- **THEN** el sistema no guarda el cambio, informa que faltan 2 bolsas de Pellet Sur 15 kg y ofrece guardar igual

#### Scenario: Bolsa adicional en reparto sin stock
- **WHEN** el administrador agrega una bolsa de Pellet Sur 15 kg a un pedido En reparto y el disponible de ese producto es 0
- **THEN** el sistema no guarda el cambio, informa que falta 1 bolsa de Pellet Sur 15 kg y ofrece guardar igual

#### Scenario: Cambios que no suben bolsas
- **WHEN** el administrador reduce bolsas o cambia la dirección de un pedido Confirmado mientras el disponible de sus productos es negativo
- **THEN** el sistema guarda el cambio sin aviso de stock

#### Scenario: Pedido pendiente
- **WHEN** el administrador agrega 50 bolsas a un pedido Pendiente aunque no haya disponible
- **THEN** el sistema guarda el cambio sin aviso de stock

#### Scenario: Reconfirmar un pedido reprogramado
- **WHEN** el administrador devuelve a Confirmado un pedido Reprogramado con nueva fecha y franja, aunque el disponible de sus productos sea negativo
- **THEN** el pedido pasa a Confirmado sin aviso de stock, porque sus bolsas siguen comprometidas

#### Scenario: Iniciar el reparto
- **WHEN** se inicia el reparto de una ruta y sus pedidos pasan de Confirmado a En reparto
- **THEN** el sistema no verifica el stock, porque esas bolsas ya estaban comprometidas

### Requirement: Confirmar o guardar igual
Ante un rechazo por stock insuficiente, el administrador SHALL poder repetir la misma operación indicando explícitamente que acepta el faltante. El sistema MUST entonces aplicar la operación, aunque el disponible quede negativo, y MUST registrar en el historial del pedido las bolsas faltantes de cada producto en ese momento.

#### Scenario: Confirmar igual
- **WHEN** ante el aviso de 8 bolsas faltantes de Pellet Sur 15 kg el administrador elige confirmar igual
- **THEN** el pedido pasa a Confirmado, el disponible de Pellet Sur 15 kg queda en −8 y el historial registra que se confirmó con 8 bolsas faltantes de Pellet Sur 15 kg

#### Scenario: Guardar igual
- **WHEN** ante el aviso de 2 bolsas faltantes el administrador elige guardar igual el cambio de un pedido Confirmado
- **THEN** el sistema guarda el cambio y el historial registra que se guardó con 2 bolsas faltantes de Pellet Sur 15 kg

#### Scenario: Aceptar el faltante cuando sí hay stock
- **WHEN** el administrador confirma igual un pedido, pero entretanto llegó un cargamento y el disponible ya alcanza
- **THEN** el pedido pasa a Confirmado y el historial no registra faltantes
