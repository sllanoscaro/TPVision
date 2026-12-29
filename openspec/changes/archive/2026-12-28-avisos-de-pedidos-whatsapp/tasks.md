# Tasks

## 1. Preparación

- [x] 1.1 Antes de programar, el usuario crea en el panel de Meta las 5 plantillas de la decisión 9 del diseño, con los textos que apruebe el administrador, y las envía a revisión. Verificar que las 5 aparezcan en el panel "en revisión" o "aprobadas", y anotar en el diseño cualquier cambio de texto que pida Meta, y si alguna quedó como marketing
- [x] 1.2 Trabajar en la rama `feature/avisos-de-pedidos-whatsapp`, creada desde `develop` según Gitflow. Verificar con `git branch --show-current`
- [x] 1.3 Crear la app `backend/whatsapp`, con `apps.py`, `tests/` y su registro en `INSTALLED_APPS`. Agregar a `config/settings.py` las variables `WHATSAPP_*` de la decisión 4: `WHATSAPP_SENDER` es `fake` por defecto, y `WHATSAPP_GRAPH_VERSION` toma por defecto la versión vigente, consultada en la documentación de Meta. Agregar también la validación de arranque: con `cloud`, falla si falta una variable. Agregarlas sin valores a `.env.example`, con un comentario. Verificar que `python manage.py check` pase con `fake`, y que con `WHATSAPP_SENDER=cloud` y una variable faltante falle nombrándola, sin mostrar valores

## 2. Modelos y regla de avisos

- [x] 2.1 Crear los modelos y la migración de la decisión 2: `OutgoingMessage` (tipos `ORDER_STATUS` y `AUTO_REPLY`; estados `PENDING`, `SENDING`, `SENT`, `DELIVERED`, `READ` y `FAILED`), `InboundMessage`, `AutoReplyThrottle` y `WhatsAppSettings`, esta última con una fila única. Deben tener:
  - `order_event` 1:1 único;
  - `wamid` único y nulo en los mensajes salientes, y único en los entrantes;
  - un índice para tomar los mensajes listos.

  Verificar con `makemigrations --check` sin cambios pendientes, y con pruebas de que no se pueden crear dos avisos para el mismo evento ni dos mensajes entrantes con el mismo `wamid`
- [x] 2.2 Implementar el receptor de `post_save` de `OrderEvent` con la tabla de la decisión 1, que crea el aviso con su plantilla y sus variables con nombre de la decisión 9: nombre del cliente, total de bolsas con singular o plural, fecha en formato largo en español y horas `HH:MM`. Verificar con pruebas que recorran las transiciones de la spec:
  - confirmar, iniciar el reparto (desde el detalle y al iniciar la ruta), entregar, reprogramar y reconfirmar, y cancelar desde Confirmado: cada una crea un aviso;
  - entregar un pedido pagado crea un solo aviso;
  - cancelar desde Pendiente, registrar un pedido y pasar a Finalizado al marcar el pago no crean ninguno;
  - una transición rechazada no deja avisos;
  - los parámetros no incluyen montos

## 3. Emisor y proceso de envío

- [x] 3.1 Implementar `whatsapp/cloud_api.py` con `CloudApiSender`, sobre `urllib.request` con un *timeout* de 10 s, y `FakeSender`, ambos con `send_template` y `send_text`. Clasificar las respuestas en éxito (`wamid`), error transitorio o error permanente, con un motivo en español según la decisión 3. Verificar con pruebas sin red, simulando `urlopen`, para:
  - el cuerpo JSON exacto de una plantilla y de un texto;
  - los códigos `130429`, `131026`, `132001`, `190`, HTTP 5xx y un *timeout*;
  - que el token no aparezca en ningún motivo ni log (usando `caplog`)
