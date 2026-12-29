# Spec Delta

## ADDED Requirements

### Requirement: Consentimiento para avisos de cargamento
Cada cliente SHALL tener un dato que indique si acepta avisos de cargamento: sin respuesta, acepta o no acepta. Un cliente nuevo o ya existente parte sin respuesta, y solo quien acepta recibe esos avisos. El sistema SHALL guardar la fecha, la hora y el medio de cada cambio, y conservar los cambios anteriores. Este dato MUST NOT afectar a los avisos de pedidos.

#### Scenario: Cliente nuevo
- **WHEN** el administrador registra un cliente sin marcar que acepta avisos de cargamento
- **THEN** el cliente queda sin respuesta y no recibe avisos de cargamento

#### Scenario: Baja con pedidos en curso
- **WHEN** un cliente que no acepta avisos de cargamento tiene un pedido que pasa a En reparto
- **THEN** el cliente recibe el aviso de su pedido

#### Scenario: Prueba del consentimiento anterior
- **WHEN** un cliente aceptó los avisos desde WhatsApp y semanas después se da de baja
- **THEN** el sistema conserva la fecha y el medio de la aceptación y también los de la baja

### Requirement: Consentimiento en la ficha del cliente
La ficha del cliente SHALL mostrar si acepta avisos de cargamento, desde cuándo y por qué medio, y permitir que el administrador lo cambie al registrar o editar. Guardar la ficha sin tocar ese dato MUST NOT modificarlo, aunque haya cambiado desde que se abrió.

#### Scenario: El cliente acepta por teléfono
- **WHEN** el administrador marca en la ficha que el cliente acepta avisos de cargamento y guarda
- **THEN** el cliente queda suscrito, con la fecha y hora del cambio y la ficha como medio

#### Scenario: Cliente que se dio de baja
- **WHEN** el administrador abre la ficha de un cliente que se dio de baja desde WhatsApp
- **THEN** ve la fecha y el medio de la baja, y la indicación de volver a suscribirlo solo si el cliente lo pidió

#### Scenario: Baja mientras la ficha está abierta
- **WHEN** el administrador abre la ficha de un cliente suscrito, el cliente se da de baja desde WhatsApp y el administrador guarda solo un cambio de dirección
- **THEN** se guarda la dirección y el cliente sigue dado de baja

### Requirement: Clientes que aceptan avisos de cargamento
La lista de clientes SHALL permitir mostrar solo los clientes que aceptan avisos de cargamento, en combinación con la búsqueda y los demás filtros.

#### Scenario: Filtrar los suscritos
- **WHEN** el administrador activa el filtro de clientes que aceptan avisos de cargamento
- **THEN** la lista muestra solo esos clientes y cuántos son
