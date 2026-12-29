# Design

## Context

La motivación y el alcance están en `proposal.md`; el comportamiento, en `specs/whatsapp-notifications/spec.md`. Lo que condiciona el diseño:

- **Cambios de estado.** Todos pasan por `orders.services._change_status()`, que guarda el pedido y crea un `OrderEvent` de tipo `STATUS_CHANGE` con `from_status` y `to_status`, dentro de la transacción del pedido.
  - Una sola operación puede generar dos cambios: al entregar un pedido pagado se registran Entregado y luego Finalizado.
  - La señal `order_changed` se emite una vez por operación con el estado final y no informa el estado anterior. Por eso no sirve para decidir qué avisos corresponden (por ejemplo, la cancelación desde Confirmado).
  - Los eventos son inmutables y nunca se crean con `bulk_create`.
- **Sin cola de tareas.** Django 6.1 trae el framework de tareas, pero sus backends incluidos (`ImmediateBackend` y `DummyBackend`) son solo para desarrollo y pruebas, y ejecutar las tareas exige un backend de terceros.
- **Servicios.** Producción corre Gunicorn con 3 workers, PostgreSQL 19 y Caddy en una e2-medium (`compose.prod.yaml`). El entorno local usa `compose.yaml`, con Vite como única puerta de entrada.
- **Dependencias.** El backend no declara un cliente HTTP: `requests` está en `uv.lock` solo como dependencia transitiva de allauth.
- **Celulares.** `customers.normalization.normalize_cl_mobile()` ya normaliza y valida al formato `+569XXXXXXXX`.
- **Configuración en la interfaz.** Pedidos ya tiene un patrón para la configuración: el botón secundario [Despacho] abre un diálogo con un formulario breve.
- **Requisitos del proyecto.** Los secretos se leen solo del `.env`, y desde el entorno local nunca se envían mensajes a clientes reales (`openspec/config.yaml`, "Servicios de Meta").

## Goals / Non-Goals

**Goals:**

- Que ningún cambio de estado dependa de Meta: el aviso se registra en la misma transacción y se envía desde otro proceso.
- Usar como cola una tabla de PostgreSQL, sin agregar Redis ni librerías de colas.
- Enviar cada aviso a lo más una vez, aunque el envío se interrumpa a medias.
- Desarrollar y probar casi todo sin Meta: emisor simulado y webhooks firmados en local.
- Dejar listo lo que reutilizarán `avisos-de-cargamento-whatsapp` y `pedidos-por-whatsapp`: el cliente de la Cloud API, la cola de salida, el webhook y el registro de mensajes entrantes.

**Non-Goals:**

- Garantizar la entrega "exactamente una vez". Si el proceso se cae entre la respuesta de Meta y el guardado del resultado, el aviso queda fallido; no se reenvía.
- Reenviar a mano un aviso fallido desde la interfaz. Por ahora el administrador avisa por su WhatsApp personal.
- Actualizar en vivo el detalle del pedido: los estados de entrega se ven al abrirlo o recargarlo.
- Gestionar las plantillas desde TPVision: se crean y aprueban en el panel de Meta.
- Varios números o varias cuentas de WhatsApp.

## Decisions

### 1. Una app `whatsapp` que reacciona a los eventos de estado

La app nueva escucha `post_save` de `OrderEvent`, y por cada evento `STATUS_CHANGE` recién creado decide si corresponde un aviso según su `from_status` y `to_status`:

| Evento | ¿Aviso? |
| :----- | :------ |
| → Confirmado (desde Pendiente o desde Reprogramado) | Sí, `pedido_confirmado` |
| → En reparto | Sí, `pedido_en_reparto` |
| → Entregado | Sí, `pedido_entregado` |
| → Reprogramado | Sí, `pedido_reprogramado` |
| Confirmado → Cancelado | Sí, `pedido_cancelado` |
| Pendiente → Cancelado, → Finalizado, registro inicial | No |

