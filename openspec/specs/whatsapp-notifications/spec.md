# whatsapp-notifications Specification

## Purpose

Mantiene informados por WhatsApp a los clientes sobre el estado de sus pedidos desde el número propio del negocio, deja registro de cada aviso y de su entrega, y responde a los mensajes entrantes con el contacto del administrador.

## Requirements

### Requirement: Cambios de estado que avisan al cliente
Cuando un pedido pasa a Confirmado, En reparto, Entregado o Reprogramado, el sistema SHALL generar un aviso de WhatsApp para su cliente. La cancelación SHALL avisar solo si el pedido estaba Confirmado. El registro de un pedido en Pendiente, el paso a Finalizado y la cancelación desde Pendiente MUST NOT generar avisos.

#### Scenario: Pedido confirmado
- **WHEN** el administrador confirma un pedido Pendiente con fecha y franja de entrega
- **THEN** el sistema genera un aviso de confirmación para el cliente del pedido

#### Scenario: Pedido reprogramado y vuelto a confirmar
- **WHEN** un pedido pasa a Reprogramado porque no se pudo entregar, y luego el administrador lo devuelve a Confirmado con una nueva fecha y franja
- **THEN** el sistema genera un aviso de reprogramación y, después, un aviso de confirmación con la nueva fecha y franja

#### Scenario: Pedido en reparto
- **WHEN** un pedido pasa a En reparto, ya sea desde su detalle o al iniciar la ruta del día
- **THEN** el sistema genera un aviso de reparto para el cliente del pedido

#### Scenario: Pedido entregado y pagado
- **WHEN** un pedido pagado pasa a Entregado y por eso pasa también a Finalizado
- **THEN** el sistema genera solo el aviso de entrega, y ninguno por Finalizado

#### Scenario: Cancelación de un pedido confirmado
- **WHEN** el administrador cancela un pedido Confirmado
- **THEN** el sistema genera un aviso de cancelación para el cliente del pedido

#### Scenario: Cancelación de un pedido pendiente
- **WHEN** el administrador cancela un pedido Pendiente
- **THEN** el sistema no genera ningún aviso

#### Scenario: Pedido nuevo
- **WHEN** el administrador registra un pedido, que queda Pendiente
- **THEN** el sistema no genera ningún aviso

### Requirement: Contenido de los avisos
Cada aviso de un pedido SHALL enviarse con una plantilla de categoría utilidad aprobada por Meta para su estado, y los avisos de cargamento y la invitación, con plantillas de categoría marketing. Todos SHALL estar en español e incluir el nombre del cliente. El aviso de confirmación MUST incluir la fecha y la franja de entrega. Los avisos MUST NOT incluir montos ni el estado de pago.

#### Scenario: Aviso de confirmación con fecha y franja
- **WHEN** se envía el aviso de un pedido confirmado para el 23 de diciembre entre las 10:00 y las 13:00
- **THEN** el mensaje que recibe el cliente indica esa fecha y esa franja

#### Scenario: Plantilla no aprobada
- **WHEN** Meta rechaza el envío porque la plantilla del estado no existe o no está aprobada
- **THEN** el aviso queda fallido con un motivo que indica el problema de la plantilla

### Requirement: Destinatario del aviso
El sistema SHALL enviar cada aviso al celular normalizado que tenga el cliente del pedido en el momento del envío.

#### Scenario: Cliente que cambió de celular
- **WHEN** el administrador corrige el celular de un cliente antes de que se envíe un aviso pendiente de su pedido
- **THEN** el aviso se envía al celular corregido

#### Scenario: Celular sin WhatsApp
- **WHEN** Meta informa que el celular del cliente no puede recibir mensajes de WhatsApp
- **THEN** el aviso queda fallido con un motivo legible, sin reintentos

### Requirement: El aviso no afecta al cambio de estado
El aviso SHALL quedar registrado junto con el cambio de estado que lo origina, y enviarse solo después de que ese cambio quede guardado. Un error de WhatsApp MUST NOT impedir, deshacer ni demorar un cambio de estado.

#### Scenario: WhatsApp no disponible
- **WHEN** el administrador confirma un pedido y la API de WhatsApp no responde
- **THEN** el pedido queda Confirmado y su aviso queda pendiente de reintento

