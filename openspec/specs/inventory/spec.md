# inventory Specification

## Purpose

Calcula el stock de bolsas de cada producto a partir de los cargamentos, los ajustes por conteo y el estado de los pedidos, para que el administrador sepa en todo momento cuántas bolsas tiene en bodega, cuántas están prometidas y cuántas puede vender.

## Requirements

### Requirement: Stock por producto
El sistema SHALL calcular para cada producto tres cantidades de bolsas:
- **en bodega**: la suma de los cargamentos y ajustes no anulados, menos las bolsas de los pedidos En reparto, Entregado y Finalizado;
- **comprometido**: las bolsas de los pedidos Confirmado y Reprogramado;
- **disponible**: en bodega menos comprometido.

Las tres MUST reflejar siempre las líneas actuales de cada pedido. En bodega y disponible MAY ser negativos.

#### Scenario: Cargamento recibido
- **WHEN** se registra un cargamento con 100 bolsas de Pellet Sur 15 kg y no hay pedidos con ese producto
- **THEN** Pellet Sur 15 kg queda con 100 en bodega, 0 comprometido y 100 disponible

#### Scenario: Pedido pendiente
- **WHEN** se registra un pedido Pendiente con 10 bolsas de Pellet Sur 15 kg
- **THEN** las tres cantidades de Pellet Sur 15 kg no cambian

#### Scenario: Pedido confirmado
- **WHEN** un pedido con 10 bolsas de Pellet Sur 15 kg pasa a Confirmado y había 100 en bodega
- **THEN** Pellet Sur 15 kg queda con 100 en bodega, 10 comprometido y 90 disponible

#### Scenario: Salida a reparto
- **WHEN** ese pedido pasa a En reparto
- **THEN** Pellet Sur 15 kg queda con 90 en bodega, 0 comprometido y 90 disponible

#### Scenario: Entrega no realizada
- **WHEN** ese pedido pasa de En reparto a Reprogramado
- **THEN** Pellet Sur 15 kg vuelve a 100 en bodega, con 10 comprometido y 90 disponible

#### Scenario: Cancelación
- **WHEN** se cancela un pedido Confirmado con 10 bolsas de Pellet Sur 15 kg
- **THEN** el comprometido de Pellet Sur 15 kg baja en 10 y el disponible sube en 10

#### Scenario: Bolsas cambiadas en un pedido confirmado
- **WHEN** un pedido Confirmado pasa de 10 a 12 bolsas de Pellet Sur 15 kg
- **THEN** el comprometido de Pellet Sur 15 kg sube en 2 y el disponible baja en 2

### Requirement: Registro de cargamentos
El sistema SHALL permitir registrar un cargamento con una fecha de llegada y al menos una línea, cada una con un producto activo y una cantidad entera de bolsas mayor que cero. La fecha MUST NOT ser posterior a hoy y un cargamento MUST NOT repetir un producto en dos líneas.

#### Scenario: Cargamento con dos productos
- **WHEN** el administrador registra un cargamento con fecha de hoy, 80 bolsas de Pellet Sur 15 kg y 40 de Pellet Andes 18 kg
- **THEN** el sistema lo guarda y suma esas bolsas en bodega a cada producto

#### Scenario: Datos inválidos
- **WHEN** el administrador registra un cargamento sin líneas, con una cantidad vacía, cero, negativa o con decimales, con un producto repetido o con una fecha futura
- **THEN** el sistema no lo guarda e indica en español qué dato corregir

#### Scenario: Producto desactivado
- **WHEN** el administrador registra un cargamento
- **THEN** el sistema ofrece solo los productos activos

### Requirement: Anulación de cargamentos
El sistema MUST NOT permitir editar ni eliminar un cargamento. El administrador SHALL poder anular un cargamento: queda marcado como anulado con la fecha y hora de la anulación, deja de sumar al stock y se sigue mostrando. Una anulación MUST ser definitiva.

#### Scenario: Corregir un cargamento mal ingresado
- **WHEN** el administrador anula un cargamento de 200 bolsas de Pellet Sur 15 kg y registra otro con 120
- **THEN** Pellet Sur 15 kg suma solo las 120 bolsas, y la lista de movimientos muestra ambos cargamentos, el primero como anulado

#### Scenario: Cargamento ya anulado
- **WHEN** se intenta anular un cargamento que ya está anulado
- **THEN** el sistema lo rechaza e informa que el cargamento ya está anulado

### Requirement: Ajuste por conteo
El sistema SHALL permitir ajustar el stock de un producto indicando cuántas bolsas se contaron en bodega, como un entero mayor o igual que cero, con una nota opcional. Antes de guardar, el sistema SHALL mostrar cuántas bolsas espera en bodega y la diferencia con lo contado. Al guardar, MUST registrar esa diferencia, calculada con el stock en bodega de ese momento.

#### Scenario: Merma
- **WHEN** el sistema espera 120 bolsas de Pellet Sur 15 kg en bodega y el administrador ingresa que contó 117, con la nota "3 bolsas mojadas"
- **THEN** el sistema muestra la diferencia −3 antes de guardar y, al guardar, Pellet Sur 15 kg queda con 117 en bodega

