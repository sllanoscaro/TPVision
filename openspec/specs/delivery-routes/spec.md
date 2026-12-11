# delivery-routes Specification

## Purpose

Genera y acompaña la ruta de despacho de cada día: decide el orden de entrega según la franja horaria y la cercanía, elige el vehículo según la carga, guía al administrador en Google Maps y estima cuánto cuesta en combustible cada despacho.

## Requirements

### Requirement: Origen de los despachos
El sistema SHALL permitir configurar una dirección de origen única, ubicada y confirmada con previsualización, desde donde sale el vehículo y adonde vuelve al terminar. El sistema MUST NOT generar rutas mientras el origen no esté configurado y ubicado.

#### Scenario: Origen sin configurar
- **WHEN** el administrador intenta generar una ruta y no hay origen ubicado
- **THEN** el sistema no genera la ruta e indica que primero debe configurar la dirección de origen

#### Scenario: Cambio de origen
- **WHEN** el administrador cambia la dirección de origen
- **THEN** las rutas nuevas y las rutas en Borrador usan el nuevo origen y las rutas terminadas conservan sus kilómetros

### Requirement: Generación de la ruta del día
El sistema SHALL generar la ruta de una fecha con los pedidos Confirmados cuya fecha de entrega es esa fecha y que no estén en otra ruta. MUST existir como máximo una ruta por fecha y un pedido MUST pertenecer como máximo a una ruta. La ruta nueva queda en estado Borrador.

#### Scenario: Generar la ruta de mañana
- **WHEN** hay cinco pedidos Confirmados para mañana y el administrador genera la ruta de mañana
- **THEN** el sistema crea la ruta en Borrador con esos cinco pedidos como paradas ordenadas

#### Scenario: Fecha sin pedidos
- **WHEN** el administrador genera la ruta de una fecha sin pedidos Confirmados
- **THEN** el sistema no crea la ruta e informa que no hay pedidos confirmados para esa fecha

#### Scenario: Ruta ya existente
- **WHEN** el administrador intenta generar la ruta de una fecha que ya tiene ruta
- **THEN** el sistema no crea otra y abre la ruta existente

### Requirement: Pedidos sin ubicación
Los pedidos con ubicación pendiente MUST NOT incluirse como paradas. El sistema SHALL listarlos en la ruta como pedidos fuera de ella, con un acceso para corregir su dirección.

#### Scenario: Pedido con dirección sin ubicar
- **WHEN** uno de los pedidos Confirmados del día tiene ubicación pendiente
- **THEN** la ruta se genera sin ese pedido y muestra el aviso "1 pedido sin ubicación" con el acceso para corregirlo

### Requirement: Orden de las paradas
El sistema SHALL agrupar las paradas por franja horaria, de la hora de inicio más temprana a la más tardía, y dentro de cada grupo SHALL ordenarlas por cercanía: desde el origen, o desde la última parada del grupo anterior, va siempre a la parada más cercana por distancia de manejo. Con los mismos datos, el orden MUST ser siempre el mismo.

#### Scenario: Franja tardía en una dirección cercana
- **WHEN** el cliente más cercano al origen tiene franja de 18:00 a 21:00 y otro, más lejano, tiene franja de 10:00 a 13:00
- **THEN** la ruta pone primero al cliente con franja de 10:00 a 13:00

#### Scenario: Misma franja
- **WHEN** tres pedidos tienen la misma franja
- **THEN** la ruta los ordena empezando por el más cercano al punto anterior y siguiendo siempre con el más cercano a la última parada

### Requirement: Carga de la ruta
El sistema SHALL calcular la carga de la ruta como la suma, en todas sus paradas, de la cantidad de bolsas de cada línea por el peso por bolsa de su producto, y SHALL mostrarla en kilogramos junto con el porcentaje de la capacidad del vehículo elegido.

#### Scenario: Carga con dos productos
- **WHEN** la ruta tiene un pedido con 10 bolsas de 15 kg y otro con 4 bolsas de 18 kg
- **THEN** la carga de la ruta es 222 kg

### Requirement: Sugerencia de vehículo
Al generar o regenerar la ruta, el sistema SHALL sugerir el vehículo activo de menor capacidad que puede llevar la carga. El administrador SHALL poder elegir otro vehículo activo, pero MUST NOT elegir uno cuya capacidad sea menor que la carga.

#### Scenario: Carga liviana
- **WHEN** la carga es 380 kg y hay vehículos activos de 450 kg y de 6.750 kg
- **THEN** el sistema sugiere el vehículo de 450 kg

#### Scenario: Carga sobre el vehículo chico
- **WHEN** la carga es 520 kg
- **THEN** el sistema sugiere el vehículo de 6.750 kg

