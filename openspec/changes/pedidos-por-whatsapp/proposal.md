# Proposal

## Why

Hoy los clientes piden por el WhatsApp personal del administrador, que luego registra cada pedido a mano en TPVision. Con el número del negocio conectado, los clientes pueden hacer el pedido ellos mismos.

Para que el pedido registrado corresponda exactamente a lo que el cliente pidió, la información debe llegar estructurada y ser confirmada por ambas partes: el cliente acepta un resumen y el administrador confirma el pedido, como ya exige el flujo actual. Este change depende de `avisos-de-pedidos-whatsapp`.

## What Changes

- **Formulario de pedido en una página web de TPVision.** El cliente la abre con un botón que recibe por WhatsApp, sin iniciar sesión. Elige productos activos y cantidades, y una fecha y franja de entrega preferidas.
  - Reemplaza al formulario de WhatsApp Flows, ya programado y nunca encendido: Meta exige un negocio verificado para enviarlo, y el usuario no pudo verificarlo (30 de diciembre de 2026).
  - Se descartan el texto libre y su interpretación con IA, por su ambigüedad.
- **Acceso al formulario.**
  - Con un botón [Hacer un pedido], que se agrega a la respuesta automática de `avisos-de-pedidos-whatsapp`. El enlace es personal, no exige contraseña y vence a las 23 horas.
  - Quien responde a un aviso de cargamento recibe esa misma respuesta, aunque ya la haya recibido ese día. Así no hay que cambiar la plantilla del aviso ni volver a aprobarla.
- **Identificación del cliente por su número de WhatsApp.** Se compara con el celular normalizado y único de `customers`.
  - **Cliente nuevo:** el formulario pide además nombre, dirección y comuna, solo Temuco o Padre Las Casas, y si acepta avisos de cargamento.
    - Se registra con ubicación pendiente. El administrador la confirma en TPVision con el flujo que ya existe.
    - Queda marcado "registrado por WhatsApp, por revisar".
  - **Número que no es un celular chileno, o cliente desactivado:** recibe el contacto del administrador.
- **Pedido Pendiente y resumen para el cliente.** El sistema crea el pedido en Pendiente con los precios vigentes y el cargo por despacho configurado, y guarda los datos que envió el cliente.
  - Le envía al cliente un resumen con productos, bolsas, dirección, fecha, franja y monto total, con los botones [Es correcto] y [Corregir].
- **Aceptación del cliente.**
  - [Es correcto] queda registrado en el historial del pedido como aceptación del cliente.
  - Cada resumen lleva una versión. Un botón de un resumen anterior no acepta la versión vigente: el sistema avisa que ya no vale y reenvía el actual.
  - Si el administrador edita el pedido después de la aceptación, el sistema indica que el cliente aceptó una versión anterior.
- **Corrección por el cliente.** [Corregir] reabre el formulario con los datos del pedido. El pedido sigue Pendiente, la corrección queda en el historial y se envía un resumen nuevo.
  - Solo es posible mientras el pedido está Pendiente. Después, el bot responde con el contacto del administrador.
- **Confirmación por el administrador sin cambios.** El paso a Confirmado sigue siendo manual, con la verificación de stock que ya existe. Luego el cliente recibe el aviso de Confirmado de `avisos-de-pedidos-whatsapp`.
- **Pedidos por WhatsApp a la vista.** La lista de pedidos identifica los pedidos hechos por WhatsApp y si el cliente aceptó el resumen. La lista de clientes permite ver los registrados por WhatsApp pendientes de revisión.
- **Contador en el menú.** La sección Pedidos del menú muestra cuántos pedidos hechos por WhatsApp siguen Pendientes, para que el administrador se entere sin abrir la lista.

Fuera de alcance:

- Pago dentro de WhatsApp.
- Catálogo o carrito de WhatsApp.
- Pedir la ubicación por WhatsApp o confirmarla en el chat.
- Cambiar la dirección de entrega desde el formulario. El resumen la muestra e indica escribir al administrador si no es correcta.
- Que el cliente cancele un pedido por WhatsApp; lo hace a través del administrador.

## Capabilities

### New Capabilities
- `whatsapp-orders`: pedidos hechos por el cliente desde WhatsApp: formulario, identificación por número, registro de clientes nuevos, resumen con versión, aceptación y corrección por el cliente, y casos que se derivan al administrador.

### Modified Capabilities
- `orders`: un pedido puede crearlo el cliente desde WhatsApp, además del administrador. El pedido guarda su origen. El historial registra la aceptación y las correcciones del cliente. La lista muestra el origen y si el cliente aceptó, y el menú, cuántos pedidos hechos por WhatsApp siguen Pendientes.
- `customers`: un cliente puede registrarse desde WhatsApp con ubicación pendiente y marca de revisión. La lista permite filtrar por esa marca.
- `whatsapp-notifications`: la respuesta automática incluye el botón para pedir, y el detalle del pedido muestra también los resúmenes enviados al cliente.

## Impact

- **Backend:**
  - una API pública, protegida por el enlace personal, que entrega los datos del formulario y recibe el pedido;
  - el manejo de los botones del resumen en el webhook;
  - la creación y la corrección de pedidos y clientes reutilizan `orders.services` y las validaciones de `customers`;
  - campos de origen, aceptación y revisión con sus migraciones;
  - se quita el código propio de WhatsApp Flows.
- **Frontend:** la página pública del formulario, sin el menú ni el inicio de sesión; el origen y la aceptación en la lista y el detalle de pedidos, la marca de revisión en clientes y el contador del menú.
- **Configuración externa:** ninguna en Meta. Se enciende con una variable en el servidor.
- **Dependencias:** ninguna librería nueva.
