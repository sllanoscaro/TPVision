# Tasks

## 1. Preparación

- [ ] 1.1 El usuario aprueba los textos de la decisión 9 y crea en Meta las plantillas `cargamento_disponible` e `invitacion_cargamentos`, de categoría marketing, idioma `es_CL`, con variables con nombre y su botón de respuesta rápida. Verificar que ambas figuren en revisión o aprobadas, y anotar en el diseño cualquier cambio de texto
- [ ] 1.2 Crear la rama `feature/avisos-de-cargamento-whatsapp` desde `develop`. Verificar con `git branch --show-current`

## 2. Consentimiento en clientes

- [ ] 2.1 Agregar a `Customer` los tres campos de la decisión 1, el modelo `ShipmentNoticeChange`, la migración y `customers/consent.py` con `set_shipment_notices`. Verificar con `makemigrations --check` y pruebas de:
  - clientes existentes y nuevos en `UNSET`;
  - cada cambio deja su fila de historial, con medio y fecha;
  - repetir el mismo estado, o aplicar un cambio con fecha anterior al último, no modifica nada;
  - dos cambios simultáneos no se pisan
- [ ] 2.2 Exponer `shipment_notices` y aceptar `accepts_shipment_notices` en `CustomerSerializer` (decisión 2), y agregar el filtro `shipment_notices=granted` a la lista. Verificar con pruebas de API de:
  - registrar con y sin la casilla;
  - suscribir y dar de baja con el medio `ADMIN`;
  - un `PATCH` sin el campo no cambia el consentimiento;
  - el filtro combinado con la búsqueda

## 3. Envíos masivos en el backend

- [ ] 3.1 Agregar `Broadcast`, los campos `broadcast` y `customer`, y los tipos nuevos de `OutgoingMessage`, con sus restricciones (decisión 3). Verificar con pruebas que la base rechaza combinaciones inválidas de tipo y campos, y que eliminar un cliente conserva sus mensajes en el conteo
- [ ] 3.2 Implementar `whatsapp/audience.py` (decisión 4). Verificar con pruebas de:
  - cada filtro y su combinación, con pedidos cancelados y los límites del rango en hora de Chile;
  - clientes inactivos, sin respuesta y dados de baja;
  - mensajes previos enviados, fallidos, interrumpidos y limitados por Meta antes y después de 24 horas
- [ ] 3.3 Implementar en `whatsapp/broadcasts.py` los textos de la decisión 9, la lista de productos en español y la creación del envío con bloqueo de los clientes (decisión 5). Verificar con pruebas de:
  - el texto con uno, dos y tres productos, sin precios ni cantidades;
  - una baja entre la vista previa y la confirmación;
  - dos confirmaciones simultáneas, con dos conexiones, crean un solo mensaje por cliente;
  - un id que no es elegible se ignora y se informa
- [ ] 3.4 Agregar los endpoints de vista previa, envío y resultado (decisión 5). Verificar con pruebas de API de:
  - los conteos de entregados, en camino y fallidos con motivo;
  - 409 sin destinatarios, y rechazo de un cargamento anulado o inexistente;
  - rechazo sin sesión en los tres

## 4. Envío, botones y bajas

- [ ] 4.1 Extender `deliver` a los tipos nuevos, con la revisión previa de la decisión 6. Verificar con pruebas de baja, cliente desactivado o eliminado y cargamento anulado con el mensaje en cola: no se llama al emisor y queda el motivo. Verificar también que los avisos de pedidos se envían igual que antes
- [ ] 4.2 Agregar el código `131050` y la baja que provoca, tanto en el envío como en el webhook de estados (decisión 8). Verificar con pruebas de ambos caminos y de que no se reintenta
- [ ] 4.3 Procesar en el webhook los toques de botón (decisión 7) y ajustar el texto de la respuesta automática (decisión 9). Verificar con pruebas de:
  - suscripción y baja por `context.id`, y por el texto del botón si no se encuentra el mensaje;
  - evento repetido, segundo toque y toque atrasado: sin cambio ni segunda confirmación;
  - celular sin cliente;
  - el toque no genera la respuesta automática ni gasta su límite de 24 horas;
  - un botón desconocido se trata como un mensaje cualquiera
- [ ] 4.4 Agregar `button <wamid>` a `whatsapp_simulate`. Verificar en local, con el worker y el emisor simulado: enviar una invitación, simular el toque y ver al cliente suscrito y la confirmación enviada

## 5. Interfaz

Usar `ui-ux-pro-max` y `modern-web-guidance`, según la decisión 10.

- [ ] 5.1 Agregar la casilla y su ayuda a la ficha del cliente, y el filtro a la lista. Verificar con pruebas de Vitest de los tres estados, de que el campo viaja solo si cambió y de que el filtro queda en la URL
- [ ] 5.2 Crear el componente común del envío: mensaje, filtros, destinatarios, confirmación y envíos anteriores. Verificar con pruebas de:
  - el conteo en el botón, en el diálogo y en la región de estado;
  - el envío deshabilitado mientras cambian los filtros;
  - cancelar no envía;
  - el aviso cuando alguien quedó fuera, el 409 y el error de red;
  - los fallidos con nombre y motivo
- [ ] 5.3 Agregar las dos rutas y sus entradas: el enlace tras registrar un cargamento, el de cada cargamento en Movimientos y la acción en Clientes. Verificar con pruebas que un cargamento anulado no ofrece enviar y que el registro funciona igual sin avisar
- [ ] 5.4 Verificar en el navegador con Playwright, a 375 px y en escritorio, los flujos completos con el emisor simulado: registrar un cargamento y avisar, invitar, suscribirse y darse de baja con `whatsapp_simulate`, y ver el resultado con fallos. Sin errores de consola, sin desplazamiento horizontal y usable solo con el teclado

## 6. Documentación y cierre

- [ ] 6.1 Actualizar el README con las dos plantillas, el consentimiento, la simulación de botones y la prueba de humo. Verificar siguiendo sus pasos en local
- [ ] 6.2 Ejecutar todas las pruebas de backend y frontend, el linter, la compilación y `scripts/validate-openspec.sh`. Verificar que todo pase, también en la CI de la rama
- [ ] 6.3 Integrar la rama en `develop` con `merge --no-ff`. Verificar que la CI de `develop` pase

## Workflow follow-up

- Release a `main` y publicación, cuando el usuario lo pida.
- Prueba de humo en producción con un cliente de prueba cuyo celular sea del usuario: invitación, suscripción, aviso de cargamento, baja y comparación de los textos con la vista previa.
- Archivar el change en `develop`.
