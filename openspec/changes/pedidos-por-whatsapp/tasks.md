# Tasks

Los grupos 1 a 7 son la primera versión, con WhatsApp Flows, integrada en `develop` y apagada. Los grupos 8 a 11 cambian el formulario por una página web, porque el usuario no pudo verificar el negocio en Meta (30 de diciembre de 2026). La tarea 1.4, crear los borradores en el Builder de Meta, se eliminó.

## 1. Preparación

- [x] 1.1 Acordar con el usuario la verificación del negocio en Meta. Verificar que el estado quede anotado en el diseño. El usuario la dejó para después (29 de diciembre de 2026) y no bloquea los grupos 2 a 7
- [x] 1.2 Crear la rama `claude/project-thread-h9j5p8` desde `develop`. Verificar con `git branch --show-current`
- [x] 1.3 Implementar `whatsapp/order_flows.py` y `manage.py whatsapp_flows` con los dos formularios (decisiones 2 y 3). Verificar con pruebas de que los archivos generados coinciden con el código, y de los límites de Meta: 50 componentes por pantalla, etiquetas de 20 caracteres y títulos de opción de 30

## 2. Pedidos y clientes

- [x] 2.1 Agregar a `Order` los campos de la decisión 6 y los dos tipos de evento, con su migración. Verificar con `makemigrations --check` y pruebas de los valores de los pedidos existentes y de que `create_order` guarda el origen
- [x] 2.2 Subir `version` en `update_order`, y agregar en `orders.services` la aceptación y la corrección del cliente. Verificar con pruebas de:
  - cada campo que sube la versión, y la ubicación o un guardado sin cambios, que no la suben;
  - aceptar la versión vigente, repetirla y aceptar una anterior;
  - corregir en Pendiente y en otros estados, con el precio de las líneas existentes conservado;
  - una edición del administrador y una aceptación simultáneas, con dos conexiones
- [x] 2.3 Exponer origen y aceptación en la API de pedidos, y el filtro `source=whatsapp`. Verificar con pruebas de API, también del filtro combinado y de que el origen no se puede editar
- [x] 2.4 Agregar `needs_review` y el medio `WHATSAPP_FORM` a `customers`, y el filtro `review=pending` (decisión 11). Verificar con pruebas de que guardar la ficha conserva la marca, de que la API la quita y no la vuelve a poner, y de la búsqueda con el filtro

## 3. Mensajes interactivos

- [x] 3.1 Agregar los tipos nuevos y el campo `interactive` de `OutgoingMessage`, `InboundMessage.data` y el modelo `OrderForm`, con sus restricciones y migración (decisiones 4 y 8). Verificar con pruebas que la base rechaza combinaciones inválidas
- [x] 3.2 Agregar `send_interactive` a los dos emisores y extender `deliver`, con la respuesta de texto si Meta rechaza el formulario. Verificar con pruebas del cuerpo exacto para Meta, del orden con los avisos del mismo pedido, de los reintentos y de que la respuesta de reemplazo sale una sola vez
- [x] 3.3 Agregar las variables de la decisión 10. Verificar con pruebas de `cloud` sin identificadores, `cloud` completo y `fake`, y documentarlas en el README, `.env.example` y `.env.prod.example`

## 4. Pedido desde el formulario

- [x] 4.1 Construir los datos del formulario nuevo y del de corrección (decisiones 3 y 4). Verificar con pruebas de más de 10 productos, productos desactivados, una franja distinta de las cuatro, una fecha pasada y el cambio de día en hora de Chile
- [x] 4.2 Agregar el formulario a la respuesta automática y la excepción del aviso de cargamento (decisión 9). Verificar con pruebas de cliente activo, desactivado, número nuevo y extranjero, sin productos, sin contacto configurado, y del límite de 24 horas antes y después de un aviso
- [x] 4.3 Procesar la respuesta del formulario en `whatsapp/ordering.py` (decisión 5) y encolar el resumen. Verificar con pruebas de:
  - cliente registrado, cliente nuevo con y sin avisos, y celular registrado entretanto;
  - evento repetido, formulario usado, vencido, de otro número y con token desconocido;
  - sin bolsas, cantidades no enteras o mayores que 999, fecha fuera de rango y producto desactivado;
  - el cuarto pedido pendiente;
  - un precio que cambió, con el resumen y el pedido con el mismo total
- [x] 4.4 Implementar el texto del resumen (decisión 8). Verificar con pruebas de uno y varios productos, con ajuste, y de un pedido que supera los 1.024 caracteres

## 5. Aceptación y corrección

- [x] 5.1 Procesar los botones del resumen (decisión 7). Verificar con pruebas de cada celda de la tabla, del toque repetido, de otro celular y de que no gastan el límite de la respuesta automática
- [x] 5.2 Procesar el formulario de corrección. Verificar con pruebas de cambio de bolsas, producto agregado y quitado, envío sin cambios, y pedido modificado, confirmado o cancelado entretanto
- [x] 5.3 Agregar `form` y `tap` a `whatsapp_simulate` y documentarlos en el README. Verificar en local, con el worker y el emisor simulado: pedido de un cliente nuevo, corrección y aceptación

## 6. Interfaz

Usar `ui-ux-pro-max` y `modern-web-guidance`, según la decisión 12.