#### Scenario: Vehículo chico en el taller
- **WHEN** la carga es 380 kg y el administrador cambia el vehículo sugerido por el de 6.750 kg
- **THEN** la ruta queda con el vehículo de 6.750 kg

#### Scenario: Vehículo sin capacidad suficiente
- **WHEN** la carga es 520 kg y el administrador intenta elegir el vehículo de 450 kg
- **THEN** el sistema rechaza el cambio e informa que la carga excede la capacidad de ese vehículo

### Requirement: Carga que excede a todos los vehículos
Si la carga supera la capacidad de todos los vehículos activos, el sistema SHALL avisarlo e indicar cuántos kilogramos sobran, sin quitar pedidos por su cuenta. La ruta MUST NOT iniciarse hasta que la carga quepa en el vehículo elegido.

#### Scenario: Error de tipeo en una cantidad
- **WHEN** un pedido tiene 600 bolsas por error y la carga suma 9.200 kg
- **THEN** la ruta muestra que la carga excede en 2.450 kg al vehículo de mayor capacidad y no permite iniciar el reparto

### Requirement: Kilómetros de la ruta
El sistema SHALL calcular los kilómetros de manejo de la ruta desde el origen, pasando por las paradas en su orden y volviendo al origen. En Borrador SHALL recalcularlos cada vez que cambian las paradas o su orden. Si Google no responde, la ruta MUST mostrar los kilómetros como pendientes.

#### Scenario: Reordenar recalcula los kilómetros
- **WHEN** el administrador cambia el orden de dos paradas de una ruta en Borrador
- **THEN** el sistema recalcula los kilómetros totales con el nuevo orden, incluido el regreso al origen

#### Scenario: Google no disponible
- **WHEN** Google no responde al calcular los kilómetros
- **THEN** la ruta muestra los kilómetros y el costo como pendientes y ofrece reintentar

### Requirement: Reordenar en Borrador
En una ruta en Borrador, el administrador SHALL poder mover una parada a otra posición. Si una parada queda antes que otra con franja de inicio más temprana, el sistema SHALL avisarlo en ambas paradas, sin impedir el cambio.

#### Scenario: Calle cortada
- **WHEN** el administrador sube la parada 4 a la posición 2 dentro de la misma franja
- **THEN** la ruta guarda el nuevo orden sin avisos

#### Scenario: Orden que rompe una franja
- **WHEN** el administrador pone un pedido con franja de 18:00 a 21:00 antes de uno con franja de 10:00 a 13:00
- **THEN** la ruta guarda el nuevo orden y marca ambas paradas con un aviso de franja

### Requirement: Cambios en los pedidos de una ruta en Borrador
Un pedido cancelado, con otra fecha de entrega o vuelto a un estado distinto de Confirmado MUST salir de la ruta en Borrador. Un pedido que queda Confirmado para la fecha después de generar la ruta MUST NOT agregarse solo: la ruta SHALL avisar que hay pedidos fuera de ella y permitir agregarlos al final.

#### Scenario: Cancelación después de generar la ruta
- **WHEN** el cliente desiste y el administrador cancela un pedido que estaba en la ruta en Borrador
- **THEN** el pedido sale de la ruta y el sistema recalcula la carga y los kilómetros

#### Scenario: Pedido confirmado más tarde
- **WHEN** el administrador confirma un pedido para la fecha de una ruta en Borrador
- **THEN** la ruta conserva su orden y muestra "1 pedido confirmado fuera de la ruta" con la opción de agregarlo al final

#### Scenario: Quitar una parada a mano
- **WHEN** el administrador quita una parada de la ruta en Borrador
- **THEN** el pedido sigue Confirmado y aparece entre los pedidos fuera de la ruta

### Requirement: Regenerar la ruta
En Borrador, el administrador SHALL poder regenerar la ruta: el sistema vuelve a tomar los pedidos Confirmados de la fecha, los ordena y sugiere el vehículo. Como regenerar descarta los ajustes manuales, el sistema MUST pedir confirmación antes.

#### Scenario: Regenerar tras ajustes manuales
- **WHEN** el administrador reordenó paradas y luego pide regenerar
- **THEN** el sistema advierte que se perderán los ajustes manuales y, si confirma, reemplaza el orden por uno nuevo

### Requirement: Iniciar el reparto
Al iniciar el reparto de una ruta en Borrador con al menos una parada, el sistema SHALL pasar todos sus pedidos a En reparto, registrándolo en el historial de cada pedido, y la ruta SHALL pasar a En curso. Desde ese momento el orden de las paradas MUST quedar fijo.

#### Scenario: Salida a repartir
- **WHEN** el administrador inicia el reparto de una ruta con cuatro paradas
- **THEN** los cuatro pedidos pasan a En reparto, la ruta pasa a En curso y ya no se puede reordenar

