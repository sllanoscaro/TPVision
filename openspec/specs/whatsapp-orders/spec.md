# whatsapp-orders Specification

## Purpose

Permite que los clientes hagan, revisen y corrijan sus pedidos con un formulario web que abren desde WhatsApp, de modo que el pedido registrado sea el que el cliente aceptó y el administrador solo deba confirmarlo.

## Requirements

### Requirement: Formulario de pedido
El sistema SHALL ofrecer un formulario web, que el cliente abre con un botón recibido por WhatsApp y sin iniciar sesión, con los productos activos y su precio por bolsa, el cargo por despacho, el total, la fecha y la franja de entrega preferidas. La fecha MUST estar entre mañana y 30 días después, en hora de Chile. El formulario MUST NOT mostrar el stock.

#### Scenario: Abrir el formulario
- **WHEN** un cliente registrado toca "Hacer un pedido"
- **THEN** ve los productos activos con su precio y el cargo por despacho, y elige bolsas, fecha y franja

#### Scenario: Total a la vista
- **WHEN** el cliente cambia las bolsas de un producto
- **THEN** el total, con el despacho, se actualiza antes de enviar

#### Scenario: Producto desactivado
- **WHEN** un producto está desactivado al abrirse el formulario
- **THEN** el formulario no lo ofrece

### Requirement: Enlace personal
Cada enlace al formulario SHALL corresponder al número de WhatsApp al que se envió, servir para un solo pedido o corrección y vencer a las 23 horas. El formulario MUST NOT mostrar el nombre, el celular ni la dirección registrados del cliente. El enlace MUST NOT dar acceso a otra parte de TPVision ni permitir aceptar un pedido.

#### Scenario: Enlace reenviado
- **WHEN** otra persona abre el enlace de un cliente registrado
- **THEN** no ve sus datos personales, y si envía un pedido, el resumen llega al WhatsApp del cliente

#### Scenario: Enlace desconocido
- **WHEN** alguien abre el formulario con un enlace que el sistema no emitió
- **THEN** ve que no es válido, sin productos ni precios

### Requirement: Identificación del cliente por su número
El sistema SHALL identificar a quien pide por su número de WhatsApp, comparado con el celular normalizado de los clientes. Un cliente registrado MUST NOT tener que ingresar sus datos. Un número que no es un celular chileno o que pertenece a un cliente desactivado SHALL recibir el contacto del administrador en vez del formulario.

#### Scenario: Cliente registrado
- **WHEN** un cliente activo envía el formulario
- **THEN** el pedido queda a su nombre, con su dirección habitual

#### Scenario: Cliente desactivado
- **WHEN** escribe un cliente desactivado
- **THEN** recibe el contacto del administrador, sin formulario

#### Scenario: Número extranjero
- **WHEN** escribe un número que no es un celular chileno
- **THEN** recibe el contacto del administrador, sin formulario

### Requirement: Registro de un cliente nuevo
Si el número no tiene cliente, el formulario SHALL pedir además nombre, dirección, comuna (solo Temuco o Padre Las Casas) y, de forma opcional, si acepta avisos de cargamento. Al enviarlo, el sistema SHALL registrar al cliente con ubicación pendiente y por revisar, junto con su pedido. El sistema MUST NOT crear dos clientes con el mismo celular.

#### Scenario: Primer pedido
- **WHEN** un número sin cliente envía el formulario con sus datos
- **THEN** quedan registrados el cliente, por revisar y con ubicación pendiente, y su pedido Pendiente

#### Scenario: Acepta avisos de cargamento
- **WHEN** el cliente nuevo marca que quiere recibir avisos de cargamento
- **THEN** queda suscrito, con la fecha y el formulario de pedido como medio

#### Scenario: No marca la casilla
- **WHEN** el cliente nuevo no marca la casilla de avisos
- **THEN** queda sin respuesta, no como dado de baja