El aviso se crea en la misma transacción del pedido. Si la transacción se revierte, el aviso desaparece con ella.

- **Por qué:** el evento tiene justo la información necesaria (estado anterior y nuevo), existe uno por cada cambio y `orders` no necesita cambios, como indica la propuesta. Además, la relación 1:1 entre aviso y evento impide los avisos duplicados por construcción.
- **Alternativas:**
  - Escuchar `order_changed`: no informa el estado anterior y junta Entregado y Finalizado en una sola emisión.
  - Agregar `from_status` a la señal: obliga a cambiar `orders` y su documentación sin ganar nada.
  - Llamar a `whatsapp` desde `orders.services`: acopla `orders` a WhatsApp.

### 2. Cola de salida en PostgreSQL y un proceso de envío propio

`OutgoingMessage` es a la vez el registro que ve el administrador y la cola de envío. Tiene dos tipos:
- `ORDER_STATUS`: plantilla, con `order` y `order_event` (1:1, único);
- `AUTO_REPLY`: texto libre, sin pedido.

Los campos principales son el estado, los intentos, `next_attempt_at`, el `wamid` de Meta (único), el código y el motivo del error, los parámetros de la plantilla y las fechas de creación y envío.

El comando `python manage.py whatsapp_worker` corre como un servicio aparte, `worker`, con la misma imagen del backend, en `compose.yaml` y en `compose.prod.yaml`. Cada ~5 segundos repite este ciclo:

1. Toma un lote de mensajes listos con `SELECT … FOR UPDATE SKIP LOCKED`. Un mensaje está listo si:
   - está pendiente y su `next_attempt_at` ya pasó;
   - y, si es de un pedido, no tiene un aviso anterior del mismo pedido que siga pendiente.
2. Marca el lote como `SENDING` y confirma la transacción.
3. Llama a Meta fuera de toda transacción.
4. Guarda el resultado en una transacción corta: `SENT` con su `wamid`, un reintento o `FAILED`.

- **Por qué:**
  - el registro de avisos ya es una tabla, así que convertirlo en cola no agrega infraestructura;
  - `SKIP LOCKED` permite correr más de un worker sin envíos dobles;
  - un proceso aparte no ocupa los workers de Gunicorn ni alarga las solicitudes del administrador.
- **Alternativas:**
  - Celery o RQ: agregan Redis y otro servicio para un volumen de decenas de mensajes al día.
  - El framework de tareas de Django con un backend de terceros (`django-tasks`): agrega una dependencia y una segunda tabla de tareas, además del registro de avisos.
  - Enviar en `transaction.on_commit` dentro de la solicitud: la solicitud espera a Meta y no hay dónde programar reintentos.
  - Un cron que corra cada minuto: más latencia y una configuración más en el servidor.

### 3. Estados internos y reintentos

Los estados internos son `PENDING`, `SENDING`, `SENT`, `DELIVERED`, `READ` y `FAILED`. La interfaz muestra `SENDING` como "pendiente".

- **Errores transitorios, que se reintentan:** errores de red o *timeout*, HTTP 5xx, y los códigos de Meta de límite de tasa (`130429`, `131056`) o de servicio no disponible (`131000`, `131016`).
  - Hay hasta 6 intentos, con esperas de 1, 5 y 15 minutos y de 1 y 3 horas, unas 4 horas y media en total. Al agotarlos, el aviso queda `FAILED`.
- **Errores permanentes, sin reintentos:** cualquier otro error. Cada código conocido se traduce a un motivo en español:
  - `131026`: el número no puede recibir WhatsApp;
  - `132001`: la plantilla no existe;
  - `132000`: los parámetros no coinciden con la plantilla;
  - `190` o HTTP 401: credenciales inválidas;
  - `131047`: pasaron más de 24 horas desde el último mensaje del cliente.
