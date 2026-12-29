# Design

## Context

La app `whatsapp` ya tiene una cola de salida (`OutgoingMessage`, que consume `whatsapp_worker`), un webhook firmado que guarda los mensajes entrantes y actualiza los estados de entrega, y un emisor simulado para el entorno local. Este change agrega envíos a varios clientes a la vez y los primeros botones que un cliente puede tocar.

Lo que condiciona el diseño, según la documentación de Meta consultada el 28 de diciembre de 2026:

- **Consentimiento.** El negocio necesita la aceptación previa de la persona, que puede obtenerse fuera de WhatsApp (en persona, por teléfono o en papel) ([opt-in](https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in)).
- **Botones de plantilla.** El toque llega como un mensaje de tipo `button`, con el texto del botón y `context.id`, que es el `wamid` del mensaje tocado ([webhook](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/button/)). El texto del botón admite 40 caracteres.
- **Límite de marketing por persona.** Un mensaje limitado falla con el código `131049`. Meta pide esperar al menos 24 horas para reenviarlo ([límites](https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/marketing-templates/per-user-limits)).
- **Baja nativa.** Una persona puede detener el marketing de un negocio desde WhatsApp. El envío falla entonces con `131050` y no se debe reintentar.
- **Tope del número.** Un negocio sin verificar puede escribir a 250 personas distintas en 24 horas, fuera de conversaciones abiertas.
- **Costo.** Meta cobra cada plantilla de marketing entregada. Los textos libres son gratis hasta 1.000 al mes por número ([precios](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/)).