#### Scenario: Registrado mientras llenaba el formulario
- **WHEN** el administrador registra ese mismo celular antes de que llegue el formulario
- **THEN** el pedido queda a nombre del cliente ya registrado, con la dirección que este tiene, y no se crea otro cliente

### Requirement: Pedido creado desde el formulario
Al recibir un formulario válido, el sistema SHALL crear un pedido Pendiente con los precios y el cargo por despacho vigentes en ese momento, y conservar los datos que envió el cliente. El pedido MUST NOT reservar stock ni confirmarse por sí solo.

#### Scenario: Pedido recibido
- **WHEN** un cliente envía el formulario con 10 bolsas de Pellet Sur 15 kg para el viernes de 18:00 a 21:00
- **THEN** existe un pedido Pendiente con esa línea, fecha y franja, y el sistema le envía el resumen

#### Scenario: Cambio de precio con el formulario abierto
- **WHEN** el precio de un producto cambia después de enviarse el formulario y antes de que el cliente lo complete
- **THEN** el pedido toma el precio vigente y el resumen lo muestra

### Requirement: Formulario que ya no es válido
El sistema MUST NOT crear ni modificar un pedido con un enlace usado o vencido, ni con datos no válidos. SHALL explicar el motivo en la misma página y cómo seguir. Un envío con datos no válidos MUST conservar lo que el cliente escribió y permitirle corregirlo con el mismo enlace.

#### Scenario: Envío repetido
- **WHEN** el cliente envía dos veces el mismo formulario, por ejemplo por una conexión lenta
- **THEN** existe un solo pedido, se envía un solo resumen y la página muestra ese pedido

#### Scenario: Otro pedido el mismo día
- **WHEN** el cliente abre un enlace con el que ya hizo un pedido y que no ha vencido
- **THEN** ve que ese pedido se recibió y puede empezar otro

#### Scenario: Sin bolsas
- **WHEN** el cliente envía el formulario sin indicar bolsas de ningún producto
- **THEN** no se crea un pedido, y la página indica el error y conserva la fecha y la franja

#### Scenario: Producto desactivado entretanto
- **WHEN** el cliente pide un producto que se desactivó después de abrir el formulario
- **THEN** no se crea un pedido, y la página indica cuál ya no está disponible

#### Scenario: Enlace vencido
- **WHEN** el cliente abre un enlace enviado hace 2 días
- **THEN** ve que venció y que debe escribir de nuevo por WhatsApp para recibir otro

### Requirement: Límite de pedidos pendientes
Un cliente MUST NOT tener más de 3 pedidos Pendientes hechos por WhatsApp. Al alcanzar el límite, el sistema SHALL mostrar el contacto del administrador sin crear otro pedido.

#### Scenario: Cuarto pedido
- **WHEN** un cliente con 3 pedidos Pendientes hechos por WhatsApp envía otro formulario
- **THEN** no se crea el pedido, y la página explica el límite y muestra el contacto del administrador

### Requirement: Resumen para el cliente
Después de crear o corregir un pedido desde WhatsApp, el sistema SHALL enviar al cliente un resumen con productos, bolsas, montos, despacho, total, dirección, fecha y franja, y los botones [Es correcto] y [Corregir]. El resumen MUST aclarar que la entrega queda acordada cuando el administrador confirme, e incluir su contacto por si la dirección no es correcta.

#### Scenario: Resumen de un pedido nuevo
- **WHEN** se crea un pedido desde el formulario
- **THEN** el cliente recibe el resumen con el mismo detalle y total que ve el administrador

### Requirement: Aceptación del cliente
Al tocar [Es correcto] en el resumen vigente de un pedido Pendiente o Confirmado, el sistema SHALL registrar que el cliente aceptó esa versión, con su fecha y hora, y agradecerle. Un toque repetido MUST NOT registrar otra aceptación ni enviar otra respuesta. La aceptación MUST NOT cambiar el estado del pedido.