- **Recuperación al arrancar:** el worker marca como `FAILED`, con el motivo "Se interrumpió el envío y no se sabe si llegó", todo mensaje que haya quedado en `SENDING`. La Cloud API no ofrece una clave de idempotencia, así que reenviarlo podría duplicarlo. La spec prefiere perder un aviso a duplicarlo.
- **Estados del webhook:** el webhook actualiza el estado por `wamid` siguiendo el orden `SENT < DELIVERED < READ`, y nunca lo hace retroceder.
  - Un `failed` de Meta solo se aplica si el aviso todavía no figura como entregado o leído.
- **Destinatario y parámetros:**
  - el celular se toma del cliente justo antes de enviar, así que un celular corregido a tiempo se respeta;
  - los parámetros de la plantilla (fecha, franja) se fijan al crear el aviso, porque describen ese cambio de estado.

### 4. Cliente de la Cloud API con la biblioteca estándar

`whatsapp/cloud_api.py` llama a `POST https://graph.facebook.com/<versión>/<PHONE_NUMBER_ID>/messages` con `urllib.request` y un *timeout* de 10 segundos.

Un emisor común (`send_template`, `send_text`) tiene dos implementaciones:
- `CloudApiSender`;
- `FakeSender`, que solo registra en el log y devuelve un `wamid` ficticio (`fake.<uuid>`).

`WHATSAPP_SENDER` elige entre `fake`, el valor por defecto, y `cloud`. Con `cloud`, el arranque falla si falta alguna de las variables requeridas, para no quedar a medias en producción.

- **Por qué:** son dos llamadas JSON simples. La biblioteca estándar evita depender de forma oculta de `requests` y no agrega una dependencia nueva.
- **Alternativas:**
  - Declarar `httpx` o `requests`: más cómodo, pero innecesario para este volumen.
  - Un SDK de Meta: no hay uno oficial mantenido para Python.

**Variables de entorno**, que van al `.env` y al `.env.example` sin valores:
- `WHATSAPP_SENDER`;
- `WHATSAPP_ACCESS_TOKEN`: token permanente del usuario del sistema;
- `WHATSAPP_PHONE_NUMBER_ID`;
- `WHATSAPP_BUSINESS_ACCOUNT_ID`;
- `WHATSAPP_APP_SECRET`;
- `WHATSAPP_VERIFY_TOKEN`;
- `WHATSAPP_GRAPH_VERSION`, con un valor por defecto en `settings.py`.

Las credenciales no se registran nunca. Los errores de Meta se guardan solo con su código y su mensaje, que no contienen el token.

### 5. Webhook en `/webhooks/whatsapp/`

Es una vista de Django simple, no de DRF, con `csrf_exempt` y sin autenticación de sesión.

- **`GET`:** responde `hub.challenge` si `hub.mode == "subscribe"` y `hub.verify_token` coincide con `WHATSAPP_VERIFY_TOKEN` (comparado con `hmac.compare_digest`). Si no, responde 403.
- **`POST`:**
  1. Calcula el HMAC-SHA256 del cuerpo crudo con `WHATSAPP_APP_SECRET` y lo compara con `X-Hub-Signature-256` usando `compare_digest`. Si la firma falta o no coincide, responde 403 sin parsear el cuerpo.
  2. Procesa el evento en una transacción y responde 200. También responde 200 a eventos válidos que no le interesan, para que Meta no los reintente.
     - Para cada `statuses[]`, actualiza el `OutgoingMessage` con ese `wamid`. Es idempotente, porque solo avanza de estado.
     - Para cada `messages[]`, crea un `InboundMessage` con `wamid` único. Si ya existía, lo ignora: así no se duplica ni se repite la respuesta.
     - Si el mensaje es nuevo y no es una reacción con emoji, aplica la respuesta automática (decisión 6).

El procesamiento es corto y solo escribe en la base. El envío de la respuesta queda en la cola, así que el webhook nunca espera a Meta.

Caddy agrega `/webhooks/*` al matcher `@backend`, y Vite agrega `/webhooks` a su proxy para las pruebas locales.

