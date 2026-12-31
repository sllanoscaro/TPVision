# Design

## Context

La app `whatsapp` ya tiene una cola de salida (`OutgoingMessage`, que consume `whatsapp_worker`), un webhook firmado, una respuesta automática limitada a una cada 24 horas y el manejo de botones de plantilla. `orders.services` crea y edita pedidos con sus validaciones, y `customers` normaliza el celular y lo mantiene único. Este change los conecta con un formulario web propio, que el cliente abre desde WhatsApp.

La primera versión usaba WhatsApp Flows. Quedó programada e integrada en `develop`, apagada, el 29 de diciembre de 2026. El usuario no pudo verificar el negocio, así que el 30 de diciembre se cambió el formulario. Se conservan la aceptación, la corrección, las versiones, los clientes por revisar y las pantallas del administrador.

La motivación está en `proposal.md`. Lo que condiciona el diseño, según la documentación de Meta consultada el 29 de diciembre de 2026:

- **Verificación del negocio.** Meta la exige para enviar un formulario de Flows ([envío](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/sendingaflow)). Las páginas de los mensajes con [enlace](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/interactive-cta-url-messages), [listas](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/interactive-list-messages) y [botones](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/interactive-reply-buttons-messages) no la piden.
- **Botón con enlace (`cta_url`).** Un botón de hasta 20 caracteres que abre una URL en el navegador predeterminado. El texto admite 1.024. La página no documenta un evento cuando se toca.
- **Ventana de 24 horas.** Sin plantilla solo se puede escribir hasta 24 horas después del último mensaje del cliente ([precios](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing)). Completar una página web no la renueva, a diferencia de responder un formulario de Flows. Tocar un botón del resumen sí, porque llega como mensaje.
- **Costo.** Desde el 1 de octubre de 2026, los mensajes sin plantilla son gratis hasta 1.000 al mes por número. Sobre eso se cobran, o no se entregan si la cuenta no tiene medio de pago (misma página de precios).
- **Botones de respuesta.** Hasta 3, con título de 20 caracteres e identificador propio de 256. El texto admite 1.024.
- **Nombres de usuario.** Si una persona activó un nombre de usuario, Meta puede omitir su número en el webhook, salvo que haya habido contacto reciente con él o esté en la libreta de contactos de Meta ([BSUID](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids)).

## Goals / Non-Goals

**Goals:**

- Que el pedido registrado sea exactamente el que el cliente vio y aceptó.
- Que un toque repetido, un evento duplicado o un formulario viejo no creen ni cambien pedidos por error.
- Que los pedidos funcionen sin verificar el negocio en Meta.
- Que un enlace reenviado no muestre datos personales ni permita aceptar un pedido ajeno.
- Que el formulario se pueda desplegar apagado y encender por configuración.
- Reutilizar las reglas de `orders.services` y `customers`, sin duplicarlas.

**Non-Goals:**

- Interpretar texto libre.
- Mostrar stock en el formulario. La verificación sigue siendo al confirmar.
- Atender a quien escribe sin que Meta informe su número. El webhook ya descarta hoy esos mensajes.
- Reenviar el resumen por iniciativa del administrador.

## Decisions

### 1. Página web propia, abierta desde WhatsApp

| Opción | A favor | En contra |
|---|---|---|
| **Página web de TPVision** | El pedido completo en una pantalla, con errores junto al campo y total a la vista. Unos 3 mensajes por pedido. Reutiliza las validaciones y los componentes actuales | Sale de WhatsApp al navegador. Agrega una página pública |
| Pedido guiado con listas y botones en el chat | No sale de WhatsApp | Una pregunta por mensaje: 8 o más por pedido, y más con varios productos. Bolsas, nombre y dirección se escriben como texto libre. Hay que guardar en qué paso va cada conversación y resolver respuestas fuera de orden. Corregir un dato obliga a repetir pasos |
| WhatsApp Flows | Ya programado | Exige el negocio verificado |
| Seguir pidiendo al WhatsApp del administrador | Sin desarrollo | No resuelve la motivación del change |

