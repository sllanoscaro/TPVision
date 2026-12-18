# user-auth Specification

## Purpose

Permite que solo las personas autorizadas del negocio accedan al sistema, identificándose con su cuenta de Google y sin contraseñas propias.

## Requirements

### Requirement: Inicio de sesión con Google
El sistema SHALL permitir iniciar sesión únicamente mediante una cuenta de Google. El sistema MUST NOT ofrecer registro ni inicio de sesión con contraseña propia.

#### Scenario: Ingreso con una cuenta autorizada
- **WHEN** una persona elige "Continuar con Google" y completa la autorización con un correo autorizado
- **THEN** el sistema inicia la sesión y muestra la pantalla de inicio

#### Scenario: Autorización cancelada o fallida
- **WHEN** la persona cancela la autorización en Google o esta falla
- **THEN** el sistema vuelve a la pantalla de ingreso, informa que no se inició la sesión y permite reintentar

### Requirement: Acceso restringido a correos autorizados
El sistema SHALL conceder acceso solo a cuentas cuyo correo esté verificado por Google y figure en la lista de correos autorizados de la configuración, sin distinguir mayúsculas de minúsculas.

#### Scenario: Cuenta no autorizada
- **WHEN** una persona completa la autorización con un correo que no está en la lista
- **THEN** el sistema no inicia la sesión, no crea una cuenta de usuario e informa que esa cuenta no tiene acceso

#### Scenario: Lista de autorizados vacía
- **WHEN** no hay ningún correo configurado y alguien intenta ingresar
- **THEN** el sistema rechaza el acceso

#### Scenario: Correo retirado de la lista
- **WHEN** un correo se elimina de la lista y se reinicia el sistema
- **THEN** esa cuenta pierde el acceso, incluso si tenía una sesión abierta

### Requirement: Protección de recursos
El sistema MUST impedir el acceso a las pantallas y a los datos del negocio a quien no tenga una sesión válida.

#### Scenario: Pantalla interna sin sesión
- **WHEN** alguien sin sesión abre la dirección de una pantalla interna
- **THEN** el sistema muestra la pantalla de ingreso

#### Scenario: Solicitud de datos sin sesión
- **WHEN** se solicita un recurso de datos del negocio sin una sesión válida
- **THEN** el sistema rechaza la solicitud sin entregar datos

### Requirement: Persistencia y cierre de sesión
El sistema SHALL mantener la sesión al recargar la página y SHALL permitir cerrarla desde cualquier pantalla interna.

#### Scenario: Recarga con sesión activa
- **WHEN** la persona autenticada recarga la página
- **THEN** sigue en la aplicación sin volver a ingresar

#### Scenario: Cierre de sesión
- **WHEN** la persona elige "Cerrar sesión"
- **THEN** el sistema termina la sesión y muestra la pantalla de ingreso

#### Scenario: Sesión expirada
- **WHEN** la sesión expira y la persona intenta usar una pantalla interna
- **THEN** el sistema muestra la pantalla de ingreso
