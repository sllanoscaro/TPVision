# Design

## Context

La app `whatsapp` ya tiene una cola de salida (`OutgoingMessage`, que consume `whatsapp_worker`), un webhook firmado, una respuesta automática limitada a una cada 24 horas y el manejo de botones de plantilla. `orders.services` crea y edita pedidos con sus validaciones, y `customers` normaliza el celular y lo mantiene único. Este change los conecta con un formulario de WhatsApp Flows.

La motivación está en `proposal.md`. Lo que condiciona el diseño, según la documentación de Meta consultada el 29 de diciembre de 2026:

- **Datos iniciales.** Un mensaje interactivo de tipo `flow` con `flow_action: navigate` acepta `flow_action_payload.data`, con los datos de la primera pantalla ([envío](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/sendingaflow)). El `Form` acepta `init-values` dinámicos, y las listas de opciones, un `data-source` dinámico ([Flow JSON](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/reference/flowjson), [componentes](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/reference/components)).
- **Verificación del negocio.** Meta la exige para publicar un formulario y enviarlo a clientes ([cambios, noviembre de 2024](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/changelogs)). Un borrador solo se puede enviar para pruebas. No se encontró si una cuenta sin verificar puede enviar un borrador a su propio celular.
- **Respuesta.** Llega al webhook como `interactive` de tipo `nfm_reply`, con los datos en `response_json` y sin el identificador del formulario ([respuesta](https://developers.facebook.com/docs/whatsapp/flows/guides/receiveflowresponse)).
- **Botones de respuesta.** Hasta 3, con título de 20 caracteres e identificador propio de 256. El texto admite 1.024 ([botones](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/interactive-reply-buttons-messages)).
- **Nombres de usuario.** Si una persona activó un nombre de usuario, Meta puede omitir su número en el webhook, salvo que haya habido contacto reciente con él o esté en la libreta de contactos de Meta ([BSUID](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids)).

## Goals / Non-Goals

**Goals:**

- Que el pedido registrado sea exactamente el que el cliente vio y aceptó.
- Que un toque repetido, un evento duplicado o un formulario viejo no creen ni cambien pedidos por error.
- Que el formulario se pueda desplegar apagado, y encenderlo cuando Meta lo habilite.
- Reutilizar las reglas de `orders.services` y `customers`, sin duplicarlas.

**Non-Goals:**

- Interpretar texto libre.
- Mostrar stock en el formulario. La verificación sigue siendo al confirmar.
- Atender a quien escribe sin que Meta informe su número. El webhook ya descarta hoy esos mensajes.
- Reenviar el resumen por iniciativa del administrador.

## Decisions

### 1. Formulario sin endpoint de datos

Los productos, los precios, las fechas y los valores iniciales viajan en el mensaje que abre el formulario. Así se resuelven las dos dudas de la propuesta: [Corregir] abre el formulario con los datos del pedido, y la lista de productos sale de TPVision al crear el mensaje.

Los datos quedan fijos desde ese momento. Por eso el servidor valida todo de nuevo al recibir la respuesta (decisión 5), y el formulario vence a los 3 días, dentro del rango de 2 a 3 que [recomienda Meta](https://developers.facebook.com/docs/whatsapp/flows/guides/bestpractices).

*Alternativa descartada:* un endpoint que entregue los datos al abrir. Exige cifrado, claves y responder en menos de 10 segundos, y suma un punto de falla. Los precios cambian poco, y el resumen siempre muestra los vigentes.

### 2. Dos formularios generados desde el mismo código

| Formulario | Pantallas | Se usa para |
|---|---|---|
| `pedido` | Productos, Entrega | Clientes registrados y correcciones |
| `pedido_cliente_nuevo` | Productos, Entrega, Tus datos | Números sin cliente |

`whatsapp/order_flows.py` construye ambos Flow JSON (versión 7.3), y `manage.py whatsapp_flows` los escribe en `backend/whatsapp/flows/`. Una prueba comprueba que los archivos coincidan con el código. El usuario los pega en el Builder de Meta y publica.

*Alternativa descartada:* un solo formulario con campos condicionales. Meta no documenta si un campo obligatorio oculto bloquea el envío.

### 3. Pantallas

Consultado con `ui-ux-pro-max` (etiquetas visibles, teclado según el dato, ayuda junto al campo, paso actual a la vista).

1. **"Tu pedido (1 de 2)".** Hasta 10 productos. Cada uno muestra su nombre completo y un campo numérico "Bolsas" con la ayuda "$4.500 por bolsa". Un campo vacío o en cero significa que no lo quiere. Al pie: "Despacho: $2.000".
2. **"Entrega (2 de 2)".** Fecha, desde mañana hasta 30 días después, y franja: 09:00 a 12:00, 12:00 a 15:00, 15:00 a 18:00 o 18:00 a 21:00, todos los días. El usuario aprobó las franjas y el rango el 29 de diciembre de 2026.
3. **"Tus datos (3 de 3)"**, solo para clientes nuevos, con los títulos anteriores en "de 3". Nombre, dirección con número, comuna y la casilla opcional "Quiero recibir avisos cuando llegue un cargamento", sin marcar.

El formulario tiene 10 espacios fijos de producto, y los que sobran se ocultan con `visible`. Se llenan primero con los productos del pedido, si es una corrección, y luego con los activos en el orden del catálogo. Si hay más de 10 activos, un texto indica escribir al administrador por los demás. Un pedido con más de 10 productos no se corrige por WhatsApp: se responde con el contacto.

En una corrección, si la franja actual no es una de las cuatro, se agrega como opción. Si la fecha ya no es elegible, el campo queda vacío.

### 4. `OrderForm`: un registro por cada formulario enviado

`OrderForm` guarda `token` (UUID), `phone`, `order` y `order_version` (solo en una corrección), `products` (los ids por posición), `created_at`, `used_at` y `inbound` (la respuesta que lo usó). El token viaja en `flow_token` y también como dato del formulario, para que vuelva siempre en la respuesta.

- **Posiciones y no ids en la respuesta:** el formulario es estático, y el servidor traduce la posición 3 al producto que mostró ahí.
- **Un uso por formulario:** se bloquea la fila y se exige `used_at` vacío. Una segunda respuesta no crea otro pedido.
- **El número manda:** la respuesta solo vale si viene del celular al que se envió.

`InboundMessage` suma `data` (JSON) con el contenido de `response_json`: es el mensaje original del cliente.

### 5. Qué pasa al recibir una respuesta

`whatsapp/ordering.py` procesa la respuesta en la transacción que guarda el mensaje entrante:

1. **Token desconocido o de otro número:** se registra y se responde con el contacto.
2. **Formulario usado o vencido:** no cambia nada. Se explica y se envía uno nuevo. Si era una corrección, se reenvía el resumen vigente.
3. **Datos que ya no valen** (sin bolsas, fecha pasada o fuera de rango, producto desactivado): no se crea nada. Se explica el motivo y se envía otro formulario con lo que sí vale.
4. **Cliente nuevo:** se registra con `CustomerSerializer`, ubicación pendiente y `needs_review`. Si entretanto alguien registró ese celular, se usa ese cliente y su dirección.
5. **Pedido nuevo:** `create_order` con `source=WHATSAPP`, y se encola el resumen.
6. **Corrección:** `update_order` solo con líneas, fecha y franja, si el pedido sigue Pendiente y en la versión con que se abrió el formulario. Si cambió, se reenvía el resumen vigente. Los productos que ya estaban conservan su precio.

Los límites son 999 bolsas por producto y 3 pedidos Pendientes hechos por WhatsApp por cliente. Sobre eso se responde con el contacto.

### 6. Versión y aceptación en el pedido

`Order` suma `source` (`ADMIN` o `WHATSAPP`), `version` (desde 1), `accepted_version` y `accepted_at`. `update_order` sube `version` cuando cambia algo que el resumen muestra: líneas, dirección, comuna, fecha, franja, cargo o ajuste. Corregir solo la ubicación en el mapa no la sube.

La aceptación se deriva: **aceptado** si `accepted_version == version`, **aceptó una versión anterior** si es menor, **sin aceptar** si está vacía.

`OrderEventKind` suma `CUSTOMER_ACCEPTED` y `CUSTOMER_CORRECTED`. El primero guarda la versión; el segundo, además, las líneas, la fecha y la franja de antes y después.

*Alternativa descartada:* una huella del contenido en vez de un número. Si el administrador cambia algo y lo revierte, un resumen viejo volvería a valer, y el número se explica mejor en el historial.

### 7. Botones del resumen

Los identificadores son `order:<id>:accept:<version>` y `order:<id>:correct:<version>`. El pedido debe ser del cliente que tiene hoy el celular del remitente.

| Situación | [Es correcto] | [Corregir] |
|---|---|---|
| Pendiente, versión vigente | Registra la aceptación y agradece | Envía el formulario con los datos |
| Pendiente, versión anterior | Avisa y reenvía el resumen vigente | Avisa y reenvía el resumen vigente |
| Confirmado, versión vigente | Registra la aceptación y agradece | Contacto del administrador |
| Otro caso | Contacto del administrador | Contacto del administrador |

Repetir [Es correcto] en una versión ya aceptada no hace nada. Ninguno de estos toques gasta el límite de la respuesta automática.

Un botón no puede abrir el formulario directamente, así que [Corregir] envía un mensaje con el botón "Abrir formulario".

### 8. Mensajes salientes

`OutgoingMessage` suma los tipos `ORDER_FORM`, `ORDER_SUMMARY` y `ORDER_REPLY`, y un campo `interactive` (JSON) con los botones o el formulario. `text` sigue siendo el cuerpo. `ORDER_SUMMARY` exige `order`, y así se envía en orden con los demás avisos de ese pedido. Los emisores suman `send_interactive`.

Textos:

- **Respuesta automática con formulario:** "Hola, este número solo envía avisos automáticos. Para hacer un pedido, toca el botón. Para cualquier otra consulta, escríbenos aquí: https://wa.me/…". Botón: "Hacer un pedido".
- **Resumen:** "Este es tu pedido #12:" seguido de las líneas con su monto, despacho, ajuste si lo hay, total, dirección, fecha y franja. Termina con "La entrega queda acordada cuando te confirmemos el pedido. Si la dirección no es correcta, escríbenos aquí: …". Si supera 1.024 caracteres, las líneas se muestran sin montos parciales.
- **Aceptación:** "Gracias, recibimos tu pedido #12. Te avisaremos por aquí cuando esté confirmado."

Si Meta rechaza de forma permanente un mensaje con formulario por un problema del formulario, se encola una vez la respuesta de solo texto, para que el cliente no quede sin respuesta.

### 9. Respuesta automática

Lleva el formulario si se cumple todo esto: los formularios están configurados, hay productos activos, el número es un celular chileno y no pertenece a un cliente desactivado. Si no, sale el texto actual. Sin un contacto configurado no se responde, como hoy, y por lo tanto no se ofrece el formulario. Si el contacto se borra después, los demás mensajes salen sin el enlace.

El límite de 24 horas se ignora si ese número recibió un aviso de cargamento después de la última respuesta. Así, quien contesta al aviso siempre puede pedir, sin cambiar la plantilla que Meta está revisando.

### 10. Encendido por configuración

`WHATSAPP_ORDER_FLOW_ID` y `WHATSAPP_NEW_CUSTOMER_FLOW_ID` activan los formularios. Con `WHATSAPP_SENDER=cloud` y alguna vacía, todo funciona como hoy. Con `fake` están siempre activos. `WHATSAPP_FLOW_MODE` admite `draft` para probar un borrador, y por defecto es `published`.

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

- `form <celular>`: responde el último formulario enviado a ese número, con opciones para bolsas, fecha, franja y datos del cliente nuevo;
- `tap <celular> accept|correct`: toca un botón del último resumen.

El aspecto se revisa con la vista previa del Builder. El envío de un borrador con el número de prueba depende de lo que Meta permita a la cuenta.

Para la prueba de humo en producción quedan: abrir cada formulario en Android y iPhone, que los valores iniciales aparezcan en una corrección, que la respuesta traiga el token, y los dos botones del resumen. Se hace con el celular del usuario.

## Risks / Trade-offs

- **[El negocio no estaba verificado en Meta al 28 de diciembre de 2026]** → El usuario puede hacer la verificación y decidió dejarla para después. Sin eso no se pueden publicar los formularios. El código se publica apagado (decisión 10) y nada cambia para los clientes. Si la verificación no fuera posible, la alternativa es un pedido guiado con listas y botones en el chat, que cambiaría las decisiones 1 a 4.
- **[Meta podría pedir una clave pública aunque no haya endpoint]** → Su lista de chequeos no aclara la excepción. Se comprueba al crear el primer borrador. Si la pide, se sube una clave, sin cambios en el código.
- **[El Builder puede rechazar un detalle del Flow JSON]**, como el tipo de los valores iniciales numéricos, que la documentación describe de dos formas. → Los borradores se validan en el Builder antes de encender los formularios. Si algo cambia, se corrige en `whatsapp/order_flows.py`.
- **[El administrador no se entera de un pedido nuevo si no abre TPVision]** → El menú muestra el contador mientras TPVision está abierto. Un aviso fuera de TPVision queda fuera del change.
- **[Una dirección mal escrita por un cliente nuevo]** → Queda con ubicación pendiente y por revisar, y no entra en una ruta hasta corregirla.
- **[Pedidos falsos]** → Hay un límite de 3 pendientes por cliente. Ninguno reserva stock hasta que el administrador confirma.
- **[Alguien con nombre de usuario de WhatsApp y sin número visible no recibe respuesta]** → Ya ocurre hoy. Se resolvería en otro change.
- **[`avisos-de-cargamento-whatsapp` sigue abierto y modifica el mismo requisito de la respuesta automática]** → La especificación de este change parte de esa versión. Ese change se archiva primero.

## Migration Plan

1. Las migraciones solo agregan columnas y tablas y amplían restricciones, con `db_default` en las columnas obligatorias. Los pedidos existentes quedan con origen `ADMIN` y versión 1.
2. Release y `deploy/publish.sh`, cuando el usuario lo pida, con los formularios apagados.
3. Con el negocio verificado, el usuario publica los formularios. Se cargan sus dos identificadores en el `.env` del servidor y se hace la prueba de humo.
4. Para apagar, se vacían los identificadores. Para volver atrás, se publica el commit anterior, sin revertir migraciones: el worker anterior enviaría los mensajes en cola como texto, sin botones.
