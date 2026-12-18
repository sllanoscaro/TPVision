# app-shell Specification

## Purpose

Define la estructura común de la aplicación, con navegación entre secciones utilizable tanto en escritorio como en teléfono y mensajes en español.

## Requirements

### Requirement: Navegación entre secciones
El sistema SHALL ofrecer a la persona autenticada navegación a Inicio, Pedidos, Clientes, Inventario, Rutas y Proyección, indicando la sección actual. Cada sección SHALL tener su propia dirección.

#### Scenario: Cambio de sección
- **WHEN** la persona elige una sección en la navegación
- **THEN** el sistema muestra esa sección, la marca como actual y actualiza la dirección del navegador

#### Scenario: Sección aún no disponible
- **WHEN** la persona abre una sección que todavía no está implementada
- **THEN** el sistema indica que estará disponible próximamente

#### Scenario: Dirección inexistente
- **WHEN** se abre una dirección que no corresponde a ninguna pantalla
- **THEN** el sistema informa que la página no existe y ofrece volver a Inicio

### Requirement: Diseño adaptable
El sistema MUST ser utilizable desde 360 píxeles de ancho hasta pantallas de escritorio, sin desplazamiento horizontal de la página.

#### Scenario: Uso en teléfono
- **WHEN** la aplicación se abre en una pantalla angosta
- **THEN** la navegación aparece en la parte inferior, con icono y texto, para Inicio, Pedidos, Clientes, Inventario y Rutas, y no tapa el contenido

#### Scenario: Proyección en teléfono
- **WHEN** la persona usa una pantalla angosta y quiere ver la proyección
- **THEN** puede abrirla desde Inicio

#### Scenario: Uso en escritorio
- **WHEN** la aplicación se abre en una pantalla ancha
- **THEN** la navegación aparece en una barra superior con todas las secciones

### Requirement: Accesibilidad básica
El sistema SHALL poder operarse con teclado, con foco visible y con nombres accesibles en los controles.

#### Scenario: Navegación con teclado
- **WHEN** la persona recorre la aplicación con la tecla Tab
- **THEN** cada control recibe un foco visible en un orden coherente con la pantalla

### Requirement: Estados de carga y error
El sistema SHALL mostrar en español un estado de carga mientras consulta la sesión y un mensaje de error con opción de reintentar cuando el servidor no responda.

#### Scenario: Servidor no disponible
- **WHEN** la aplicación no logra comunicarse con el servidor
- **THEN** muestra que no pudo conectarse y un botón para reintentar, en lugar de una pantalla en blanco
