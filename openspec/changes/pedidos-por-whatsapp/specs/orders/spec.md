# Spec Delta

## ADDED Requirements

### Requirement: Origen del pedido
Cada pedido SHALL guardar si lo registró el administrador o lo hizo el cliente desde WhatsApp. El origen MUST NOT cambiar al editar el pedido. Los pedidos anteriores a este dato SHALL figurar como registrados por el administrador.

#### Scenario: Pedido editado por el administrador
- **WHEN** el administrador edita un pedido hecho por WhatsApp
- **THEN** el pedido sigue figurando como hecho por WhatsApp

### Requirement: Aceptación del cliente a la vista
En los pedidos hechos por WhatsApp en Pendiente o Confirmado, la lista y el detalle SHALL indicar si el cliente aceptó el pedido vigente, si aceptó una versión anterior o si no lo ha aceptado. Al confirmar un pedido sin aceptación vigente, el sistema SHALL advertirlo, y MUST permitir confirmar igual.

#### Scenario: Pedido aceptado
- **WHEN** el administrador abre un pedido que el cliente aceptó y que no ha cambiado
- **THEN** ve que el cliente lo aceptó, con la fecha y hora

#### Scenario: Cambio posterior a la aceptación
- **WHEN** el administrador cambia la fecha de un pedido aceptado
- **THEN** la lista y el detalle indican que el cliente aceptó una versión anterior

#### Scenario: Confirmar sin aceptación
- **WHEN** el administrador confirma un pedido hecho por WhatsApp que el cliente no ha aceptado
- **THEN** el sistema se lo advierte antes de confirmar y le permite continuar

### Requirement: Contador de pedidos de WhatsApp pendientes
El menú SHALL mostrar junto a Pedidos cuántos pedidos hechos por WhatsApp están Pendientes, en pantallas anchas y angostas, y actualizarse sin recargar la página. Sin pedidos en ese estado MUST NOT mostrarse un número. El contador MUST tener un texto que explique qué cuenta para los lectores de pantalla.

#### Scenario: Llega un pedido
- **WHEN** un cliente hace un pedido por WhatsApp mientras el administrador tiene TPVision abierto
- **THEN** el contador aumenta en uno sin que recargue la página

#### Scenario: Pedido confirmado
- **WHEN** el administrador confirma el único pedido de WhatsApp Pendiente
- **THEN** el contador desaparece

#### Scenario: Pedido registrado por el administrador
- **WHEN** el administrador registra un pedido y queda Pendiente
- **THEN** el contador no cambia

#### Scenario: Acceso sin sesión
- **WHEN** alguien sin sesión consulta esa cantidad
- **THEN** el sistema rechaza la solicitud

## MODIFIED Requirements

### Requirement: Historial del pedido
El sistema SHALL registrar cada cambio de estado del pedido con el estado anterior, el nuevo y la fecha y hora, las bolsas agregadas durante el reparto, cada operación hecha con stock insuficiente, con las bolsas faltantes por producto, y las aceptaciones y correcciones del cliente desde WhatsApp. El historial MUST NOT poder modificarse ni eliminarse, y SHALL mostrarse en el detalle del pedido.

#### Scenario: Consulta del historial
- **WHEN** el administrador abre el detalle de un pedido que pasó por Pendiente, Confirmado y En reparto
- **THEN** el sistema muestra esos cambios en orden, con su fecha y hora

#### Scenario: Operación con stock insuficiente en el historial
- **WHEN** el administrador abre el detalle de un pedido que se confirmó igual con 8 bolsas faltantes de Pellet Sur 15 kg
- **THEN** el historial muestra, junto al paso a Confirmado, que se confirmó con 8 bolsas faltantes de Pellet Sur 15 kg

#### Scenario: Corrección del cliente en el historial
- **WHEN** el administrador abre el detalle de un pedido que el cliente corrigió de 10 a 15 bolsas y luego aceptó
- **THEN** el historial muestra la corrección, con lo que cambió, y la aceptación, cada una con su fecha y hora

### Requirement: Lista de pedidos
La sección Pedidos SHALL mostrar los pedidos con cliente, comuna, fecha y franja de entrega, cantidad de bolsas, monto total, estado y si está pagado, e identificar los hechos por WhatsApp. La lista SHALL poder filtrarse por estado, por rango de fechas de entrega, por producto y por los hechos por WhatsApp, y los filtros SHALL poder combinarse.

#### Scenario: Filtrar por estado
- **WHEN** el administrador filtra la lista por el estado Confirmado
- **THEN** el sistema muestra solo los pedidos confirmados

#### Scenario: Filtrar por fecha de entrega
- **WHEN** el administrador filtra por la fecha de entrega de mañana
- **THEN** el sistema muestra solo los pedidos con entrega en esa fecha

#### Scenario: Filtrar por producto
- **WHEN** el administrador filtra por Pellet Sur 15 kg y por los estados Confirmado y Reprogramado
- **THEN** el sistema muestra solo los pedidos en esos estados que tienen una línea de Pellet Sur 15 kg, con su monto total y su cantidad de bolsas completos

#### Scenario: Abrir Pedidos
- **WHEN** la persona autenticada abre la sección Pedidos
- **THEN** el sistema muestra la lista de pedidos y la opción de registrar uno nuevo, en lugar del aviso de sección disponible próximamente

#### Scenario: Filtrar los hechos por WhatsApp
- **WHEN** el administrador filtra por los hechos por WhatsApp y por el estado Pendiente
- **THEN** el sistema muestra solo los pedidos Pendientes que hicieron los clientes desde WhatsApp