El pedido guiado también llenaría más rápido los 1.000 mensajes gratis del mes, que comparten todas las respuestas del número.

### 2. Enlace personal

El mensaje lleva un botón `cta_url` con `https://<PUBLIC_HOST>/pedir#<token>`. El token es el UUID aleatorio de `OrderForm`, asociado al celular al que se envió.

- **Va después de `#`**, así no llega a los registros del servidor ni a otros sitios. La página lo envía a la API en el encabezado `X-Order-Token`.
- **Reemplaza al inicio de sesión solo para ese formulario.** Quien tenga el enlace puede enviar un pedido a nombre de ese número. Por eso la página nunca muestra el nombre, el celular ni la dirección registrados, y la aceptación sigue ocurriendo en WhatsApp, con el resumen que recibe el dueño del número.
- **Vence a las 23 horas**, para que el resumen salga dentro de la ventana de 24 horas. `expires_at` se fija al crear el enlace.

*Alternativa descartada:* pedir el celular en la página y validar con un código. Agrega un paso y un mensaje, y el enlace ya llegó a ese celular.

### 3. La página

Ruta pública `/pedir`, fuera de `RequireAuth` y del menú. Está pensada primero para celular y usa los componentes de formulario actuales. El usuario aprobó usar una página web en vez del formulario de Flows el 31 de diciembre de 2026. Una sola pantalla, con tres secciones (consultado con `ui-ux-pro-max`: etiquetas visibles, teclado según el dato, error junto al campo y resumen de errores enfocable):

1. **"Tu pedido".** Todos los productos activos, con nombre, precio por bolsa y un campo numérico "Bolsas". Vacío o cero significa que no lo quiere.
2. **"Entrega".** Fecha, desde mañana hasta 30 días después, y franja: 09:00 a 12:00, 12:00 a 15:00, 15:00 a 18:00 o 18:00 a 21:00, todos los días. El usuario aprobó las franjas y el rango el 29 de diciembre de 2026.
3. **"Tus datos"**, solo para números sin cliente. Nombre, dirección con número, comuna y la casilla opcional "Quiero recibir avisos cuando llegue un cargamento", sin marcar.

Al pie, el despacho y el total, que se actualizan al cambiar las bolsas, y el botón "Enviar pedido". En una corrección el título es "Corrige tu pedido #12", los campos traen los datos del pedido y el botón dice "Guardar cambios". Si la franja actual no es una de las cuatro, se agrega como opción. Si la fecha ya no es elegible, queda vacía.

| Situación | Qué muestra |
|---|---|
| Enviado | "Recibimos tu pedido #12", el total, y que falta revisar el resumen que llegó por WhatsApp |
| Enlace ya usado | Lo mismo. Si era un pedido nuevo y el enlace no venció, el botón "Hacer otro pedido" |
| Enlace vencido | Que venció, y que escriba de nuevo por WhatsApp para recibir otro |
| Enlace desconocido, o pedidos apagados | Que el enlace no es válido |
| Pedido que cambió o ya no está Pendiente | Que ya no se puede corregir con ese enlace |
| Sin conexión | El error y "Reintentar", sin perder lo escrito |

Todas ofrecen el contacto del administrador, siempre en el mismo lugar.

### 4. `OrderForm`: un registro por cada enlace

`OrderForm` guarda `token`, `phone`, `order` y `order_version` (solo en una corrección), `created_at`, `expires_at`, `used_at`, `data` (lo que envió el cliente) y `result` (el pedido creado o corregido). Se quitan `products` e `inbound`, y también `InboundMessage.data`: la página envía los ids de los productos, y la respuesta ya no llega como mensaje.

- **Un uso por enlace:** se bloquea la fila y se exige `used_at` vacío. Un segundo envío devuelve el pedido ya hecho, sin crear otro. Un envío con errores no lo gasta.
- **"Hacer otro pedido"** crea otro `OrderForm` para el mismo número, con el mismo `expires_at`, sin enviar un mensaje.

