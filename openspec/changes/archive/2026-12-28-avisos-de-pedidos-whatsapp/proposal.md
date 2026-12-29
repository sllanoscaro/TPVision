# Proposal

## Why

REQ-04 pide que el sistema avise automáticamente por WhatsApp a los clientes cuando cambia el estado de su pedido. La historia de usuario 3 explica el propósito: informar a los clientes y reducir la carga del administrador. Hoy él avisa uno por uno desde su WhatsApp personal: cuándo se confirmó una entrega, cuándo va en camino y cuándo se reprograma.

Este change conecta TPVision con WhatsApp y entrega los avisos de estado. También deja la base que usarán `avisos-de-cargamento-whatsapp` y `pedidos-por-whatsapp`. Requiere que `despliegue-vps` esté terminado.

## What Changes

- **Número propio del negocio, solo para la API.** Se usa un número dedicado, de un chip prepago, conectado a la WhatsApp Cloud API de Meta como desarrollador directo, sin proveedor intermedio y sin coexistencia con la app de WhatsApp.
  - El número funciona como canal automático. Las conversaciones siguen en el WhatsApp personal del administrador.
  - Se descartó la coexistencia: exige ser Tech Provider o pagar un proveedor, y obligaría al administrador a atender una segunda app.
- **Avisos de cambio de estado.** Cuando un pedido cambia de estado, el sistema envía al cliente un mensaje con plantillas de categoría utility aprobadas por Meta.
  - Propuesta para confirmar en las specs: avisan Confirmado, En reparto, Entregado, Reprogramado y Cancelado; Pendiente no avisa.
  - Si Finalizado avisa y el texto de cada plantilla se definen con el administrador.
  - Los avisos de pedidos se envían a todo cliente, sin pedir consentimiento aparte.
- **Envío fuera de la transacción del pedido.** Cada aviso se guarda primero en un registro de notificaciones y se envía después.
  - Si WhatsApp falla, el cambio de estado no se ve afectado.
  - Cada aviso queda con su estado: pendiente, enviado, entregado, leído o fallido.
  - Hay reintentos sin duplicados.
- **Webhook de WhatsApp.**
  - Recibe los estados de entrega y los mensajes de los clientes, y verifica la firma de Meta.
  - Guarda todo mensaje recibido como registro.
- **Respuesta a mensajes fuera de alcance.** Si un cliente escribe al número, el bot le responde con el contacto del administrador, para que le escriba a su WhatsApp personal. El administrador no recibe un aviso.
  - La respuesta se envía como máximo una vez cada cierto tiempo por número, para no repetirla en cada mensaje.
- **Avisos visibles en el pedido.** El detalle del pedido muestra los avisos enviados y su estado, para que el administrador sepa si el cliente recibió el mensaje.
- **Desarrollo sin mensajes reales.**
  - Por defecto se usa un emisor falso que solo registra los mensajes.
  - Para probar contra Meta se usa su número de prueba, que solo escribe a números autorizados.

Fuera de alcance, en otros changes:

- Avisos masivos de cargamento y consentimiento de promociones: `avisos-de-cargamento-whatsapp`.
- Pedidos por WhatsApp, registro de clientes nuevos y el botón [Hacer un pedido] en la respuesta automática: `pedidos-por-whatsapp`.
- Una bandeja para leer y contestar mensajes dentro de TPVision.

## Capabilities

### New Capabilities
- `whatsapp-notifications`: mensajes salientes de WhatsApp del negocio: avisos de cambio de estado del pedido, registro de notificaciones con su estado de entrega y reintentos, webhook de Meta con verificación de firma, registro de mensajes entrantes y respuesta automática con el contacto del administrador.

### Modified Capabilities

Ninguna.

- `orders` no cambia: sus estados, transiciones e historial siguen iguales, y los avisos solo reaccionan a ellos.
- `customers` no cambia: el celular normalizado `+569XXXXXXXX` ya identifica al cliente.

## Impact

- **Backend:**
  - una app de Django nueva con el registro de notificaciones y de mensajes entrantes, el cliente de la Cloud API, el emisor falso, el webhook público y el proceso de envío y reintentos;
  - se engancha a los cambios de estado de `orders.services`, que ya pasan todos por un único punto, mediante una señal, como ya lo hace `dispatch`.
- **Frontend:** los avisos en el detalle del pedido y la configuración del contacto del administrador.
- **API:**
  - un endpoint público para el webhook, sin sesión pero con verificación de firma;
  - endpoints internos protegidos para leer los avisos.
- **Secretos:** solo en `.env`. Se referencian por nombre: token permanente de usuario del sistema, identificador del número, identificador de la cuenta de WhatsApp Business, secreto de la app y token de verificación del webhook.
- **Configuración externa, a cargo del usuario:**
  - portafolio de negocio en Meta y app de desarrollador con WhatsApp;
  - registro del chip, sin instalar WhatsApp en él y manteniéndolo con recargas;
  - nombre visible y medio de pago;
  - aprobación de las plantillas, que puede tardar y debe pedirse antes de programar.
- **Costos:** Meta cobra por mensaje de plantilla. Las tarifas para Chile se revisan en el panel de Meta.
- **Dependencias:** ninguna librería obligatoria. La Cloud API se llama por HTTPS; el diseño decide si se usa un cliente HTTP ya disponible.
