# deployment Specification

## Purpose

Define cómo opera TPVision en producción: acceso público solo por HTTPS en un dominio propio, servicios que se recuperan solos, datos persistentes con respaldos diarios restaurables, y un entorno de producción separado del de desarrollo.

## Requirements

### Requirement: Acceso solo por HTTPS en el dominio de producción
La aplicación de producción SHALL responder en su dominio con un certificado TLS válido, emitido por una autoridad reconocida por los navegadores. Toda solicitud por HTTP MUST redirigirse a la misma ruta por HTTPS.

#### Scenario: Ingreso por HTTPS
- **WHEN** alguien abre `https://<dominio>/` en un navegador actual
- **THEN** la aplicación carga sin advertencias de certificado

#### Scenario: Ingreso por HTTP
- **WHEN** alguien abre `http://<dominio>/<ruta>`
- **THEN** recibe una redirección permanente a `https://<dominio>/<ruta>`

### Requirement: Renovación automática del certificado
El certificado del dominio SHALL renovarse automáticamente antes de vencer, sin intervención manual ni interrupción del servicio.

#### Scenario: Certificado próximo a vencer
- **WHEN** faltan menos de 30 días para que venza el certificado
- **THEN** el sistema obtiene uno nuevo y lo usa sin reiniciar la aplicación a mano

### Requirement: Un único origen público
La aplicación, su API, el inicio de sesión con Google y los webhooks de servicios externos SHALL atenderse en el mismo dominio por HTTPS, bajo rutas distintas.

#### Scenario: Inicio de sesión con Google en producción
- **WHEN** una persona autorizada elige "Continuar con Google" en el dominio de producción
- **THEN** Google la devuelve a una dirección de ese mismo dominio y la sesión se inicia

#### Scenario: Recarga en una pantalla interna
- **WHEN** alguien con sesión recarga el navegador en una ruta interna de la aplicación, por ejemplo la de pedidos
- **THEN** la aplicación carga esa pantalla en vez de un error 404

### Requirement: Servicios internos no expuestos
Desde Internet SHALL ser accesibles solo los puertos 80 y 443 del proxy, además del acceso administrativo al servidor. La base de datos y el servidor de aplicaciones MUST NOT aceptar conexiones directas desde fuera del servidor.

#### Scenario: Conexión directa a la base de datos
- **WHEN** alguien intenta conectarse desde Internet al puerto de PostgreSQL del servidor
- **THEN** la conexión es rechazada o no recibe respuesta

#### Scenario: Conexión directa al servidor de aplicaciones
- **WHEN** alguien intenta conectarse desde Internet al puerto interno del backend
- **THEN** la conexión es rechazada o no recibe respuesta

### Requirement: Configuración de producción segura
En producción el modo de depuración SHALL estar desactivado. La aplicación MUST aceptar solo solicitudes dirigidas a su dominio y MUST enviar las cookies de sesión y CSRF solo por HTTPS. Los errores MUST NOT mostrar detalles internos a quien navega, y SHALL quedar registrados en los logs del servidor.

#### Scenario: Error interno en producción
- **WHEN** una solicitud provoca un error no controlado en el backend
- **THEN** quien navega recibe una respuesta de error genérica sin trazas ni configuración, y el error queda registrado en los logs

#### Scenario: Solicitud a otro nombre de host
- **WHEN** llega una solicitud con un encabezado Host distinto del dominio de producción
- **THEN** la aplicación la rechaza sin procesarla

#### Scenario: Cookies de sesión
- **WHEN** una persona inicia sesión en producción
- **THEN** las cookies de sesión y CSRF se emiten con el atributo Secure

### Requirement: Secretos fuera del repositorio
Los secretos de producción SHALL guardarse solo en el servidor, en un archivo de entorno fuera de git. La aplicación MUST negarse a arrancar en producción si falta un secreto obligatorio, como la clave secreta de Django o la clave de la base de datos.