### 5. API pública y validación

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/api/order-form/` | Estado del enlace y, si está vigente, productos, precios, despacho, fechas, franjas y valores iniciales |
| `POST` | `/api/order-form/` | Envía el pedido o la corrección |
| `POST` | `/api/order-form/another/` | Otro enlace, después de un pedido enviado |

No usan la sesión del administrador ni cookies, solo el token. Un token desconocido da 404. Las respuestas llevan `Cache-Control: no-store`.

`whatsapp/ordering.py` conserva las reglas ya programadas y cambia la forma de responder: los errores vuelven a la página, con el campo que corresponde, en vez de enviar otro formulario por WhatsApp.

1. **Datos no válidos** (sin bolsas, fecha fuera de rango, producto desactivado): 400 con un error por campo. No se crea nada.
2. **Cliente nuevo:** se registra con `CustomerSerializer`, ubicación pendiente y `needs_review`. Si entretanto alguien registró ese celular, se usa ese cliente y su dirección.
3. **Pedido nuevo:** `create_order` con `source=WHATSAPP`, y se encola el resumen en la misma transacción.
4. **Corrección:** `update_order` solo con líneas, fecha y franja, si el pedido sigue Pendiente y en la versión con que se abrió el enlace. Si cambió, 409 y se reenvía el resumen vigente. Los productos que ya estaban conservan su precio.

Los límites son 999 bolsas por producto y 3 pedidos Pendientes hechos por WhatsApp por cliente. Ambos se informan en la página.

### 6. Versión y aceptación en el pedido

`Order` suma `source` (`ADMIN` o `WHATSAPP`), `version` (desde 1), `accepted_version` y `accepted_at`. `update_order` sube `version` cuando cambia algo que el resumen muestra: líneas, dirección, comuna, fecha, franja, cargo o ajuste. Corregir solo la ubicación en el mapa no la sube.

La aceptación se deriva: **aceptado** si `accepted_version == version`, **aceptó una versión anterior** si es menor, **sin aceptar** si está vacía.

`OrderEventKind` suma `CUSTOMER_ACCEPTED` y `CUSTOMER_CORRECTED`. El primero guarda la versión; el segundo, además, las líneas, la fecha y la franja de antes y después.

*Alternativa descartada:* una huella del contenido en vez de un número. Si el administrador cambia algo y lo revierte, un resumen viejo volvería a valer, y el número se explica mejor en el historial.

### 7. Botones del resumen

Los identificadores son `order:<id>:accept:<version>` y `order:<id>:correct:<version>`. El pedido debe ser del cliente que tiene hoy el celular del remitente.

| Situación | [Es correcto] | [Corregir] |
|---|---|---|
| Pendiente, versión vigente | Registra la aceptación y agradece | Envía el enlace para corregir |
| Pendiente, versión anterior | Avisa y reenvía el resumen vigente | Avisa y reenvía el resumen vigente |
| Confirmado, versión vigente | Registra la aceptación y agradece | Contacto del administrador |
| Otro caso | Contacto del administrador | Contacto del administrador |

Repetir [Es correcto] en una versión ya aceptada no hace nada. Ninguno de estos toques gasta el límite de la respuesta automática.

Un botón de respuesta no puede abrir un enlace, así que [Corregir] envía un mensaje con el botón "Abrir formulario".

### 8. Mensajes salientes

`OutgoingMessage` suma los tipos `ORDER_FORM`, `ORDER_SUMMARY` y `ORDER_REPLY`, y un campo `interactive` (JSON) con los botones o el enlace. `text` sigue siendo el cuerpo. `ORDER_SUMMARY` exige `order`, y así se envía en orden con los demás avisos de ese pedido. Los emisores suman `send_interactive`.

Textos:

- **Respuesta automática con formulario:** "Hola, este número solo envía avisos automáticos. Para hacer un pedido, toca el botón. Para cualquier otra consulta, escríbenos aquí: https://wa.me/…". Botón: "Hacer un pedido".
- **Resumen:** "Este es tu pedido #12:" seguido de las líneas con su monto, despacho, ajuste si lo hay, total, dirección, fecha y franja. Termina con "La entrega queda acordada cuando te confirmemos el pedido. Si la dirección no es correcta, escríbenos aquí: …". Si supera 1.024 caracteres, las líneas se muestran sin montos parciales.
- **Aceptación:** "Gracias, recibimos tu pedido #12. Te avisaremos por aquí cuando esté confirmado."

Si Meta rechaza de forma permanente un mensaje con enlace por un problema del botón, se encola una vez el mismo texto con el enlace escrito.

### 9. Respuesta automática

Lleva el enlace si se cumple todo esto: los pedidos están encendidos, hay productos activos, el número es un celular chileno y no pertenece a un cliente desactivado. Si no, sale el texto actual. Sin un contacto configurado no se responde, como hoy, y por lo tanto no se ofrece el formulario. Si el contacto se borra después, los demás mensajes salen sin él.

El límite de 24 horas se ignora en dos casos: si el último enlace de ese número venció, o si recibió un aviso de cargamento después de la última respuesta. Así, quien contesta al aviso siempre puede pedir, sin cambiar la plantilla que Meta está revisando.

### 10. Encendido por configuración

`WHATSAPP_ORDERS_ENABLED=true` enciende los pedidos. Con `WHATSAPP_SENDER=cloud` y la variable vacía, la respuesta automática es la de hoy y la API pública responde 404. Con `fake` están siempre encendidos. La dirección del enlace sale de `PUBLIC_HOST`; en local, `http://localhost:5173`.