#### Scenario: Ruta sin paradas
- **WHEN** el administrador intenta iniciar una ruta sin paradas
- **THEN** el sistema no la inicia e informa que no hay pedidos para repartir

### Requirement: Seguimiento de la ruta en curso
En una ruta En curso, el sistema SHALL mostrar las paradas en orden con el cliente, la dirección, la franja, las bolsas, el enlace "Ver en Google Maps" y su estado, y SHALL permitir marcar cada parada como entregada o no entregada, aplicando las transiciones de pedido a Entregado o a Reprogramado.

#### Scenario: Parada entregada
- **WHEN** el administrador marca como entregada la parada 2
- **THEN** el pedido pasa a Entregado y la parada se muestra como entregada

#### Scenario: Cliente ausente
- **WHEN** el administrador marca como no entregada la parada 3
- **THEN** el pedido pasa a Reprogramado y la parada se muestra como no entregada

### Requirement: Término de la ruta
Una ruta En curso SHALL pasar a Terminada automáticamente cuando ninguno de sus pedidos sigue En reparto. Terminada MUST ser un estado final y la ruta MUST conservarse con su fecha, vehículo, paradas, kilómetros y costo.

#### Scenario: Última parada
- **WHEN** el administrador marca la última parada pendiente, como entregada o no entregada
- **THEN** la ruta pasa a Terminada

#### Scenario: Pedido reprogramado
- **WHEN** una ruta terminó con un pedido Reprogramado y el administrador lo vuelve a confirmar para otra fecha
- **THEN** la ruta terminada no cambia y el pedido puede entrar en la ruta de la nueva fecha

### Requirement: Navegación en Google Maps
La ruta SHALL ofrecer un enlace que abre Google Maps con las paradas en el orden de la ruta, partiendo del origen y volviendo a él. Si las paradas superan las que admite un enlace de Google Maps, el sistema SHALL dividir la ruta en tramos consecutivos, cada uno con su enlace. En una ruta En curso los enlaces MUST incluir solo las paradas pendientes y partir desde la ubicación actual del teléfono.

#### Scenario: Ruta corta
- **WHEN** la ruta tiene seis paradas
- **THEN** el sistema ofrece un solo enlace con el origen, las seis paradas en orden y la vuelta al origen

#### Scenario: Ruta larga
- **WHEN** la ruta tiene más paradas de las que admite un enlace
- **THEN** el sistema ofrece tramos numerados, cada uno empieza donde terminó el anterior y el último vuelve al origen

#### Scenario: Retomar a mitad de ruta
- **WHEN** la ruta está En curso con las dos primeras paradas ya entregadas
- **THEN** el enlace abre Google Maps desde la ubicación actual, con las paradas pendientes en orden y la vuelta al origen

### Requirement: Costo de combustible de la ruta
El sistema SHALL estimar el costo de combustible de la ruta como sus kilómetros divididos por el rendimiento del vehículo, multiplicados por el precio del litro de diésel, redondeado a pesos enteros. Al terminar la ruta, el sistema MUST congelar los kilómetros, el rendimiento, el precio del litro y el costo.

#### Scenario: Cálculo del costo
- **WHEN** la ruta recorre 38,4 km con un vehículo de 10 km/l y el diésel cuesta $1.000 el litro
- **THEN** el costo estimado es $3.840

#### Scenario: Costo congelado
- **WHEN** el precio del diésel cambia después de que la ruta terminó
- **THEN** la ruta terminada conserva el costo con que terminó

### Requirement: Costo y cobro del despacho
Cada ruta SHALL mostrar su costo de combustible, la suma de los cargos por despacho de los pedidos entregados en ella y la diferencia entre ambos. La sección Rutas SHALL listar las rutas con fecha, estado, vehículo, paradas, kilómetros, costo, cobrado y diferencia.

#### Scenario: Despacho a pérdida
- **WHEN** una ruta terminada costó $5.200 y sus pedidos entregados suman $4.000 en cargos por despacho
- **THEN** la ruta muestra una diferencia de -$1.200

#### Scenario: Pedido no entregado
- **WHEN** una ruta terminó con un pedido Reprogramado que tenía un cargo por despacho de $2.000
- **THEN** ese cargo no se suma a lo cobrado en esa ruta

### Requirement: Abrir Rutas
La sección Rutas SHALL mostrar la ruta de hoy si existe, la opción de generar la ruta de una fecha y la lista de rutas, en lugar del aviso de sección disponible próximamente.

#### Scenario: Abrir Rutas
- **WHEN** la persona autenticada abre la sección Rutas
- **THEN** el sistema muestra la ruta de hoy o la opción de generarla, y la lista de rutas