#### Scenario: Falta la clave secreta
- **WHEN** se arranca el backend de producción sin la clave secreta de Django configurada
- **THEN** el backend no arranca y el log indica qué variable falta, sin mostrar valores de otros secretos

#### Scenario: Repositorio sin secretos
- **WHEN** se revisa el repositorio
- **THEN** no contiene el archivo de entorno de producción ni valores de secretos, solo los nombres de las variables

### Requirement: Arranque automático de los servicios
Los servicios de producción SHALL volver a quedar disponibles solos tras un reinicio del servidor o la caída de cualquiera de sus contenedores.

#### Scenario: Reinicio del servidor
- **WHEN** el servidor se reinicia
- **THEN** la aplicación vuelve a responder por HTTPS sin intervención manual

#### Scenario: Caída de un contenedor
- **WHEN** el proceso de uno de los servicios termina inesperadamente
- **THEN** el servicio se vuelve a levantar solo

### Requirement: Persistencia de los datos
Los datos de la base de producción SHALL conservarse tras reinicios del servidor, reconstrucciones de contenedores y publicaciones de nuevas versiones.

#### Scenario: Publicación de una versión
- **WHEN** se publica una nueva versión de la aplicación
- **THEN** los productos, clientes, pedidos e inventario registrados antes siguen disponibles

### Requirement: Base de producción inicial vacía
La base de producción SHALL comenzar sin datos de negocio. Los datos de prueba del entorno local MUST NOT migrarse a producción.

#### Scenario: Primer despliegue
- **WHEN** la aplicación se despliega por primera vez y un usuario autorizado ingresa
- **THEN** no hay productos, clientes, pedidos ni movimientos de inventario registrados

### Requirement: Respaldos diarios de la base de datos
El sistema SHALL generar automáticamente un respaldo completo de la base de producción cada día, guardado fuera del contenedor de la base de datos. SHALL conservar los respaldos de los últimos 14 días y eliminar los más antiguos.

#### Scenario: Respaldo diario
- **WHEN** pasa un día desde el último respaldo
- **THEN** existe un nuevo archivo de respaldo con la fecha en su nombre

#### Scenario: Retención
- **WHEN** existe un respaldo con más de 14 días de antigüedad
- **THEN** el sistema lo elimina en la siguiente ejecución de respaldos

#### Scenario: Falla de un respaldo
- **WHEN** la generación de un respaldo falla
- **THEN** el sistema no borra respaldos anteriores y la falla queda registrada en los logs

### Requirement: Restauración documentada y probada
SHALL existir un procedimiento documentado para restaurar la base de producción desde un respaldo, y ese procedimiento MUST probarse al menos una vez antes de dar el despliegue por terminado.

#### Scenario: Restauración de un respaldo
- **WHEN** se sigue el procedimiento con un respaldo existente
- **THEN** la base queda con los datos que tenía al momento del respaldo y la aplicación funciona con ellos

### Requirement: Publicación de versiones
SHALL existir un procedimiento documentado para publicar en producción una versión de la rama `main`, la única que llega a producción: obtener el código, reconstruir los servicios, aplicar las migraciones y comprobar que los servicios quedan sanos.

#### Scenario: Publicación exitosa
- **WHEN** se sigue el procedimiento con una versión que incluye migraciones
- **THEN** las migraciones quedan aplicadas, la aplicación responde por HTTPS y los servicios figuran sanos

#### Scenario: Servicio que no queda sano
- **WHEN** después de publicar un servicio no supera su comprobación de salud
- **THEN** el procedimiento lo informa y documenta cómo volver a la versión anterior

### Requirement: Entorno local sin cambios
El entorno local de desarrollo SHALL seguir funcionando como antes, con recarga automática y acceso opcional por Tailscale, sin depender de la configuración de producción.

#### Scenario: Desarrollo local
- **WHEN** se levanta el entorno local con su configuración habitual
- **THEN** la aplicación funciona en `http://localhost:5173` con recarga automática, igual que antes del change