#### Scenario: Resumen aceptado
- **WHEN** el cliente toca [Es correcto] en el resumen vigente
- **THEN** la aceptación queda en el historial, el pedido sigue Pendiente y el cliente recibe la confirmación de que se recibió

#### Scenario: Toque repetido
- **WHEN** el cliente vuelve a tocar [Es correcto] en el mismo resumen
- **THEN** no cambia nada y no recibe otro mensaje

#### Scenario: Pedido cancelado
- **WHEN** el cliente toca [Es correcto] en el resumen de un pedido Cancelado
- **THEN** no se registra la aceptación y recibe el contacto del administrador

### Requirement: Versión del resumen
Cada resumen SHALL corresponder a una versión del pedido, que cambia al modificarse sus productos, bolsas, dirección, fecha, franja o montos. Un botón de una versión anterior MUST NOT aceptar ni corregir el pedido: si sigue Pendiente, el sistema SHALL avisar que ese resumen ya no vale y enviar el vigente.

#### Scenario: Cambio del administrador antes de aceptar
- **WHEN** el administrador cambia la fecha de un pedido Pendiente y luego el cliente toca [Es correcto] en el resumen anterior
- **THEN** no queda aceptado, y el cliente recibe el aviso y el resumen con la fecha nueva

#### Scenario: Cambio después de aceptar
- **WHEN** el administrador cambia las bolsas de un pedido que el cliente ya aceptó
- **THEN** el pedido indica que el cliente aceptó una versión anterior

#### Scenario: Botón de otro cliente
- **WHEN** llega el toque de un botón desde un celular que no es el del cliente del pedido
- **THEN** el pedido no cambia

### Requirement: Corrección por el cliente
Al tocar [Corregir] en el resumen vigente de un pedido Pendiente, el sistema SHALL enviar un enlace al formulario con los productos, bolsas, fecha y franja del pedido. Al recibir los cambios, SHALL actualizar el mismo pedido, dejarlo Pendiente, registrar la corrección en el historial y enviar un resumen nuevo. En otro estado, SHALL responder con el contacto del administrador.

#### Scenario: Cambiar las bolsas
- **WHEN** el cliente corrige de 10 a 15 las bolsas de su pedido Pendiente
- **THEN** el mismo pedido queda con 15 bolsas y sin aceptación vigente, el historial muestra el cambio y el cliente recibe un resumen nuevo

#### Scenario: Pedido ya confirmado
- **WHEN** el cliente toca [Corregir] y el pedido ya está Confirmado
- **THEN** el pedido no cambia y el cliente recibe el contacto del administrador

#### Scenario: Confirmado mientras corregía
- **WHEN** el administrador confirma el pedido mientras el cliente tiene abierto el formulario de corrección, y luego el cliente lo envía
- **THEN** el pedido no cambia, y la página lo explica y muestra el contacto del administrador

#### Scenario: Modificado mientras corregía
- **WHEN** el administrador modifica el pedido Pendiente mientras el cliente tiene abierto el formulario de corrección, y luego el cliente lo envía
- **THEN** se conserva el cambio del administrador, la página lo explica y el cliente recibe por WhatsApp el resumen vigente

### Requirement: Pedidos por WhatsApp no disponibles
Si los pedidos por WhatsApp están apagados o no hay productos activos, el sistema SHALL responder solo con el contacto del administrador, y los enlaces ya enviados MUST NOT crear pedidos. Si Meta rechaza el botón, SHALL enviar el mismo texto con el enlace escrito.

#### Scenario: Pedidos apagados
- **WHEN** un cliente escribe y los pedidos por WhatsApp están apagados en producción
- **THEN** recibe la respuesta con el contacto del administrador, sin botón

#### Scenario: Meta rechaza el botón
- **WHEN** Meta rechaza el mensaje por un problema del botón
- **THEN** el cliente recibe el texto con el enlace al formulario y el contacto del administrador
