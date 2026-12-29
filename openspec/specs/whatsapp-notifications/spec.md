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
Cada aviso SHALL enviarse con una plantilla de categoría utilidad aprobada por Meta para su estado, en español, e incluir el nombre del cliente. El aviso de confirmación MUST incluir la fecha y la franja de entrega. Los avisos MUST NOT incluir montos ni el estado de pago.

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
Cuando llega un mensaje entrante, el sistema SHALL responder con un texto que invita a escribir al administrador e incluye su contacto, como máximo una vez cada 24 horas por número. Una reacción con emoji a un mensaje MUST NOT recibir respuesta. El administrador MUST NOT recibir un aviso por los mensajes entrantes.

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

### Requirement: Contacto del administrador
El sistema SHALL permitir al administrador configurar el celular que la respuesta automática entrega como contacto, con las mismas reglas de normalización y validación del celular de los clientes. La respuesta automática MUST incluir un enlace que abra un chat de WhatsApp con ese celular.

#### Scenario: Configurar el contacto
- **WHEN** el administrador guarda su celular escrito como `9 1234 5678`
- **THEN** el sistema lo guarda como `+56912345678` y las respuestas siguientes incluyen un enlace a ese número

#### Scenario: Celular inválido
- **WHEN** el administrador intenta guardar un teléfono fijo como contacto
- **THEN** el sistema no lo guarda e informa que el celular no es válido

### Requirement: Avisos en el detalle del pedido
El detalle del pedido SHALL mostrar sus avisos de WhatsApp, del más reciente al más antiguo, con el estado que los originó, la fecha y hora de creación, el estado de entrega y, si fallaron, un motivo legible. Solo el administrador autenticado MUST poder consultarlos.

#### Scenario: Revisar si el cliente recibió el aviso
- **WHEN** el administrador abre el detalle de un pedido cuyo aviso de reparto fue entregado
- **THEN** ve el aviso de reparto con su fecha y hora y el estado entregado

#### Scenario: Aviso fallido
- **WHEN** el administrador abre el detalle de un pedido cuyo aviso falló
- **THEN** ve el aviso como fallido junto con el motivo

#### Scenario: Acceso sin sesión
- **WHEN** alguien sin sesión consulta los avisos de un pedido
- **THEN** el sistema rechaza la solicitud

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