- [x] 3.2 Implementar el comando `whatsapp_worker`, con el ciclo de la decisión 2, los reintentos con esperas de 1, 5 y 15 minutos y de 1 y 3 horas, la recuperación de `SENDING` al arrancar y el celular del cliente leído al enviar. Verificar con pruebas de una iteración del ciclo:
  - envío exitoso;
  - error transitorio y reintento programado;
  - intentos agotados, que dejan el aviso fallido con el último motivo;
  - error permanente sin reintento;
  - un `SENDING` huérfano queda fallido sin reenviarse;
  - el aviso de reparto espera al de confirmación pendiente;
  - un celular corregido antes del envío se respeta;
  - dos workers simultáneos no toman el mismo mensaje (`SKIP LOCKED`, con dos conexiones)
- [x] 3.3 Agregar el servicio `worker` a `compose.yaml` y a `compose.prod.yaml`, con la misma imagen y `.env` que `backend`, que dependa de que `backend` esté sano (así las migraciones ya corrieron), con `restart: unless-stopped` en producción. Verificar:
  - en local, `docker compose up -d worker` y confirmar un pedido: el aviso pasa a enviado por el emisor simulado y el log del worker lo registra sin credenciales;
  - `docker compose -f compose.prod.yaml config` es válido

## 4. Webhook y respuesta automática

- [x] 4.1 Implementar la vista `/webhooks/whatsapp/` de la decisión 5: verificación `GET` con `hub.verify_token` y firma `X-Hub-Signature-256` sobre el cuerpo crudo, ambas con `compare_digest`. Agregar `/webhooks` al proxy de `frontend/vite.config.ts` y `/webhooks/*` al matcher `@backend` de `deploy/caddy/Caddyfile`, actualizando su comentario. Verificar con pruebas:
  - el desafío con el token correcto, y un 403 con otro token;
  - 403 sin firma o con una firma inválida, sin cambios en la base;
  - 200 con un evento firmado que no interesa;
  - la configuración de Caddy es válida con `caddy validate` en un contenedor desechable
- [x] 4.2 Procesar `statuses[]`: avanzar el estado por `wamid` sin retroceder y aplicar `failed` solo antes de entregado. Procesar `messages[]`: guardar el `InboundMessage`, asociarlo al cliente por celular normalizado e ignorar los repetidos. Verificar con pruebas de los escenarios de la spec: leído, estados desordenados, fallo después del envío, mensaje de un cliente registrado, mensaje sin texto y mismo mensaje entregado dos veces
- [x] 4.3 Implementar la respuesta automática de la decisión 6, con un `UPDATE` atómico sobre `AutoReplyThrottle`, la cola de un `AUTO_REPLY` con el enlace `https://wa.me/<número sin +>`, y nada si no hay contacto configurado. Verificar con pruebas:
  - primer mensaje: responde;
  - segundo mensaje 2 horas después: no responde;
  - pasadas 24 horas: vuelve a responder;
  - sin contacto: no responde y el mensaje queda guardado;
  - dos mensajes simultáneos del mismo número encolan una sola respuesta
- [x] 4.4 Crear el comando `whatsapp_simulate`, con `status <wamid> delivered|read|failed` y `message <celular> "<texto>"`, que firma con `WHATSAPP_APP_SECRET` y envía al webhook local. Si el secreto no está configurado, termina con un mensaje claro. Verificar en local: simular `read` sobre un aviso enviado lo deja leído, y simular un mensaje encola la respuesta automática, que el worker envía con el emisor simulado

## 5. API

- [x] 5.1 Exponer:
  - `GET` y `PUT /api/settings/whatsapp-contact/`, que valida y normaliza con `normalize_cl_mobile()` y acepta vacío para desactivar la respuesta;
  - `GET /api/orders/<id>/notifications/`, en la app `whatsapp`, con los avisos del más reciente al más antiguo: estado que los originó, fecha de creación, estado de entrega (con `SENDING` mostrado como pendiente), motivo y si fue simulado.

  Ambos con la misma protección que el resto de la API. Verificar con pruebas:
  - guardar `9 1234 5678` devuelve `+56912345678`;
  - un fijo se rechaza con el mensaje del celular inválido;
  - sin sesión se rechaza;
  - un pedido inexistente da 404;
  - las respuestas nunca incluyen credenciales