### 6. Respuesta automática limitada a una cada 24 horas

La tabla `AutoReplyThrottle(phone único, last_sent_at)` controla el límite. El webhook hace un `UPDATE … WHERE phone = %s AND last_sent_at < now() - 24h` atómico, o inserta la fila si no existía. Solo si afectó una fila encola un `AUTO_REPLY` hacia ese número.

- **Por qué:** dos mensajes simultáneos del mismo número no generan dos respuestas, sin necesidad de bloqueos explícitos.
- **Alternativa:** consultar el último `AUTO_REPLY` enviado. Es más simple, pero tiene una condición de carrera con mensajes simultáneos.

Sin contacto configurado no se encola nada, pero el mensaje entrante igual se guarda. La respuesta es texto libre, permitido porque el cliente acaba de escribir y está abierta la ventana de atención de 24 horas. No necesita plantilla y no tiene costo.

### 7. Contacto del administrador

`WhatsAppSettings` es una fila única (pk=1), igual que `DeliverySettings`, con `admin_phone`, que puede estar vacío. Se valida con `normalize_cl_mobile()`.

La API sigue el patrón de `settings/delivery-fee/`:
- `GET` y `PUT /api/settings/whatsapp-contact/`;
- `GET /api/orders/<id>/notifications/`, servido por la app `whatsapp`. No se incluye en el detalle del pedido para no acoplar el serializador de `orders` a WhatsApp, y para que un error en los avisos no rompa el detalle.

Todo protegido igual que el resto de la API.

### 8. Interfaz (planificada con ui-ux-pro-max)

**Detalle del pedido, tarjeta "Avisos de WhatsApp":**
- Va después de "Historial" y usa las mismas clases de tarjeta y línea de tiempo.
- Muestra los avisos del más reciente al más antiguo.
- **Cada aviso:**
  - un título con el estado que lo originó ("Aviso de confirmación", "Aviso de reparto", etc.);
  - la fecha y hora de creación con `<time>`;
  - el estado de entrega con `StatusBadge`, con icono y texto, nunca solo color:
    - Pendiente: `Clock`, tono neutro;
    - Enviado: `Check`, tono información;
    - Entregado: `Checks`, tono información;
    - Leído: `Checks` relleno, tono éxito;
    - Fallido: `WarningCircle`, tono peligro.
  - Si falló, el motivo en texto secundario, debajo, con `overflow-wrap: anywhere`.
- **Sin avisos:** un texto breve, "Este pedido aún no tiene avisos", sin un `EmptyState` grande.
- **Avisos simulados:** en local, la tarjeta agrega "Envío simulado: no salió de este equipo", para que no se confundan con envíos reales.
- **Accesibilidad:** la lista es un `<ol>` con `aria-labelledby` hacia el título de la tarjeta. Los iconos junto al texto llevan `aria-hidden`. No se usan regiones vivas, porque la tarjeta no se actualiza sola.

**Pedidos, botón secundario [WhatsApp]:**
- Va junto a [Despacho], con el icono `WhatsappLogo`.
- Abre el diálogo "Avisos por WhatsApp", con un solo campo:
  - el campo "Celular de contacto", de tipo `tel` y `autocomplete="tel"`;
  - la ayuda permanente: "Los clientes que escriban al número de avisos recibirán este número para hablar contigo.";
  - la validación de los demás formularios: error junto al campo, `ErrorSummary` y foco en el resumen al fallar.
- Si se deja vacío, se guarda vacío y la respuesta automática se desactiva; la ayuda lo indica.
- Al guardar, cierra el diálogo y muestra un `Flash` con el resultado, como el cargo por despacho.

### 9. Textos de las plantillas (aprobados por el usuario el 2026-12-22)

Todas son de categoría *utility*, en idioma `es_CL` ("Español (CHL)"), con variables con nombre, sin encabezado, pie ni botones, y sin montos.

