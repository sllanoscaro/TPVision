# Spec Delta

## ADDED Requirements

### Requirement: Ubicación de la dirección habitual
Al registrar un cliente o cambiar su dirección o comuna, el sistema SHALL ubicar la dirección habitual con previsualización y confirmación. El cliente SHALL guardar la ubicación confirmada, o quedar con ubicación pendiente si no se pudo ubicar. Cambiar otros datos del cliente MUST NOT pedir una nueva ubicación.

#### Scenario: Registro con dirección ubicada
- **WHEN** el administrador registra un cliente, previsualiza su dirección y confirma la ubicación
- **THEN** el sistema guarda el cliente con su ubicación

#### Scenario: Cambio de dirección
- **WHEN** el administrador cambia la dirección habitual de un cliente
- **THEN** el sistema pide previsualizar y confirmar la nueva ubicación antes de guardar

#### Scenario: Cambio de celular
- **WHEN** el administrador cambia solo el celular de un cliente
- **THEN** el sistema guarda el cambio y conserva la ubicación que tenía

### Requirement: Clientes con ubicación pendiente
El sistema SHALL marcar con "Ubicación pendiente" a los clientes sin ubicación en la lista y en su ficha, y SHALL permitir filtrar la lista para ver solo esos clientes. Los clientes registrados antes de existir la ubicación SHALL ubicarse una vez de forma automática, y los que no se logren ubicar MUST quedar con ubicación pendiente.

#### Scenario: Revisión de clientes sin ubicar
- **WHEN** el administrador filtra la lista por ubicación pendiente
- **THEN** el sistema muestra solo los clientes sin ubicación, con el acceso para corregir su dirección

#### Scenario: Clientes existentes
- **WHEN** se habilita la ubicación de direcciones y hay clientes registrados sin ubicación
- **THEN** el sistema los ubica y deja con ubicación pendiente a los que Google no encontró en su comuna

### Requirement: Ver la dirección del cliente en Google Maps
La ficha de un cliente ubicado SHALL ofrecer el enlace "Ver en Google Maps" a su dirección habitual.

#### Scenario: Ver la casa del cliente
- **WHEN** el administrador abre la ficha de un cliente ubicado y toca "Ver en Google Maps"
- **THEN** se abre Google Maps en la ubicación de su dirección habitual
