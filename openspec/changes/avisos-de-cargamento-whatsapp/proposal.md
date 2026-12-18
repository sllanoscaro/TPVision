# Proposal

## Why

Cuando llega un cargamento, el administrador quiere avisar a sus clientes que hay pellet disponible. Hoy tendría que escribirles uno por uno. Con el número del negocio ya conectado por `avisos-de-pedidos-whatsapp`, el sistema puede enviar ese aviso en lote.

Las políticas de Meta tratan estos mensajes como marketing: exigen que el cliente los haya aceptado y que pueda darse de baja. Este change depende de `avisos-de-pedidos-whatsapp`.

## What Changes

- **Consentimiento para avisos de cargamento.** Cada cliente tiene un dato que indica si acepta recibir avisos de cargamento. Por defecto no los acepta. Los avisos de pedidos no dependen de este dato.
  - El administrador puede verlo y cambiarlo en la ficha del cliente.
  - El dato guarda cuándo y por qué medio se dio o retiró el consentimiento.
- **Invitación a los clientes actuales.** El administrador puede enviar una sola vez a los clientes actuales un mensaje con el botón [Quiero recibir avisos de cargamento]. Quien lo toca queda suscrito; quien no responde, no recibe avisos.
- **Aviso al registrar un cargamento.** Al registrar un cargamento en Inventario, el sistema ofrece avisar a los clientes:
  - muestra una vista previa con el texto y los destinatarios;
  - por defecto, los destinatarios son los clientes activos suscritos, con filtros posibles por comuna, por producto comprado o por fecha del último pedido;
  - el administrador confirma antes de enviar;
  - el envío usa una plantilla de marketing aprobada por Meta y queda en el registro de notificaciones.
- **Baja.** Cada aviso de cargamento incluye un botón para dejar de recibirlos. Al tocarlo, el cliente queda desuscrito y recibe una confirmación.
- **Resultado del envío.** El administrador ve, por cada aviso masivo, a cuántos clientes llegó y a cuántos no. Meta limita cuántos mensajes de marketing recibe cada persona, así que algunos pueden no entregarse.

Fuera de alcance:

- Promociones que no estén ligadas a un cargamento, o programadas para otra fecha.
- Respuestas libres a un aviso masivo: reciben la respuesta automática con el contacto del administrador de `avisos-de-pedidos-whatsapp`. Si el cliente quiere pedir, el botón [Hacer un pedido] llega con `pedidos-por-whatsapp`.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities
- `customers`: el cliente guarda si acepta avisos de cargamento, con fecha y medio de origen. La ficha lo muestra y permite cambiarlo, y la lista permite filtrar por ese dato.
- `inventory`: al registrar un cargamento, la sección Inventario ofrece avisar a los clientes, con vista previa y confirmación.
- `whatsapp-notifications`: avisos masivos con plantilla de marketing, invitación a suscribirse, baja desde el propio mensaje, y resultado de cada envío masivo.

## Impact

- **Backend:**
  - un campo de consentimiento en `customers` con su migración;
  - el envío masivo y el manejo de los botones de suscripción y baja en la app de WhatsApp;
  - un endpoint para la vista previa y el envío desde Inventario.
- **Frontend:**
  - el dato de consentimiento en la ficha y la lista de clientes;
  - la vista previa y la confirmación al registrar un cargamento;
  - el resultado del envío.
- **Configuración externa, a cargo del usuario:** aprobación en Meta de las plantillas de marketing y de invitación.
- **Costos:** las plantillas de marketing cuestan más por mensaje que las utility. Con unos 50 clientes el monto por envío es bajo, pero se paga en cada aviso masivo.
- **Dependencias:** ninguna nueva.
