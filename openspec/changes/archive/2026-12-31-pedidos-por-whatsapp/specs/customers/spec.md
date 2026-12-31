# Spec Delta

## ADDED Requirements

### Requirement: Clientes registrados por WhatsApp por revisar
El sistema SHALL marcar "Por revisar" a cada cliente que se registró desde WhatsApp, en la lista y en su ficha. La marca SHALL quitarse solo cuando el administrador indique que revisó los datos. Guardar otros cambios MUST NOT quitarla. La marca MUST NOT impedir confirmar pedidos del cliente.

#### Scenario: Cliente nuevo desde WhatsApp
- **WHEN** un cliente se registra al hacer su primer pedido por WhatsApp
- **THEN** aparece en la lista de clientes como activo, por revisar y con ubicación pendiente

#### Scenario: Marcar como revisado
- **WHEN** el administrador revisa la ficha y la marca como revisada
- **THEN** la marca desaparece de la ficha y de la lista

#### Scenario: Corregir la dirección
- **WHEN** el administrador corrige y ubica la dirección de un cliente por revisar, sin marcarlo como revisado
- **THEN** el cliente queda ubicado y sigue por revisar

#### Scenario: Cliente registrado por el administrador
- **WHEN** el administrador registra un cliente
- **THEN** el cliente no queda por revisar

### Requirement: Filtrar los clientes por revisar
La lista de clientes SHALL permitir mostrar solo los clientes por revisar, en combinación con la búsqueda y los demás filtros.

#### Scenario: Ver los pendientes de revisión
- **WHEN** el administrador activa el filtro de clientes por revisar
- **THEN** la lista muestra solo esos clientes y cuántos son