#### Scenario: Cambio de estado rechazado
- **WHEN** el sistema rechaza una transición, por ejemplo por stock insuficiente sin autorización
- **THEN** no se registra ni se envía ningún aviso

### Requirement: Estado de entrega de cada aviso
Cada aviso SHALL tener un estado: pendiente, enviado, entregado, leído o fallido. El sistema SHALL actualizarlo con los estados que informa Meta y MUST NOT retroceder a un estado anterior cuando estos llegan desordenados.

#### Scenario: Aviso leído
- **WHEN** Meta informa que el cliente leyó el mensaje de un aviso enviado
- **THEN** el aviso pasa a leído

#### Scenario: Estados desordenados
- **WHEN** Meta informa primero que el mensaje fue leído y después que fue entregado
- **THEN** el aviso queda en leído

#### Scenario: Fallo informado después del envío
- **WHEN** Meta acepta un mensaje y luego informa que no pudo entregarlo
- **THEN** el aviso pasa a fallido con el motivo informado

### Requirement: Reintentos sin duplicados
El sistema SHALL reintentar los avisos que fallen por errores transitorios, con esperas crecientes, hasta un número máximo de intentos; al agotarlos, el aviso queda fallido. Los errores permanentes MUST dejar el aviso fallido sin reintentos. Un aviso MUST NOT enviarse dos veces.

#### Scenario: Error transitorio
- **WHEN** el envío de un aviso falla por un límite de tasa o un error temporal de Meta
- **THEN** el sistema lo vuelve a intentar más tarde, y el aviso queda enviado cuando Meta lo acepta

#### Scenario: Intentos agotados
- **WHEN** un aviso falla por errores transitorios en todos los intentos permitidos
- **THEN** el aviso queda fallido con el motivo del último intento

#### Scenario: Reinicio durante el envío
- **WHEN** el proceso de envío se reinicia después de que Meta aceptó un aviso
- **THEN** el aviso no se vuelve a enviar

### Requirement: Orden de los avisos de un pedido
Los avisos de un mismo pedido SHALL enviarse en el orden en que ocurrieron sus cambios de estado.

#### Scenario: Aviso anterior en reintento
- **WHEN** el aviso de confirmación de un pedido espera un reintento y el pedido pasa a En reparto
- **THEN** el aviso de reparto se envía después del de confirmación

### Requirement: Verificación del webhook
El sistema SHALL ofrecer un webhook público por HTTPS, sin sesión, para los eventos de WhatsApp. Al recibir la solicitud de verificación de Meta, SHALL responder con el desafío solo si el token de verificación coincide con el configurado.

#### Scenario: Verificación correcta
- **WHEN** Meta envía la solicitud de verificación con el token configurado
- **THEN** el webhook responde con el desafío recibido

#### Scenario: Token incorrecto
- **WHEN** llega una solicitud de verificación con otro token
- **THEN** el webhook la rechaza sin devolver el desafío

### Requirement: Firma de los eventos del webhook
El sistema SHALL procesar un evento del webhook solo si su firma `X-Hub-Signature-256` corresponde al cuerpo recibido y al secreto de la app de Meta. Un evento sin firma o con una firma inválida MUST rechazarse sin procesarse ni guardarse.

#### Scenario: Evento firmado
- **WHEN** llega un evento con una firma válida
- **THEN** el sistema lo procesa y responde con éxito

#### Scenario: Firma inválida
- **WHEN** llega un evento sin firma o con una firma que no corresponde al cuerpo
- **THEN** el sistema lo rechaza y no cambia ningún aviso ni registra ningún mensaje

### Requirement: Eventos repetidos del webhook
El sistema SHALL procesar cada mensaje entrante y cada estado de entrega una sola vez, aunque Meta entregue el mismo evento más de una vez.

#### Scenario: Mensaje entregado dos veces
- **WHEN** Meta envía dos veces el mismo mensaje entrante
- **THEN** el mensaje queda registrado una sola vez y recibe a lo más una respuesta automática

### Requirement: Registro de mensajes entrantes
El sistema SHALL guardar cada mensaje que un cliente o un número desconocido envíe al número del negocio, con su celular, fecha y hora, tipo y texto si lo tiene. Si el celular corresponde a un cliente registrado, el mensaje SHALL quedar asociado a ese cliente.