Se quitan `WHATSAPP_ORDER_FLOW_ID`, `WHATSAPP_NEW_CUSTOMER_FLOW_ID`, `WHATSAPP_FLOW_MODE`, `whatsapp/order_flows.py`, sus dos JSON y `manage.py whatsapp_flows`. Si algún día se verifica el negocio, siguen en el historial de git (`29ff928`).

### 11. Clientes por revisar

`Customer` suma `needs_review`, falso por defecto. Guardar la ficha no la quita: se quita con el botón "Marcar como revisado", que envía `needs_review: false`. La API no permite volver a ponerla. `ConsentSource` suma `WHATSAPP_FORM`. La casilla sin marcar deja al cliente sin respuesta, no como baja.

El pedido copia la ubicación pendiente. Al corregirla desde el pedido, la opción que ya existe actualiza también al cliente.

### 12. Interfaz

Usa los componentes actuales. Cada marca lleva icono y texto, nunca solo color, y las etiquetas no se cortan en dos líneas.

- **Lista de pedidos.** Bajo "Pedido #12", la etiqueta "WhatsApp". En la columna Estado, solo para los de WhatsApp en Pendiente o Confirmado: "Cliente aceptó", "Sin aceptar" o "Aceptó otra versión". Un filtro "Solo hechos por WhatsApp" (`origen=whatsapp`).
- **Detalle.** Una línea bajo el estado: "Hecho por el cliente en WhatsApp. Aceptó el resumen el 3 de enero, 10:15". Si aceptó una versión anterior: "El pedido cambió después de que el cliente lo aceptó. Avísale del cambio antes de confirmar."
- **Confirmar.** El diálogo agrega ese aviso si falta la aceptación vigente. No impide confirmar.
- **Historial.** "El cliente aceptó el pedido" y "El cliente corrigió el pedido", con lo que cambió.
- **Avisos de WhatsApp.** Suma los resúmenes, con su versión y estado de entrega.
- **Clientes.** Etiqueta "Por revisar", filtro "Solo por revisar" (`revision=pendiente`) y, en la ficha, un aviso "Se registró por WhatsApp. Revisa sus datos." con el botón.
- **Contador del menú.** Junto a "Pedidos", en ambas barras, la cantidad de pedidos hechos por WhatsApp que siguen Pendientes. Baja al confirmarlos o cancelarlos, así que no hace falta guardar cuáles se vieron. Con cero no se muestra, y sobre 99 dice "99+". El enlace se anuncia completo: "Pedidos, 3 pedidos de WhatsApp pendientes".
  - Lo entrega `GET /api/orders/whatsapp-pending/`. Se pide al entrar, al cambiar de sección, después de cambiar el estado de un pedido, al volver a la pestaña y cada 60 segundos con la pestaña a la vista. Si falla, se conserva el último valor, sin mostrar un error.

