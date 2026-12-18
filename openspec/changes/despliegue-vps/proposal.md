# Proposal

## Why

TPVision corre solo en el PC del equipo y se publica únicamente dentro de la red privada de Tailscale. Si el PC se apaga, el administrador pierde el acceso. Además, la integración con WhatsApp (REQ-04) necesita que Meta pueda llamar a un webhook público por HTTPS, con un certificado válido y disponible a toda hora.

Por eso este change va primero: los changes `avisos-de-pedidos-whatsapp`, `avisos-de-cargamento-whatsapp` y `pedidos-por-whatsapp` dependen de él.

## What Changes

- **Entorno de producción en una VPS.** La aplicación corre con Docker Compose en un servidor propio, separado del entorno local de desarrollo:
  - el frontend se sirve ya compilado, no con el servidor de desarrollo de Vite;
  - el backend corre en un servidor de aplicaciones de producción, con `DEBUG` desactivado;
  - PostgreSQL corre en un volumen persistente.
- **HTTPS con dominio propio.** La aplicación responde en un dominio con certificado válido que se renueva solo. HTTP redirige a HTTPS. El mismo dominio sirve la API, el inicio de sesión con Google y, más adelante, el webhook de WhatsApp.
- **Arranque automático.** Los servicios vuelven a levantarse solos tras un reinicio de la VPS o una caída de un contenedor.
- **Respaldos de la base de datos.** Se hacen automáticamente cada día y se guardan fuera del contenedor, con una retención definida y un procedimiento de restauración documentado y probado.
- **Secretos de producción.** Se guardan en un `.env` de la VPS, fuera de git, con las mismas variables que el entorno local más las de producción, como el dominio y los orígenes permitidos.
- **Publicación de versiones.** Hay un procedimiento documentado para actualizar la VPS con una versión de `main`, la rama de producción: obtener el código, reconstruir, migrar y comprobar que los servicios queden sanos.
- **El entorno local no cambia.** `compose.yaml`, la recarga automática y el acceso opcional por Tailscale siguen igual para desarrollar.

Datos de partida: la base de producción parte vacía. Los productos, los clientes y el historial de ventas se cargan ahí. Los datos de prueba del PC no se migran.

Fuera de alcance:

- Integración continua o despliegue automático desde GitHub.
- Varios servidores, balanceo de carga o alta disponibilidad.
- Monitoreo con alertas externas.

## Capabilities

### New Capabilities
- `deployment`: operación de la aplicación en producción: acceso público solo por HTTPS en un dominio propio, arranque automático de los servicios, respaldos diarios de la base de datos con restauración probada, y separación entre el entorno local y el de producción.

### Modified Capabilities

Ninguna.

- `user-auth` no cambia: el inicio de sesión con Google y la lista de correos permitidos funcionan igual. Solo se registra la nueva dirección de redirección en Google Cloud, que es configuración.
- `app-shell` no cambia: la aplicación se ve y navega igual.

## Impact

- **Infraestructura:**
  - un `compose` de producción con frontend compilado, backend de producción, base de datos y un proxy con HTTPS;
  - respaldos programados.
- **Backend:**
  - ajustes de `config/settings.py` para producción, leídos desde variables de entorno: hosts y orígenes permitidos, cookies seguras, archivos estáticos y registro de errores;
  - ninguna regla de negocio cambia.
- **Frontend:** un build de producción servido como archivos estáticos.
- **Configuración externa, a cargo del usuario:**
  - contratar la VPS y un dominio, y apuntar el DNS;
  - agregar la nueva URL de redirección en las credenciales de Google;
  - revisar la restricción de la key de Google Maps.
- **Por definir en el diseño:** proveedor y tamaño de la VPS, dominio, proxy con HTTPS, servidor de aplicaciones, destino y retención de los respaldos.
- **Documentación:** README con el despliegue, la publicación de versiones y la restauración de respaldos.
