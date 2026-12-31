# orders Specification

## Purpose

Registra cada pedido de un cliente con su detalle de bolsas, dirección de entrega, monto total, pago y estado, conservando el historial de cada cambio para el control del negocio.

## Requirements

### Requirement: Registro de pedidos
El sistema SHALL permitir registrar un pedido para un cliente activo, con al menos una línea de detalle. Todo pedido nuevo MUST quedar en estado Pendiente y guardar su fecha y hora de creación. Cada pedido MUST tener cliente, dirección, cantidad de bolsas, monto total y estado.

#### Scenario: Pedido registrado
- **WHEN** el administrador elige un cliente activo, agrega una línea con un producto y una cantidad y guarda el pedido
- **THEN** el sistema guarda el pedido en estado Pendiente con su fecha de creación y lo muestra en la lista de pedidos

#### Scenario: Pedido sin líneas
- **WHEN** el administrador intenta guardar un pedido sin ninguna línea
- **THEN** el sistema no lo guarda e informa que debe agregar al menos un producto

#### Scenario: Pedido sin cliente
- **WHEN** el administrador intenta guardar un pedido sin elegir un cliente
- **THEN** el sistema no lo guarda e informa que debe elegir un cliente

### Requirement: Dirección de entrega del pedido
Al crear un pedido, el sistema SHALL copiar en él la dirección, la comuna y la ubicación habituales del cliente, o dejarlo con ubicación pendiente si el cliente no la tiene. El administrador SHALL poder cambiar la dirección y la comuna solo para ese pedido, ubicándolas con previsualización y confirmación. La comuna del pedido MUST ser Temuco o Padre Las Casas.

#### Scenario: Entrega en otra dirección
- **WHEN** el administrador cambia la dirección de un pedido a la casa de un familiar del cliente y confirma la ubicación
- **THEN** el pedido guarda la dirección y la ubicación nuevas, y el cliente conserva su dirección habitual

#### Scenario: Pedido de un cliente ubicado
- **WHEN** el administrador crea un pedido para un cliente con ubicación
- **THEN** el pedido copia la dirección, la comuna y la ubicación del cliente sin consultar de nuevo a Google

#### Scenario: Pedido de un cliente con ubicación pendiente
- **WHEN** el administrador crea un pedido para un cliente con ubicación pendiente
- **THEN** el pedido queda con ubicación pendiente y el sistema avisa que no podrá entrar en una ruta hasta corregirla

### Requirement: Líneas de detalle
Cada línea SHALL indicar un producto activo y una cantidad entera de bolsas mayor que cero, y MUST guardar el precio por bolsa vigente al agregarla. Un pedido MUST NOT repetir un mismo producto en dos líneas. La cantidad de bolsas del pedido SHALL ser la suma de sus líneas.

#### Scenario: Pedido con dos productos
- **WHEN** el pedido tiene 10 bolsas de un producto y 5 de otro
- **THEN** la cantidad de bolsas del pedido es 15 y cada línea muestra su propio precio por bolsa

#### Scenario: Cantidad inválida
- **WHEN** el administrador ingresa una cantidad vacía, cero, negativa o con decimales
- **THEN** el sistema no guarda la línea e indica que la cantidad no es válida

#### Scenario: Producto repetido
- **WHEN** el administrador agrega un producto que ya está en otra línea del mismo pedido
- **THEN** el sistema no crea una segunda línea y pide modificar la cantidad de la línea existente

### Requirement: Cargo por despacho configurable
El sistema SHALL permitir configurar, desde la sección Pedidos, un valor fijo de cargo por despacho, entero y no negativo, igual para Temuco y Padre Las Casas. Cada pedido nuevo SHALL tomar ese valor y el administrador SHALL poder cambiarlo en cada pedido.

#### Scenario: Pedido nuevo con el cargo configurado
- **WHEN** el cargo configurado es $2.000 y el administrador crea un pedido
- **THEN** el pedido toma $2.000 como cargo por despacho

#### Scenario: Cambio del valor configurado
- **WHEN** el administrador cambia el cargo configurado de $2.000 a $2.500
- **THEN** los pedidos nuevos toman $2.500 y los pedidos existentes conservan su cargo

#### Scenario: Cargo distinto en un pedido
- **WHEN** el administrador cambia el cargo por despacho de un pedido a $0
- **THEN** ese pedido usa $0 y el valor configurado no cambia

### Requirement: Monto total
El sistema SHALL calcular el monto total del pedido como la suma de cantidad × precio por bolsa de cada línea, más el cargo por despacho, más un ajuste manual opcional en pesos enteros, negativo para descuentos o positivo para recargos. El monto total MUST NOT ser negativo.