Sobre la ley chilena, la entrada en vigencia de la Ley 21.719 de datos personales se postergó al 15 de octubre de 2027, según [Cuatrecasas](https://www.cuatrecasas.com/es/latam/propiedad-intelectual/art/ley-posterga-proteccion-datos-personales). No se pudo leer el texto oficial en el sitio de la BCN. Aun así, el diseño guarda la prueba de cada consentimiento y permite retirarlo con un toque.

## Goals / Non-Goals

**Goals:**

- Que un cliente que no acepta los avisos de cargamento no los reciba, incluso si se da de baja con el envío en curso.
- Que el administrador vea a quién y qué va a enviar antes de confirmar, y después a quién le llegó.
- Que un doble clic, un reintento o un segundo envío no dupliquen mensajes.
- Reutilizar la cola, los reintentos y el webhook existentes.

**Non-Goals:**

- Editar el texto del aviso desde la app: es una plantilla que aprueba Meta.
- Interpretar textos libres como "no quiero más avisos". Reciben la respuesta automática, y el administrador registra la baja en la ficha.
- Recibir el webhook `user_preferences` de Meta. El código `131050` da la misma información al siguiente envío, sin otra suscripción que configurar.
- Repartir en varios días un envío que supere las 250 personas.

## Decisions

### 1. El consentimiento vive en `customers`, con estado actual e historial

`Customer` suma `shipment_notices` (`UNSET`, `GRANTED` o `WITHDRAWN`, por defecto `UNSET`), `shipment_notices_at` y `shipment_notices_source`. Un modelo nuevo, `ShipmentNoticeChange`, guarda cada cambio: cliente, estado, medio y fecha. Los medios son `ADMIN` (ficha), `WHATSAPP_BUTTON` y `WHATSAPP_SETTINGS` (baja nativa).

Toda escritura pasa por `customers.consent.set_shipment_notices(customer, status, source, at)`, que bloquea la fila del cliente, no hace nada si el estado ya es ese o si `at` es anterior al último cambio, y guarda el cambio y su historial en una transacción. Devuelve si hubo un cambio.

- **Tres estados y no un booleano:** la invitación debe distinguir a quien nunca respondió de quien se dio de baja.
- **Historial y no solo el último cambio:** al darse de baja se perdería la prueba de que la persona había aceptado.

### 2. La ficha envía el consentimiento solo si el administrador lo cambió

La API entrega `shipment_notices: {status, changed_at, source}` y acepta el campo opcional `accepts_shipment_notices`. El formulario lo incluye solo si la casilla difiere de su valor al abrir. Así, guardar una ficha abierta hace rato no vuelve a suscribir a quien se acaba de dar de baja. Al registrar un cliente, una casilla sin marcar lo deja en `UNSET`, no en `WITHDRAWN`.

### 3. Un envío masivo es un `Broadcast` con mensajes en la cola actual

`Broadcast` guarda `kind` (`SHIPMENT` o `INVITATION`), `shipment` (`PROTECT`, obligatorio solo en `SHIPMENT`), los filtros usados y `created_at`. `OutgoingMessage` suma `broadcast` y `customer` (`SET_NULL`, para que el conteo sobreviva si se elimina el cliente), y los tipos `SHIPMENT_NOTICE`, `INVITATION` y `CONSENT_REPLY`. Las restricciones `outgoing_kind_valid` y `outgoing_kind_fields` se amplían.

Los reintentos, `SKIP LOCKED` y la recuperación al reiniciar se heredan sin cambios. Los avisos de pedidos comparten la cola: con lotes de 20 cada 5 segundos, un envío a 50 clientes los demora menos de un minuto.

*Alternativa descartada:* una cola aparte para los envíos masivos. Duplica la lógica de reintentos sin beneficio con este volumen.

### 4. Elegibilidad en un solo lugar

`whatsapp/audience.py` calcula los destinatarios para la vista previa y para el envío:

| | Aviso de cargamento | Invitación |
|---|---|---|
| Consentimiento | `GRANTED` | `UNSET` |
| Cliente | activo | activo |
| Se excluye a quien ya tiene | un aviso de ese cargamento | una invitación |

Un mensaje previo deja de excluir si está `FAILED`, con dos excepciones: `interrupted` excluye siempre, porque pudo haber llegado, y `131049` excluye durante 24 horas.

Los filtros son comuna, producto comprado y rango de fechas del último pedido (`last_order_from`, `last_order_to`, por fecha de registro en hora de Chile). Los pedidos cancelados no cuentan.

### 5. El envío recibe la lista que el administrador vio

- `GET /api/whatsapp/broadcasts/preview/`, con `kind`, `shipment` y los filtros: texto, botón, destinatarios y cuántos quedan fuera por cada motivo.
- `POST /api/whatsapp/broadcasts/`, con `kind`, `shipment`, los filtros y `customers` (los ids mostrados): crea el envío y devuelve cuántos mensajes creó y cuántos clientes quedaron fuera. Responde 409 si no queda ninguno.
- `GET /api/whatsapp/broadcasts/?shipment=<id>` o `?kind=INVITATION`: envíos con su resultado.

El `POST` abre una transacción, bloquea las filas de esos clientes en orden de id, recalcula la elegibilidad y crea los mensajes. Una segunda confirmación simultánea espera el bloqueo y ya no encuentra a nadie. Enviar los ids, y no solo los filtros, evita que reciba el aviso alguien que se sumó después de la vista previa.

*Alternativa descartada:* una restricción única por cargamento y cliente. Impediría repetir el envío a quienes les falló, por ejemplo por una plantilla sin aprobar.

### 6. El worker revisa otra vez antes de enviar

Un mensaje puede esperar horas por los reintentos. Antes de enviar un `SHIPMENT_NOTICE`, `deliver` comprueba que el cliente exista, siga activo y en `GRANTED`, y que el cargamento no esté anulado. Para una `INVITATION`, que siga activo y en `UNSET`. Si no se cumple, el mensaje queda `FAILED` con un código propio (`not_eligible` o `shipment_voided`) y su motivo, sin llamar a Meta. El celular es el vigente del cliente, como en los avisos de pedidos.

### 7. Los botones se reconocen por el mensaje tocado

Cada plantilla lleva un solo botón. Al llegar un mensaje `button`, el webhook busca `context.id` entre los `wamid` salientes: si es un `SHIPMENT_NOTICE`, es una baja; si es una `INVITATION`, una suscripción. Si no encuentra el mensaje (por ejemplo, un envío interrumpido que sí llegó), compara el texto del botón con los dos textos conocidos.

El cliente es el que tiene hoy el celular del remitente, igual que en `InboundMessage`, y la fecha del cambio es la del toque. Si `set_shipment_notices` informa un cambio, se encola un `CONSENT_REPLY` de texto libre: el toque abre la conversación de 24 horas. Estos toques no pasan por `queue_auto_reply`. Todo ocurre en la transacción que guarda el mensaje entrante, así que un evento repetido no se procesa dos veces.

*Alternativa descartada:* un `payload` propio por botón. Las páginas de Meta consultadas no documentan cómo enviarlo en estas plantillas, y `context.id` basta.

### 8. Códigos de Meta

`131050` se agrega a los errores permanentes: "El cliente dejó de aceptar mensajes de marketing del negocio desde WhatsApp". Puede llegar al enviar o por el webhook de estados. En ambos casos se llama a `set_shipment_notices(..., WITHDRAWN, WHATSAPP_SETTINGS)`. `131049` ya es permanente para la cola y no cambia.

### 9. Plantillas de marketing

Idioma `es_CL`, categoría marketing, variables con nombre. El usuario las crea en Meta después de aprobar los textos.

| Plantilla | Texto | Botón |
|---|---|---|
| `cargamento_disponible` | Hola {{nombre}}!, nos llegó un nuevo cargamento de pellets: {{productos}}. Si quieres hacer un pedido, responde este mensaje y te enviaremos nuestro contacto. | No recibir más avisos |
| `invitacion_cargamentos` | Hola {{nombre}}!, ahora podemos avisarte por WhatsApp cuando nos llegue un cargamento de pellets. Si quieres recibir estos avisos, toca el botón. Podrás dejar de recibirlos cuando quieras. | Quiero recibir avisos de cargamento |

`productos` es la lista de productos del cargamento, sin cantidades: "Pellet Sur 15 kg y Pellet Andes 18 kg".

Confirmaciones, en texto libre:

- **Suscripción:** "Listo, te avisaremos cuando nos llegue un cargamento de pellets. Si quieres dejar de recibir estos avisos, toca el botón que viene en cada uno."
- **Baja:** "Listo, ya no recibirás avisos de cargamentos. Te seguiremos avisando sobre tus pedidos."

La respuesta automática deja de decir "avisos automáticos de tus pedidos de pellets" y pasa a decir "avisos automáticos", porque ya no son solo de pedidos.

Los textos de las plantillas viven en `whatsapp/broadcasts.py` para la vista previa. Si Meta pide un cambio, se actualizan ahí y en esta tabla.

### 10. Interfaz

Consultado con `ui-ux-pro-max` (confirmación de acciones irreversibles, estados que no dependen solo del color, conteos anunciados con contexto). Usa los componentes y estilos existentes.

**Página propia, no un diálogo.** Filtros, texto y lista de destinatarios no caben bien en un diálogo en el celular, y una página conserva los filtros en la URL y el botón Atrás.

- `/inventario/cargamentos/:id/aviso`, "Avisar del cargamento".
- `/clientes/invitacion`, "Invitar a recibir avisos".

Ambas usan el mismo componente, de arriba hacia abajo:

1. **Envíos anteriores**, si hay: fecha y tres conteos con icono y texto ("Llegó a 9", "En camino 1", "No llegó a 2"). Los fallidos se despliegan con nombre y motivo. Un botón Actualizar, como en los avisos del pedido, sin recarga automática.
2. **Mensaje**: el texto como lo verá el primer destinatario y, debajo, el botón que trae, dibujado como texto y no como control.
3. **Destinatarios**: los filtros con etiqueta visible, el conteo ("12 clientes recibirán el aviso") en una región `role="status"`, la lista de nombres con comuna, y cuántos quedan fuera y por qué.
4. **Acción principal**: "Enviar a 12 clientes". Abre `ConfirmDialog` con la cantidad, la aclaración de que no se puede deshacer y de que Meta cobra cada mensaje entregado. El botón queda ocupado mientras se envía.

Sin destinatarios, un estado vacío explica el motivo y enlaza a la salida útil: invitar clientes si nadie está suscrito, o quitar los filtros. Si cambian los filtros mientras carga la lista, el botón de enviar se deshabilita hasta tener la nueva.

**Entradas.** Tras registrar un cargamento, el mensaje de éxito de Inventario suma el enlace "Avisar a los clientes". Cada cargamento no anulado de Movimientos tiene el mismo enlace; uno anulado con envíos muestra "Ver avisos enviados". En Clientes, "Invitar a recibir avisos" es una acción secundaria.

**Ficha.** Una casilla "Acepta avisos de cargamento" con una ayuda debajo que dice el estado, la fecha y el medio. Si el cliente se dio de baja: "Se dio de baja el 3 de enero desde WhatsApp. Vuelve a marcarla solo si te lo pidió." La lista de clientes suma la casilla "Solo quienes aceptan avisos de cargamento", con el parámetro `avisos=aceptan`.

### 11. Desarrollo y prueba sin Meta

Todo se desarrolla en local con `WHATSAPP_SENDER=fake`. `whatsapp_simulate` suma `button <wamid>`, que envía al webhook local, firmado, el toque del botón de ese mensaje, y su opción `status ... failed --code` ya permite probar `131049` y `131050`.

Con el número de prueba de Meta solo se puede probar una plantilla creada en la cuenta de prueba, así que ese paso es opcional. Para la prueba de humo en producción quedan: que Meta acepte las dos plantillas, que el toque real llegue con el `context.id` esperado y que se reciban las confirmaciones. Se hace con un cliente de prueba cuyo celular sea del usuario, filtrando para que sea el único destinatario.

## Risks / Trade-offs

- **La invitación es un mensaje de marketing a personas que aún no aceptaron marketing.** Meta exige aceptación previa, y los reportes o bloqueos bajan la calidad del número, que también envía los avisos de pedidos. → Se envía una sola vez, solo a clientes activos, y los filtros permiten limitarla a quienes compraron hace poco. La alternativa sin riesgo es preguntar en persona o por teléfono y marcar la casilla. El usuario decide si la usa.
- **Meta puede rechazar una plantilla o pedir cambios.** → La app funciona igual: los envíos fallan con el motivo y se repiten sin duplicar cuando se aprueba.
- **Un envío a más de 250 personas en 24 horas supera el tope actual.** → Hay unos 50 clientes. El excedente fallaría con su motivo y podría enviarse al día siguiente.
- **Un aviso "enviado" puede no confirmarse nunca**, por ejemplo con el celular apagado. → Se muestra "en camino", no como entregado.
- **El texto de la vista previa puede diferir del aprobado en Meta.** → La prueba de humo compara ambos.
- **La respuesta a un aviso llega como máximo una vez al día.** Quien responde "quiero 10 bolsas" recibe el contacto del administrador, no un pedido. → `pedidos-por-whatsapp` lo resuelve.

## Migration Plan

1. El usuario aprueba los textos y crea las dos plantillas en Meta.
2. Las migraciones solo agregan columnas y tablas y amplían restricciones. Los clientes existentes quedan en `UNSET`, sin suscribir a nadie.
3. Release y `deploy/publish.sh`, cuando el usuario lo pida, y prueba de humo.
4. Para volver atrás se publica el commit anterior. Las migraciones no se revierten: las columnas nuevas obligatorias llevan `db_default`, para que el código anterior pueda seguir creando clientes y mensajes. Eso basta siempre que no queden mensajes masivos en la cola: el worker anterior los trataría como texto libre. Antes de volver atrás se marcan como fallidos los que estén pendientes.
