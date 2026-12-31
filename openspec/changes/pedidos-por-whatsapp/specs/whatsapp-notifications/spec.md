# Spec Delta

## MODIFIED Requirements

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