#### Scenario: Mensaje de un cliente registrado
- **WHEN** un cliente registrado escribe al número del negocio
- **THEN** el mensaje queda guardado y asociado a ese cliente

#### Scenario: Mensaje sin texto
- **WHEN** un número desconocido envía una foto o un audio
- **THEN** el mensaje queda guardado con su tipo y sin asociarse a ningún cliente

### Requirement: Respuesta automática con el contacto del administrador
El sistema SHALL responder a un mensaje entrante con el contacto del administrador y, si el número puede pedir por WhatsApp, el botón para hacerlo. Lo hace una vez cada 24 horas por número, salvo que después reciba un aviso de cargamento o venza su enlace para pedir. Una reacción o el toque de un botón de suscripción, baja o resumen MUST NOT recibir esta respuesta ni contar para el límite. El administrador MUST NOT recibir avisos por mensajes entrantes.

#### Scenario: Primer mensaje del día
- **WHEN** un número que no recibió la respuesta automática en las últimas 24 horas escribe al número del negocio
- **THEN** el sistema le responde con el contacto del administrador

#### Scenario: Mensajes seguidos
- **WHEN** el mismo número vuelve a escribir 2 horas después de recibir la respuesta automática
- **THEN** el mensaje queda guardado y el sistema no vuelve a responder

#### Scenario: Contacto no configurado
- **WHEN** llega un mensaje entrante y el contacto del administrador no está configurado
- **THEN** el mensaje queda guardado y el sistema no responde

#### Scenario: Reacción a un aviso
- **WHEN** un cliente reacciona con un emoji a un aviso de su pedido
- **THEN** la reacción queda guardada y el sistema no responde

#### Scenario: Baja y luego una consulta
- **WHEN** un cliente toca el botón de baja y un minuto después escribe una pregunta
- **THEN** recibe la confirmación de la baja y, por la pregunta, la respuesta con el contacto del administrador

#### Scenario: Número que puede pedir
- **WHEN** un cliente activo escribe y los pedidos por WhatsApp están disponibles
- **THEN** la respuesta incluye el contacto del administrador y el botón "Hacer un pedido"

#### Scenario: Respuesta a un aviso de cargamento
- **WHEN** un cliente recibió la respuesta automática en la mañana, recibe un aviso de cargamento en la tarde y le contesta
- **THEN** recibe otra vez la respuesta automática, con el botón para pedir

#### Scenario: Enlace vencido
- **WHEN** el enlace para pedir de un número venció hace un minuto y el cliente vuelve a escribir
- **THEN** recibe otra vez la respuesta automática, con un enlace nuevo

### Requirement: Contacto del administrador
El sistema SHALL permitir al administrador configurar el celular que la respuesta automática entrega como contacto, con las mismas reglas de normalización y validación del celular de los clientes. La respuesta automática MUST incluir un enlace que abra un chat de WhatsApp con ese celular.

#### Scenario: Configurar el contacto
- **WHEN** el administrador guarda su celular escrito como `9 1234 5678`
- **THEN** el sistema lo guarda como `+56912345678` y las respuestas siguientes incluyen un enlace a ese número

#### Scenario: Celular inválido
- **WHEN** el administrador intenta guardar un teléfono fijo como contacto
- **THEN** el sistema no lo guarda e informa que el celular no es válido

### Requirement: Avisos en el detalle del pedido
El detalle del pedido SHALL mostrar sus avisos de WhatsApp y los resúmenes enviados al cliente, del más reciente al más antiguo, con el estado que los originó o la versión del resumen, la fecha y hora de creación, el estado de entrega y, si fallaron, un motivo legible. Solo el administrador autenticado MUST poder consultarlos.

#### Scenario: Revisar si el cliente recibió el aviso
- **WHEN** el administrador abre el detalle de un pedido cuyo aviso de reparto fue entregado
- **THEN** ve el aviso de reparto con su fecha y hora y el estado entregado

#### Scenario: Aviso fallido
- **WHEN** el administrador abre el detalle de un pedido cuyo aviso falló
- **THEN** ve el aviso como fallido junto con el motivo

#### Scenario: Acceso sin sesión
- **WHEN** alguien sin sesión consulta los avisos de un pedido
- **THEN** el sistema rechaza la solicitud