## 6. Interfaz

- [x] 6.1 En `frontend/src/lib/`, agregar los tipos y las funciones de los dos endpoints, junto con las etiquetas y los iconos de cada estado de entrega según la decisión 8. Verificar con `tsc -b` y oxlint sin errores
- [x] 6.2 En `OrderDetailPage`, agregar la tarjeta "Avisos de WhatsApp" de la decisión 8, después de Historial, cargada por separado para que un error en ella no rompa el detalle. Usar las skills ui-ux-pro-max y modern-web-guidance. Verificar:
  - con pruebas de Vitest: sin avisos, un aviso entregado, uno fallido con su motivo, la nota de envío simulado y el estado comunicado con texto, no solo con color;
  - con Playwright en el navegador, en escritorio y a 390 px, confirmando un pedido y simulando `delivered` y `failed` con `whatsapp_simulate`, sin errores en la consola
- [x] 6.3 En `OrdersPage`, agregar el botón [WhatsApp] y el diálogo "Avisos por WhatsApp" con el campo de celular de contacto, su ayuda, validación, resumen de errores y `Flash` al guardar, siguiendo el patrón de [Despacho]. Verificar:
  - con pruebas de Vitest: guardar válido, celular inválido con el error junto al campo y el foco en el resumen, y guardar vacío;
  - con Playwright: guardar el contacto, escribir al número con `whatsapp_simulate message` y ver en el log del worker la respuesta con el enlace al contacto

## 7. Documentación

- [x] 7.1 Agregar al README la sección "Avisos por WhatsApp", con:
  - cómo funciona (cola, worker y webhook);
  - las variables `WHATSAPP_*` por nombre;
  - el emisor simulado y `whatsapp_simulate`;
  - la prueba de punta a punta con el número de prueba y Tailscale Funnel;
  - la prueba de humo en producción.

  Actualizar también "Producción": servicio `worker`, variables del `.env` de producción y configuración del webhook en Meta. Verificar que los comandos documentados corran tal como están escritos en local

## 8. Verificación integrada

- [x] 8.1 Correr los chequeos locales de la sección "Integración continua" del README: pytest, `tsc -b`, oxlint, Vitest, `scripts/validate-openspec.sh` y la construcción de las imágenes de producción. Verificar que todos pasen
- [x] 8.2 Prueba de punta a punta en local con el número de prueba de Meta, según la decisión 10:
  - credenciales de prueba solo en el `.env` local;
  - webhook con *override* por número hacia Tailscale Funnel;
  - un cliente de prueba con un celular autorizado.

  Verificar que confirmar, iniciar el reparto, entregar y cancelar otro pedido confirmado lleguen al celular, que el detalle muestre entregado y leído, y que la respuesta automática llegue una sola vez. Al terminar, volver a `WHATSAPP_SENDER=fake` y quitar el *override*

  **Hecha en producción el 2026-12-28**, por decisión del usuario, en vez de en local con el número de prueba, que no tiene las plantillas. Se publicó el release `3707acd` y se usó el número del negocio con el celular del usuario:
  - los avisos de confirmar, iniciar el reparto, entregar y cancelar llegaron y quedaron leídos en el registro;
  - la respuesta automática llegó al primer mensaje y no se repitió con el segundo;
  - `pedido_reprogramado` no se envió: está aprobada y sus variables coinciden con el código;
  - después se borraron los datos de prueba.
- [x] 8.3 Integrar en `develop` con `merge --no-ff` después de verificar, y borrar la rama local. Verificar que `git log --graph` muestre el merge y que la CI del push a `develop` pase

## Workflow follow-up

- Archivar el change en `develop` después de integrarlo, y borrar la rama local integrada.
- Release a `main`, solo cuando el usuario lo pida, en un worktree temporal. Luego, en el servidor:
  - agregar las variables `WHATSAPP_*` al `.env` de producción;
  - correr `deploy/publish.sh`;
  - configurar el webhook en Meta;
  - hacer la prueba de humo de la decisión 10 del diseño.