#### Scenario: Stock inicial
- **WHEN** el administrador registra el primer conteo de un producto que no tiene movimientos ni pedidos, con 250 bolsas contadas
- **THEN** el sistema registra una diferencia de +250 y el producto queda con 250 en bodega

#### Scenario: Conteo igual al esperado
- **WHEN** el administrador ingresa una cantidad contada igual a la que el sistema espera en bodega
- **THEN** el sistema no registra el ajuste e informa que el conteo coincide con el stock

#### Scenario: Cantidad inválida
- **WHEN** el administrador ingresa una cantidad contada vacía, negativa o con decimales
- **THEN** el sistema no registra el ajuste e indica en español qué corregir

#### Scenario: Producto desactivado
- **WHEN** el administrador ajusta el stock de un producto desactivado que aún tiene bolsas en bodega
- **THEN** el sistema registra el ajuste

### Requirement: Anulación de ajustes
El sistema MUST NOT permitir editar ni eliminar un ajuste. El administrador SHALL poder anular un ajuste: queda marcado como anulado con la fecha y hora de la anulación, su diferencia deja de sumar al stock y se sigue mostrando. Una anulación MUST ser definitiva.

#### Scenario: Anular un ajuste
- **WHEN** el administrador anula un ajuste de −3 bolsas de Pellet Sur 15 kg
- **THEN** Pellet Sur 15 kg suma 3 bolsas en bodega y el ajuste se muestra como anulado

### Requirement: Lista de movimientos
La sección Inventario SHALL mostrar los cargamentos y ajustes, del más reciente al más antiguo. De cada cargamento SHALL mostrar la fecha de llegada y las bolsas por producto. De cada ajuste SHALL mostrar la fecha y hora, el producto, la cantidad contada, la diferencia con su signo y la nota. Los anulados MUST distinguirse con texto, no solo con color, y desde la lista SHALL poder anularse los que no lo están.

#### Scenario: Revisar los movimientos
- **WHEN** el administrador abre la sección Inventario después de registrar un cargamento y un ajuste
- **THEN** el sistema muestra ambos movimientos, el más reciente primero, cada uno con la opción de anularlo

#### Scenario: Sin movimientos
- **WHEN** todavía no hay cargamentos ni ajustes
- **THEN** el sistema explica que el stock parte con un conteo de lo que hay en bodega y ofrece ajustar el stock

### Requirement: Stock en Inventario
La sección Inventario SHALL mostrar para cada producto activo, y para cada producto desactivado con bolsas en bodega o comprometidas, sus cantidades en bodega, comprometido y disponible. Un disponible negativo MUST indicarse con texto, por ejemplo "Faltan 4 bolsas", y no solo con color.

#### Scenario: Stock insuficiente
- **WHEN** un producto tiene 10 bolsas en bodega y 14 comprometidas
- **THEN** Inventario muestra un disponible de −4 junto al texto "Faltan 4 bolsas"

#### Scenario: Producto desactivado sin stock
- **WHEN** un producto desactivado tiene 0 en bodega y 0 comprometido
- **THEN** Inventario no muestra su stock

### Requirement: Enlaces a los pedidos de un producto
En Inventario, el comprometido de cada producto SHALL enlazar a la lista de pedidos filtrada por ese producto y por los estados Confirmado y Reprogramado. Las bolsas que salieron de bodega SHALL enlazar a la lista filtrada por ese producto y por los estados En reparto, Entregado y Finalizado.

#### Scenario: Ver qué pedidos comprometen un producto
- **WHEN** el administrador sigue el enlace del comprometido de Pellet Sur 15 kg
- **THEN** el sistema abre Pedidos mostrando solo los pedidos Confirmados y Reprogramados que incluyen Pellet Sur 15 kg

### Requirement: Registros concurrentes
El cálculo de stock que valida una operación MUST considerar las operaciones simultáneas sobre los mismos productos, de modo que dos operaciones no puedan reservar las mismas bolsas sin que una de ellas detecte el faltante.

#### Scenario: Dos confirmaciones simultáneas
- **WHEN** quedan 10 bolsas disponibles de Pellet Sur 15 kg y se confirman al mismo tiempo dos pedidos de 8 bolsas cada uno
- **THEN** uno se confirma y el otro se rechaza por stock insuficiente, salvo que el administrador confirme igual

### Requirement: Ofrecer el aviso de un cargamento
Al registrar un cargamento, la sección Inventario SHALL ofrecer avisar a los clientes, sin enviar nada por sí sola. La misma opción SHALL estar disponible después en la lista de movimientos para cada cargamento que no esté anulado. El registro del cargamento MUST NOT depender del aviso.

#### Scenario: Cargamento recién registrado
- **WHEN** el administrador registra un cargamento
- **THEN** el sistema confirma el registro y ofrece avisar a los clientes

#### Scenario: Seguir sin avisar
- **WHEN** el administrador registra un cargamento y no elige avisar
- **THEN** el cargamento queda registrado, ningún cliente recibe un aviso y la opción sigue disponible en la lista de movimientos

#### Scenario: Cargamento anulado
- **WHEN** un cargamento está anulado
- **THEN** el sistema no permite enviar avisos de ese cargamento, pero muestra el resultado de los que ya se enviaron