#### Scenario: Resumen enviado al cliente
- **WHEN** el administrador abre el detalle de un pedido hecho por WhatsApp cuyo segundo resumen fue leído
- **THEN** ve ese resumen, con su versión, su fecha y hora y el estado leído

### Requirement: Envío simulado fuera de producción
Si no está configurado el envío real, el sistema SHALL registrar los avisos y las respuestas automáticas como enviados por un emisor simulado, sin llamar a Meta. El entorno local MUST NOT enviar mensajes a celulares de clientes reales.

#### Scenario: Entorno local por defecto
- **WHEN** el administrador confirma un pedido en el entorno local sin credenciales de Meta
- **THEN** el aviso queda registrado como enviado por el emisor simulado y ningún mensaje sale hacia Meta

### Requirement: Credenciales de Meta protegidas
Las credenciales de Meta SHALL leerse solo de variables de entorno y MUST NOT aparecer en respuestas de la API, en registros ni en mensajes de error.

#### Scenario: Error de autenticación con Meta
- **WHEN** Meta rechaza un envío porque el token venció
- **THEN** el aviso queda fallido con un motivo que indica el problema de credenciales, sin mostrar el token

### Requirement: Vista previa del aviso de cargamento
Antes de enviar un aviso de cargamento, el sistema SHALL mostrar el texto que recibirá el cliente, con los productos del cargamento, y la lista y cantidad de destinatarios. El aviso MUST NOT incluir precios ni cantidades de bolsas. El envío SHALL requerir una confirmación que indique cuántos clientes lo recibirán.

#### Scenario: Revisar antes de enviar
- **WHEN** el administrador abre el aviso de un cargamento con Pellet Sur 15 kg y hay 12 clientes suscritos
- **THEN** ve el texto con ese producto, los 12 destinatarios y la opción de enviar a 12 clientes

#### Scenario: Volver sin enviar
- **WHEN** el administrador sale de la vista previa o no confirma el envío
- **THEN** ningún cliente recibe el aviso

#### Scenario: Sin destinatarios
- **WHEN** ningún cliente cumple las condiciones para recibir el aviso
- **THEN** el sistema explica el motivo y no permite enviar

### Requirement: Destinatarios del aviso de cargamento
Los destinatarios SHALL ser los clientes activos que aceptan avisos de cargamento. El administrador SHALL poder acotarlos por comuna, por producto comprado y por fecha del último pedido, sin contar los pedidos cancelados. El sistema MUST NOT enviar el aviso a un cliente que no estaba en la lista confirmada ni a uno que no acepta estos avisos.

#### Scenario: Filtros combinados
- **WHEN** el administrador filtra por Temuco y por clientes que compraron Pellet Sur 15 kg
- **THEN** la lista muestra solo los clientes suscritos de Temuco con un pedido no cancelado de ese producto

#### Scenario: Pedido cancelado
- **WHEN** el único pedido de un cliente con el producto filtrado está cancelado
- **THEN** ese cliente no aparece entre los destinatarios

#### Scenario: Baja antes de confirmar
- **WHEN** un cliente de la lista se da de baja mientras el administrador revisa la vista previa, y luego el administrador confirma
- **THEN** el aviso sale a los demás clientes y el sistema informa que uno quedó fuera

#### Scenario: Baja antes del envío
- **WHEN** un cliente se da de baja mientras su aviso espera en la cola
- **THEN** el aviso no se envía y queda fallido con ese motivo

#### Scenario: Cargamento anulado antes del envío
- **WHEN** el administrador anula un cargamento con avisos en la cola
- **THEN** los avisos que aún no salen no se envían y quedan fallidos con ese motivo

### Requirement: Un aviso por cliente y cargamento
Un cliente MUST NOT recibir dos veces el aviso del mismo cargamento, aunque el administrador confirme dos veces o envíe con otros filtros. Un cliente cuyo aviso falló SHALL poder incluirse en otro envío, salvo que no se sepa si le llegó. Si Meta lo limitó, el sistema SHALL esperar 24 horas antes de volver a ofrecerlo.

#### Scenario: Segundo envío con otra comuna
- **WHEN** el administrador ya avisó a los clientes de Temuco y prepara otro envío del mismo cargamento sin filtro de comuna
- **THEN** los destinatarios son solo los clientes que aún no recibieron ese aviso