#### Scenario: Cálculo con descuento
- **WHEN** el pedido tiene 10 bolsas a $4.500, un cargo por despacho de $2.000 y un ajuste de -$3.000
- **THEN** el monto total es $44.000 y el sistema muestra por separado el subtotal, el despacho y el ajuste

#### Scenario: Recalculo al editar
- **WHEN** el administrador cambia la cantidad de una línea en un pedido con ajuste
- **THEN** el sistema recalcula el monto total y mantiene el ajuste

#### Scenario: Total negativo
- **WHEN** el ajuste haría que el monto total quede bajo cero
- **THEN** el sistema no guarda el cambio e informa que el total no puede ser negativo

### Requirement: Fecha y franja de entrega
El pedido SHALL guardar una fecha de entrega y una franja horaria con hora de inicio anterior a la de término. Al elegir la fecha, el sistema SHALL sugerir la franja habitual del cliente según sea día laboral o fin de semana; los feriados cuentan como días laborales. El administrador MUST confirmar o cambiar la franja sugerida.

#### Scenario: Sugerencia según el día
- **WHEN** el cliente tiene franja de 18:00 a 21:00 en días laborales y el administrador elige un miércoles como fecha de entrega
- **THEN** el sistema propone la franja de 18:00 a 21:00, que el administrador puede aceptar o cambiar

#### Scenario: Cliente sin horario habitual para ese día
- **WHEN** el administrador elige un sábado y el cliente no tiene franja de fin de semana
- **THEN** el sistema no sugiere franja y el administrador la ingresa

#### Scenario: Franja inválida
- **WHEN** el administrador ingresa una franja cuya hora de inicio es igual o posterior a la de término
- **THEN** el sistema no la guarda e informa que la franja no es válida

### Requirement: Estados y transiciones
Los estados del pedido SHALL ser Pendiente, Confirmado, En reparto, Entregado, Finalizado, Cancelado y Reprogramado. Las transiciones manuales permitidas MUST ser: Pendiente a Confirmado o Cancelado; Confirmado a En reparto o Cancelado; En reparto a Entregado o Reprogramado; Reprogramado a Confirmado. El sistema MUST rechazar cualquier otra transición.

#### Scenario: Transición permitida
- **WHEN** el administrador cambia un pedido Confirmado a En reparto
- **THEN** el sistema guarda el nuevo estado

#### Scenario: Transición no permitida
- **WHEN** se intenta pasar un pedido Pendiente directamente a Entregado, o cambiar el estado de un pedido Finalizado o Cancelado
- **THEN** el sistema rechaza el cambio e informa que la transición no está permitida

### Requirement: Confirmación manual
El paso a Confirmado SHALL ser manual: el administrador confirma que se acordó la entrega con el cliente. El sistema MUST exigir fecha y franja de entrega para confirmar, y MUST verificar el stock según el requisito "Verificación de stock al reservar bolsas".

#### Scenario: Confirmar con entrega acordada
- **WHEN** el administrador confirma un pedido Pendiente que tiene fecha y franja de entrega, y hay disponible suficiente para todas sus líneas
- **THEN** el pedido pasa a Confirmado

#### Scenario: Confirmar sin entrega acordada
- **WHEN** el administrador intenta confirmar un pedido sin fecha o sin franja de entrega
- **THEN** el sistema no lo confirma e informa que falta acordar la entrega

### Requirement: Entrega y reprogramación
Al pasar un pedido a Entregado, el sistema SHALL guardar la fecha y hora real de entrega. Si la entrega no se pudo realizar, el pedido SHALL pasar a Reprogramado y el administrador SHALL devolverlo manualmente a Confirmado con una nueva fecha y franja de entrega.

#### Scenario: Entrega realizada
- **WHEN** el administrador marca como entregado un pedido En reparto
- **THEN** el pedido pasa a Entregado y guarda la fecha y hora real de entrega

#### Scenario: Entrega fallida
- **WHEN** el cliente no estaba y el administrador marca el pedido En reparto como no entregado
- **THEN** el pedido pasa a Reprogramado

#### Scenario: Vuelta a Confirmado
- **WHEN** el administrador ingresa una nueva fecha y franja para un pedido Reprogramado y lo confirma
- **THEN** el pedido pasa a Confirmado con la nueva fecha y franja

### Requirement: Pago del pedido
El sistema SHALL registrar si el pedido está pagado, como un dato independiente del estado. El pago SHALL poder marcarse o desmarcarse en cualquier estado salvo Cancelado y Finalizado. Un pedido pagado MUST NOT cancelarse: primero hay que desmarcar el pago.