- **Categoría:** Meta exige que una plantilla de utilidad esté ligada a una transacción concreta, o la aprueba como marketing. Por eso cada texto identifica el pedido con su cantidad de bolsas, y se evitan los agradecimientos genéricos.
- **Variables:** ningún texto empieza ni termina con una variable, y al crear cada plantilla se da un ejemplo de cada una.

| Plantilla | Texto |
| :-------- | :---- |
| `pedido_confirmado` | Hola {{nombre}}!, tu pedido de {{bolsas}} de pellets quedó confirmado para el {{fecha}}, entre las {{hora_inicio}} y las {{hora_fin}} horas. Te avisaremos cuando salga a reparto. |
| `pedido_en_reparto` | Hola {{nombre}}!, tu pedido de {{bolsas}} de pellets salió a reparto y llegará hoy entre las {{hora_inicio}} y las {{hora_fin}} horas. |
| `pedido_entregado` | Hola {{nombre}}!, entregamos tu pedido de {{bolsas}} de pellets. Si notas algún problema con la entrega, escribe a este número. |
| `pedido_reprogramado` | Hola {{nombre}}, hoy no pudimos entregar tu pedido de {{bolsas}} de pellets. Te contactaremos para acordar una nueva fecha de entrega. |
| `pedido_cancelado` | Hola {{nombre}}, tu pedido de {{bolsas}} de pellets para el {{fecha}} fue cancelado. Si tienes dudas, escribe a este número y te indicaremos cómo contactarnos. |

**Estado en Meta** (consultado el 2026-12-28): las 5 están aprobadas en la cuenta real del negocio, como *utility*, en `es_CL` y con variables con nombre. La tabla tiene los textos tal como quedaron aprobados: tres llevan "!" después del nombre, a diferencia de la versión inicial. Las variables no cambiaron.

Los valores de las variables son estos:

| Variable | Valor | Ejemplo |
| :------- | :---- | :------ |
| `nombre` | Nombre del cliente, tal como está registrado | María González |
| `bolsas` | Total de bolsas del pedido, con la palabra en singular o plural | 20 bolsas, 1 bolsa |
| `fecha` | Fecha de entrega, en formato largo | martes 23 de diciembre |
| `hora_inicio` y `hora_fin` | Horas de la franja, como `HH:MM` | 10:00 y 13:00 |

Si el pedido cambia de bolsas después del aviso (por ejemplo, durante el reparto), los avisos siguientes muestran el total vigente al crearse cada uno.

**Respuesta automática** (texto libre): "Hola, este número solo envía avisos automáticos de tus pedidos de pellets. Para hacer un pedido o cualquier consulta, escríbenos aquí: https://wa.me/569XXXXXXXX".

### 10. Desarrollo y pruebas sin Meta, y prueba de humo en producción

**Pruebas automáticas** (pytest, en la CI), sin red:
- la regla de la decisión 1, para cada transición;
- la cola: orden, reintentos, recuperación de `SENDING` y `SKIP LOCKED`;
- el cliente HTTP, con un servidor o un `urlopen` simulado;
- el webhook, con cuerpos firmados por la misma función HMAC y un secreto de prueba: firma, estados desordenados, eventos repetidos y respuesta automática.

**En local, sin Meta:**
- `WHATSAPP_SENDER=fake` es el valor por defecto, y el servicio `worker` corre en `compose.yaml`.
- El comando `python manage.py whatsapp_simulate` firma y envía al webhook local eventos de ejemplo:
  - `status <wamid> delivered|read|failed`;
  - `message <celular> "<texto>"`.

  Con eso se revisa en el navegador, con Playwright, el ciclo completo de un aviso y de una respuesta automática.

**De punta a punta en local, con el número de prueba de Meta:**
- Se publica el entorno local con Tailscale Funnel; Vite reenvía `/webhooks` al backend.
- Se configura el número de prueba con un *override* de webhook por número (`webhook_configuration.override_callback_uri`) hacia la URL del Funnel. Si no sirve, se usa una app de Meta de desarrollo aparte.
- Las credenciales del número de prueba van solo al `.env` local.
- Se crean clientes de prueba con los celulares autorizados en el número de prueba, y nunca con celulares de clientes reales.

