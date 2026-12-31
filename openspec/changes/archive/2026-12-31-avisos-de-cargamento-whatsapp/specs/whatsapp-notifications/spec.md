# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Contenido de los avisos
Cada aviso de un pedido SHALL enviarse con una plantilla de categoría utilidad aprobada por Meta para su estado, y los avisos de cargamento y la invitación, con plantillas de categoría marketing. Todos SHALL estar en español e incluir el nombre del cliente. El aviso de confirmación MUST incluir la fecha y la franja de entrega. Los avisos MUST NOT incluir montos ni el estado de pago.

#### Scenario: Aviso de confirmación con fecha y franja
- **WHEN** se envía el aviso de un pedido confirmado para el 23 de diciembre entre las 10:00 y las 13:00
- **THEN** el mensaje que recibe el cliente indica esa fecha y esa franja

#### Scenario: Plantilla no aprobada
- **WHEN** Meta rechaza el envío porque la plantilla del estado no existe o no está aprobada
- **THEN** el aviso queda fallido con un motivo que indica el problema de la plantilla

### Requirement: Respuesta automática con el contacto del administrador
Cuando llega un mensaje entrante, el sistema SHALL responder con un texto que invita a escribir al administrador e incluye su contacto, como máximo una vez cada 24 horas por número. Una reacción con emoji y el toque de un botón de suscripción o de baja MUST NOT recibir esta respuesta ni contar para ese límite. El administrador MUST NOT recibir un aviso por los mensajes entrantes.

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