#### Scenario: Pago antes del despacho
- **WHEN** el administrador marca como pagado un pedido Confirmado
- **THEN** el pedido queda pagado y sigue en Confirmado

#### Scenario: Pago en pedido cancelado
- **WHEN** se intenta marcar como pagado un pedido Cancelado
- **THEN** el sistema rechaza el cambio

#### Scenario: Cancelar un pedido pagado
- **WHEN** el administrador intenta cancelar un pedido pagado
- **THEN** el sistema no lo cancela e informa que primero debe desmarcar el pago

### Requirement: Finalización automática
El sistema SHALL pasar un pedido a Finalizado automáticamente cuando quede entregado y pagado, sin importar cuál de las dos cosas ocurra primero. Finalizado MUST ser un estado final.

#### Scenario: Pagado después de entregar
- **WHEN** el administrador marca como pagado un pedido Entregado
- **THEN** el pedido pasa a Finalizado

#### Scenario: Pagado antes de entregar
- **WHEN** el administrador marca como entregado un pedido En reparto que ya estaba pagado
- **THEN** el pedido pasa a Entregado y luego a Finalizado, y el historial registra ambos cambios

### Requirement: Cancelación
El sistema SHALL permitir cancelar un pedido solo en estado Pendiente o Confirmado. Cancelado MUST ser un estado final.

#### Scenario: Cancelar un pedido confirmado
- **WHEN** el cliente desiste y el administrador cancela un pedido Confirmado no pagado
- **THEN** el pedido pasa a Cancelado

#### Scenario: Cancelar en reparto
- **WHEN** se intenta cancelar un pedido En reparto
- **THEN** el sistema rechaza el cambio

### Requirement: Edición según el estado
En Pendiente y Confirmado el sistema SHALL permitir editar líneas, dirección, comuna, fecha, franja, cargo por despacho y ajuste. En En reparto SHALL permitir solo agregar líneas o aumentar cantidades. En Reprogramado SHALL permitir solo cambiar fecha y franja. Desde Entregado en adelante MUST NOT permitir editar esos datos.

#### Scenario: Bolsa adicional durante el reparto
- **WHEN** el cliente pide una bolsa más mientras el pedido está En reparto
- **THEN** el administrador aumenta la cantidad, el sistema recalcula el monto total y registra la modificación en el historial

#### Scenario: Reducir cantidades durante el reparto
- **WHEN** se intenta quitar una línea, reducir una cantidad o cambiar el cargo o el ajuste de un pedido En reparto
- **THEN** el sistema rechaza el cambio

#### Scenario: Pedido entregado
- **WHEN** se intenta modificar las líneas, la dirección o el monto de un pedido Entregado o Finalizado
- **THEN** el sistema rechaza el cambio

### Requirement: Historial del pedido
El sistema SHALL registrar cada cambio de estado del pedido con el estado anterior, el nuevo y la fecha y hora, las bolsas agregadas durante el reparto, cada operación hecha con stock insuficiente, con las bolsas faltantes por producto, y las aceptaciones y correcciones del cliente desde WhatsApp. El historial MUST NOT poder modificarse ni eliminarse, y SHALL mostrarse en el detalle del pedido.

#### Scenario: Consulta del historial
- **WHEN** el administrador abre el detalle de un pedido que pasó por Pendiente, Confirmado y En reparto
- **THEN** el sistema muestra esos cambios en orden, con su fecha y hora

#### Scenario: Operación con stock insuficiente en el historial
- **WHEN** el administrador abre el detalle de un pedido que se confirmó igual con 8 bolsas faltantes de Pellet Sur 15 kg
- **THEN** el historial muestra, junto al paso a Confirmado, que se confirmó con 8 bolsas faltantes de Pellet Sur 15 kg

#### Scenario: Corrección del cliente en el historial
- **WHEN** el administrador abre el detalle de un pedido que el cliente corrigió de 10 a 15 bolsas y luego aceptó
- **THEN** el historial muestra la corrección, con lo que cambió, y la aceptación, cada una con su fecha y hora

### Requirement: Conservación de pedidos
El sistema MUST NOT permitir eliminar pedidos. Un pedido que no se concretará SHALL cancelarse para conservar el registro histórico.

#### Scenario: Intento de eliminar un pedido
- **WHEN** se solicita eliminar un pedido
- **THEN** el sistema rechaza la solicitud y el pedido se conserva

### Requirement: Lista de pedidos
La sección Pedidos SHALL mostrar los pedidos con cliente, comuna, fecha y franja de entrega, cantidad de bolsas, monto total, estado y si está pagado, e identificar los hechos por WhatsApp. La lista SHALL poder filtrarse por estado, por rango de fechas de entrega, por producto y por los hechos por WhatsApp, y los filtros SHALL poder combinarse.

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