**Prueba de humo en producción, después del release:**
- Con el chip real y `WHATSAPP_SENDER=cloud`: verificar el webhook en el panel de Meta y suscribir el campo `messages`.
- Confirmar un pedido de un cliente de prueba con el celular del usuario y comprobar que el aviso llega y pasa a entregado y leído en el detalle.
- Escribir al número para comprobar la respuesta automática y que no se repite antes de 24 horas.
- Cancelar el pedido de prueba, que debe avisar la cancelación.

## Risks / Trade-offs

- **[Meta rechaza o recategoriza una plantilla como marketing]** → Los textos son informativos, sin promociones. Se piden antes de programar, y mientras no estén aprobadas los avisos quedan fallidos con un motivo claro, sin afectar los pedidos.
- **[El worker se cae y nadie lo nota]** → `restart: unless-stopped` en producción. Los avisos pendientes esperan en la base y salen al volver el worker, dentro de su ventana de reintentos. Un aviso que lleva mucho tiempo pendiente se ve en el detalle del pedido.
- **[Un aviso llega tarde]** (por ejemplo, el de reparto después de varios reintentos) → La ventana total de unas 4,5 horas limita el atraso. Pasado ese tiempo, el aviso queda fallido en vez de llegar fuera de contexto.
- **[Caída entre la respuesta de Meta y el guardado]** → Ese aviso queda fallido aunque quizás llegó. Es la contracara de no duplicar, y la ventana es de milisegundos.
- **[Token permanente revocado o vencido]** → Todos los envíos fallan con el motivo "credenciales inválidas", visible en los pedidos. La prueba de humo de cada release lo detecta.
- **[El webhook expuesto recibe tráfico ajeno]** → Sin una firma válida no se procesa nada. La verificación usa comparación en tiempo constante y no revela información en la respuesta.
- **[Costo por mensaje]** → Solo 5 plantillas por pedido como máximo, y la respuesta automática es gratuita dentro de la ventana de 24 horas. Las tarifas para Chile se revisan en el panel de Meta.
- **[Un cliente con un número que no tiene WhatsApp]** → El aviso queda fallido con un motivo legible, y el administrador lo ve en el pedido.

## Migration Plan

1. **Antes de programar:** el usuario crea las 5 plantillas en el panel de Meta, con los textos que apruebe el administrador, y las envía a revisión.
2. **Implementación** en `feature/avisos-de-pedidos-whatsapp`: migración de la app `whatsapp`, con solo tablas nuevas y ningún cambio a las existentes; servicio `worker` y variables nuevas en `.env.example`. Se integra en `develop` después de verificarla en local.
3. **Release a `main`,** cuando el usuario lo decida, en un worktree temporal. Después:
   1. en el servidor, agregar las variables `WHATSAPP_*` al `.env` de producción, con `WHATSAPP_SENDER=cloud`;
   2. correr `deploy/publish.sh`, que migra, levanta `worker` y recarga Caddy con `/webhooks/*`;
   3. configurar en Meta la URL `https://tpvision.duckdns.org/webhooks/whatsapp/` con el token de verificación;
   4. hacer la prueba de humo de la decisión 10.
4. **Vuelta atrás:**
   - inmediata: `WHATSAPP_SENDER=fake` y reiniciar `backend` y `worker`; los avisos dejan de salir y los pedidos siguen funcionando;
   - completa: publicar el commit anterior con `deploy/publish.sh`. Las tablas nuevas quedan sin uso y no afectan a las existentes.

## Open Questions

- La versión de la Graph API que se fija por defecto en `WHATSAPP_GRAPH_VERSION`: se toma la vigente al implementar, consultando la documentación de Meta.