#### Scenario: Doble confirmación
- **WHEN** la misma confirmación llega dos veces al sistema
- **THEN** cada cliente recibe un solo aviso

#### Scenario: Plantilla sin aprobar
- **WHEN** todos los avisos fallan porque la plantilla no está aprobada, y el administrador vuelve a enviar cuando Meta la aprueba
- **THEN** los mismos clientes aparecen como destinatarios y reciben el aviso

### Requirement: Invitación a recibir avisos de cargamento
El sistema SHALL permitir invitar por WhatsApp a los clientes activos sin respuesta, con la misma vista previa, los mismos filtros y la misma confirmación del aviso de cargamento. La invitación SHALL incluir un botón para aceptar los avisos. Cada cliente MUST recibirla una sola vez, y MUST NOT enviarse a quien ya acepta o se dio de baja.

#### Scenario: Cliente que no responde
- **WHEN** un cliente recibe la invitación y no toca el botón
- **THEN** sigue sin respuesta, no recibe avisos de cargamento y no vuelve a ser invitado

#### Scenario: Cliente nuevo después de la primera invitación
- **WHEN** el administrador abre la invitación después de registrar un cliente nuevo
- **THEN** los destinatarios incluyen al cliente nuevo y no a los que ya fueron invitados

#### Scenario: Cliente dado de baja
- **WHEN** el administrador prepara la invitación y un cliente se había dado de baja
- **THEN** ese cliente no aparece entre los destinatarios

### Requirement: Suscripción y baja desde WhatsApp
La invitación SHALL permitir suscribirse y cada aviso de cargamento SHALL permitir darse de baja tocando un botón del mensaje. El sistema SHALL aplicar el cambio al cliente que tiene ese celular, guardar WhatsApp como medio y responder con una confirmación. Un toque repetido o anterior al último cambio MUST NOT modificar el dato ni generar otra confirmación.

#### Scenario: Aceptar la invitación
- **WHEN** un cliente toca el botón de la invitación
- **THEN** queda suscrito y recibe una confirmación que explica cómo darse de baja

#### Scenario: Darse de baja
- **WHEN** un cliente suscrito toca el botón de baja de un aviso de cargamento
- **THEN** deja de aceptar los avisos de cargamento y recibe una confirmación que aclara que seguirá recibiendo los de sus pedidos

#### Scenario: Toque repetido
- **WHEN** un cliente dado de baja vuelve a tocar el botón de baja
- **THEN** sigue dado de baja y no recibe otra confirmación

#### Scenario: Evento atrasado
- **WHEN** Meta entrega el toque del botón de la invitación después de una baja más reciente del mismo cliente
- **THEN** el cliente sigue dado de baja

#### Scenario: Celular sin cliente
- **WHEN** llega el toque de un botón desde un celular que ya no pertenece a ningún cliente
- **THEN** el mensaje queda guardado y no cambia ningún consentimiento

### Requirement: Baja desde los ajustes de WhatsApp
Cuando Meta informa que un mensaje no se entregó porque la persona dejó de aceptar mensajes de marketing del negocio, el sistema SHALL registrar la baja del cliente con ese medio y MUST NOT reintentar el mensaje.

#### Scenario: Cliente que bloqueó las ofertas
- **WHEN** Meta rechaza un aviso de cargamento porque el cliente detuvo los mensajes de marketing del negocio
- **THEN** el aviso queda fallido con ese motivo y el cliente deja de aceptar avisos de cargamento

### Requirement: Resultado de un envío masivo
El sistema SHALL mostrar, para cada envío de un aviso de cargamento o de la invitación, su fecha y a cuántos clientes llegó, cuántos siguen en camino y a cuántos no llegó, con el nombre del cliente y un motivo legible en cada fallo. Solo el administrador autenticado MUST poder preparar, enviar y consultar envíos masivos.

#### Scenario: Envío con fallos
- **WHEN** de 12 avisos, 9 fueron entregados o leídos, 1 está enviado sin confirmación y Meta limitó 2
- **THEN** el resultado muestra que llegó a 9, que 1 sigue en camino y que no llegó a 2, con los nombres y el motivo de esos 2

#### Scenario: Acceso sin sesión
- **WHEN** alguien sin sesión pide la vista previa, el envío o el resultado
- **THEN** el sistema rechaza la solicitud