### 13. Desarrollo y prueba sin Meta

Todo se desarrolla con `WHATSAPP_SENDER=fake`. `whatsapp_simulate` suma:

- `form <celular>`: muestra el último enlace enviado a ese número, para abrirlo en el navegador;
- `tap <celular> accept|correct`: toca un botón del último resumen.

La página se prueba completa en local, con Playwright. Para la prueba de humo en producción quedan el botón y el enlace en Android y iPhone, y los dos botones del resumen. Se hace con el celular del usuario.

## Risks / Trade-offs

- **[El negocio no está verificado en Meta]** → Ningún mensaje de este change lo exige, según las páginas consultadas. Meta no publica una lista completa de lo que restringe a un negocio sin verificar, así que la prueba de humo lo confirma antes de anunciarlo a los clientes.
- **[Un cliente desconfía de un enlace a `tpvision.duckdns.org`]** → El enlace llega como respuesta a su propio mensaje, desde el número del negocio. La página muestra el nombre del negocio y el contacto. Un dominio propio daría más confianza, y cambiarlo exige ajustar `PUBLIC_HOST`, el ingreso con Google y el webhook de Meta.
- **[Meta podría rechazar el dominio o quitar lo que va después de `#`]** → La documentación no lo menciona. Se comprueba en la prueba de humo. Si lo quita, el token pasa a la ruta.
- **[Alguien reenvía su enlace]** → No muestra datos personales. Un pedido enviado así llega como resumen al dueño del número y espera la confirmación del administrador.
- **[El resumen no sale antes de que cierre la ventana de 24 horas]** → El enlace vence una hora antes, y la página ya mostró el número y el total. El detalle del pedido muestra el envío fallido.
- **[Se superan los 1.000 mensajes gratis del mes]** → Hay unos 50 clientes y cada pedido usa unos 3 mensajes.
- **[El administrador no se entera de un pedido nuevo si no abre TPVision]** → El menú muestra el contador mientras TPVision está abierto. Un aviso fuera de TPVision queda fuera del change.
- **[Una dirección mal escrita por un cliente nuevo]** → Queda con ubicación pendiente y por revisar, y no entra en una ruta hasta corregirla.
- **[Pedidos falsos]** → Hay un límite de 3 pendientes por cliente. Ninguno reserva stock hasta que el administrador confirma.
- **[Alguien con nombre de usuario de WhatsApp y sin número visible no recibe respuesta]** → Ya ocurre hoy. Se resolvería en otro change.
- **[`avisos-de-cargamento-whatsapp` sigue abierto y modifica el mismo requisito de la respuesta automática]** → La especificación de este change parte de esa versión. Ese change se archiva primero.

## Migration Plan

1. Las migraciones solo agregan columnas y tablas y amplían restricciones, con `db_default` en las columnas obligatorias. Los pedidos existentes quedan con origen `ADMIN` y versión 1.
2. Otra migración agrega y quita los campos de la decisión 4. Ninguna de las dos está en producción, así que no hay datos que convertir. En desarrollo, los formularios de prueba se eliminan.
3. Release y `deploy/publish.sh`, cuando el usuario lo pida, con los pedidos apagados.
4. Se pone `WHATSAPP_ORDERS_ENABLED=true` en el `.env` del servidor, se recrean `backend` y `worker`, y se hace la prueba de humo.
5. Para apagar, se vacía la variable. Para volver atrás, se publica el commit anterior, sin revertir migraciones: el worker anterior enviaría los mensajes en cola como texto, sin botones.