- [x] 6.1 Agregar a la lista de pedidos el origen, la aceptación y el filtro. Verificar con pruebas de Vitest de los tres estados de aceptación, de que no aparecen en pedidos del administrador ni desde En reparto, y del filtro en la URL
- [x] 6.2 Agregar al detalle el origen, la aceptación, la advertencia al confirmar, los eventos nuevos y los resúmenes en Avisos de WhatsApp. Verificar con pruebas de cada texto y de que se puede confirmar igual
- [x] 6.3 Agregar a clientes la etiqueta, el filtro y el botón "Marcar como revisado". Verificar con pruebas, incluido el error de red
- [x] 6.4 Agregar el endpoint del contador y mostrarlo en ambas barras del menú. Verificar con pruebas de API, también sin sesión, y de Vitest: sin pedidos, uno, varios, más de 99, actualización al confirmar y al volver a la pestaña, y error de red
- [x] 6.5 Verificar en el navegador con Playwright, a 375 px y en escritorio: un pedido simulado de un cliente nuevo, su corrección, la aceptación, una edición posterior, la confirmación y la revisión del cliente. Sin errores de consola, sin desplazamiento horizontal y usable solo con el teclado

## 7. Cierre

- [x] 7.1 Completar el README con el flujo, la publicación de los formularios, el encendido y la prueba de humo. Verificar siguiendo los pasos locales
- [x] 7.2 Ejecutar todas las pruebas de backend y frontend, el linter, la compilación y `scripts/validate-openspec.sh`. Verificar que todo pase
- [x] 7.3 Integrar la rama en `develop` con `merge --no-ff`. Verificar que la CI de `develop` pase

## 8. Enlace y API pública

- [x] 8.1 Obtener el visto bueno del usuario a la página web en vez del formulario de Flows. Verificar que quede anotado en el diseño
- [x] 8.2 Cambiar `OrderForm` e `InboundMessage` según la decisión 4, con su migración. Verificar con `makemigrations --check` y aplicándola sobre la base local, que ya tiene formularios de prueba
- [x] 8.3 Enviar el enlace con un botón `cta_url` en la respuesta automática y en [Corregir], con el texto de reemplazo si Meta lo rechaza (decisiones 2, 8 y 9). Verificar con pruebas del cuerpo exacto para Meta, de la URL en local y en producción, y del límite de 24 horas antes y después de vencer el enlace
- [x] 8.4 Implementar `GET /api/order-form/` (decisión 5). Verificar con pruebas de cada situación de la tabla de la decisión 3, de los valores iniciales de una corrección y de que la respuesta no incluye nombre, celular ni dirección
- [x] 8.5 Implementar los dos `POST`, adaptando `whatsapp/ordering.py`. Verificar con pruebas de:
  - los casos de 4.3 y 5.2, ahora con el error en la respuesta y el enlace sin gastar;
  - dos envíos simultáneos del mismo enlace, con dos conexiones: un pedido y un resumen;
  - "Hacer otro pedido", con el mismo vencimiento;
  - que el token no da acceso a ninguna otra ruta de la API, y que la sesión del administrador no reemplaza al token

## 9. Página del formulario

Usar `ui-ux-pro-max` y `modern-web-guidance`, según la decisión 3.

- [x] 9.1 Crear la ruta pública `/pedir` con sus tres secciones y el total. Verificar con pruebas de Vitest de cliente registrado, cliente nuevo y corrección, y de que abre sin sesión y no muestra el menú
- [x] 9.2 Agregar los errores y las situaciones de la tabla. Verificar con pruebas de cada una, del foco en el resumen de errores, del botón mientras envía y de que un error de red conserva lo escrito
- [x] 9.3 Verificar en el navegador, a 375 px y en escritorio: pedido de un cliente nuevo, corrección, aceptación y confirmación del administrador (esta última desde el servidor, sin pasar por la interfaz). Sin errores de consola, sin desplazamiento horizontal y usable solo con el teclado

## 10. Limpieza y documentación

- [x] 10.1 Quitar el código, los archivos y las variables de Flows, y agregar `WHATSAPP_ORDERS_ENABLED` (decisión 10). Verificar con pruebas de `cloud` encendido y apagado y de `fake`, y con una búsqueda de `flow` en `backend/whatsapp`, el README y los `.env` de ejemplo
- [x] 10.2 Cambiar `form` en `whatsapp_simulate` y actualizar el README: flujo, encendido, simulación local y prueba de humo. Verificar siguiendo los pasos locales

## 11. Cierre de la adaptación

- [x] 11.1 Ejecutar todas las pruebas de backend y frontend, el linter, la compilación y `scripts/validate-openspec.sh`. Verificar que todo pase
- [ ] 11.2 Integrar la rama en `develop` con `merge --no-ff`. Verificar que la CI de `develop` pase

## Workflow follow-up

- Archivar antes `avisos-de-cargamento-whatsapp`, que modifica el mismo requisito de la respuesta automática.
- Release a `main` y publicación con los pedidos apagados, cuando el usuario lo pida.
- Encender `WHATSAPP_ORDERS_ENABLED` en el servidor y hacer la prueba de humo con el celular del usuario.
- Archivar el change en `develop`.