#### Scenario: Filtrar los hechos por WhatsApp
- **WHEN** el administrador filtra por los hechos por WhatsApp y por el estado Pendiente
- **THEN** el sistema muestra solo los pedidos Pendientes que hicieron los clientes desde WhatsApp

### Requirement: Corregir también la dirección del cliente
Al confirmar una nueva dirección en un pedido, el sistema SHALL ofrecer la opción "Actualizar también la dirección habitual del cliente", desmarcada por defecto. Si el administrador la marca, el cliente SHALL guardar la misma dirección, comuna y ubicación. Los demás pedidos MUST conservar la suya.

#### Scenario: Pin mal ubicado en la dirección habitual
- **WHEN** el administrador corrige en un pedido una dirección que Google había ubicado mal, marca la opción y confirma
- **THEN** el pedido y el cliente quedan con la dirección corregida, y los pedidos siguientes del cliente la copian

#### Scenario: Entrega puntual en otra dirección
- **WHEN** el administrador cambia la dirección de un pedido y deja la opción desmarcada
- **THEN** solo el pedido cambia y el cliente conserva su dirección habitual

### Requirement: Ver la dirección del pedido en Google Maps
El detalle de un pedido ubicado SHALL ofrecer el enlace "Ver en Google Maps" a su dirección de entrega. Si el pedido tiene ubicación pendiente, el detalle SHALL indicarlo y ofrecer corregir la dirección mientras el estado lo permita.

#### Scenario: Revisar la ubicación antes de salir
- **WHEN** el administrador abre el detalle de un pedido ubicado y toca "Ver en Google Maps"
- **THEN** se abre Google Maps en la ubicación de la dirección de entrega

#### Scenario: Pedido sin ubicación
- **WHEN** el administrador abre el detalle de un pedido Confirmado con ubicación pendiente
- **THEN** el detalle indica que la ubicación está pendiente y ofrece corregir la dirección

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

### Requirement: Origen del pedido
Cada pedido SHALL guardar si lo registró el administrador o lo hizo el cliente desde WhatsApp. El origen MUST NOT cambiar al editar el pedido. Los pedidos anteriores a este dato SHALL figurar como registrados por el administrador.

#### Scenario: Pedido editado por el administrador
- **WHEN** el administrador edita un pedido hecho por WhatsApp
- **THEN** el pedido sigue figurando como hecho por WhatsApp

### Requirement: Aceptación del cliente a la vista
En los pedidos hechos por WhatsApp en Pendiente o Confirmado, la lista y el detalle SHALL indicar si el cliente aceptó el pedido vigente, si aceptó una versión anterior o si no lo ha aceptado. Al confirmar un pedido sin aceptación vigente, el sistema SHALL advertirlo, y MUST permitir confirmar igual.

#### Scenario: Pedido aceptado
- **WHEN** el administrador abre un pedido que el cliente aceptó y que no ha cambiado
- **THEN** ve que el cliente lo aceptó, con la fecha y hora

#### Scenario: Cambio posterior a la aceptación
- **WHEN** el administrador cambia la fecha de un pedido aceptado
- **THEN** la lista y el detalle indican que el cliente aceptó una versión anterior

#### Scenario: Confirmar sin aceptación
- **WHEN** el administrador confirma un pedido hecho por WhatsApp que el cliente no ha aceptado
- **THEN** el sistema se lo advierte antes de confirmar y le permite continuar

### Requirement: Contador de pedidos de WhatsApp pendientes
El menú SHALL mostrar junto a Pedidos cuántos pedidos hechos por WhatsApp están Pendientes, en pantallas anchas y angostas, y actualizarse sin recargar la página. Sin pedidos en ese estado MUST NOT mostrarse un número. El contador MUST tener un texto que explique qué cuenta para los lectores de pantalla.

#### Scenario: Llega un pedido
- **WHEN** un cliente hace un pedido por WhatsApp mientras el administrador tiene TPVision abierto
- **THEN** el contador aumenta en uno sin que recargue la página

#### Scenario: Pedido confirmado
- **WHEN** el administrador confirma el único pedido de WhatsApp Pendiente
- **THEN** el contador desaparece

#### Scenario: Pedido registrado por el administrador
- **WHEN** el administrador registra un pedido y queda Pendiente
- **THEN** el contador no cambia

#### Scenario: Acceso sin sesión
- **WHEN** alguien sin sesión consulta esa cantidad
- **THEN** el sistema rechaza la solicitud
