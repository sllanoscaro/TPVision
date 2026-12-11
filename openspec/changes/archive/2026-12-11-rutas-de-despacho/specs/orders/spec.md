# Spec Delta

## MODIFIED Requirements

### Requirement: Dirección de entrega del pedido
Al crear un pedido, el sistema SHALL copiar en él la dirección, la comuna y la ubicación habituales del cliente, o dejarlo con ubicación pendiente si el cliente no la tiene. El administrador SHALL poder cambiar la dirección y la comuna solo para ese pedido, ubicándolas con previsualización y confirmación. La comuna del pedido MUST ser Temuco o Padre Las Casas.

#### Scenario: Entrega en otra dirección
- **WHEN** el administrador cambia la dirección de un pedido a la casa de un familiar del cliente y confirma la ubicación
- **THEN** el pedido guarda la dirección y la ubicación nuevas, y el cliente conserva su dirección habitual

#### Scenario: Pedido de un cliente ubicado
- **WHEN** el administrador crea un pedido para un cliente con ubicación
- **THEN** el pedido copia la dirección, la comuna y la ubicación del cliente sin consultar de nuevo a Google

#### Scenario: Pedido de un cliente con ubicación pendiente
- **WHEN** el administrador crea un pedido para un cliente con ubicación pendiente
- **THEN** el pedido queda con ubicación pendiente y el sistema avisa que no podrá entrar en una ruta hasta corregirla

## ADDED Requirements

### Requirement: Corregir también la dirección del cliente
Al confirmar una nueva dirección en un pedido, el sistema SHALL ofrecer la opción "Actualizar también la dirección habitual del cliente", desmarcada por defecto. Si el administrador la marca, el cliente SHALL guardar la misma dirección, comuna y ubicación. Los demás pedidos MUST conservar la suya.

#### Scenario: Pin mal ubicado en la dirección habitual
- **WHEN** el administrador corrige en un pedido una dirección que Google había ubicado mal, marca la opción y confirma
- **THEN** el pedido y el cliente quedan con la dirección corregida, y los pedidos siguientes del cliente la copian

#### Scenario: Entrega puntual en otra dirección
- **WHEN** el administrador cambia la dirección de un pedido y deja la opción desmarcada
- **THEN** solo el pedido cambia y el cliente conserva su dirección habitual

### Requirement: Ver la dirección del pedido en Google Maps
El detalle de un pedido ubicado SHALL ofrecer el enlace "Ver en Google Maps" a su dirección de entrega. Si el pedido tiene ubicación pendiente, el detalle SHALL indicarlo y ofrecer corregir la dirección mientras el estado lo permita.

#### Scenario: Revisar la ubicación antes de salir
- **WHEN** el administrador abre el detalle de un pedido ubicado y toca "Ver en Google Maps"
- **THEN** se abre Google Maps en la ubicación de la dirección de entrega

#### Scenario: Pedido sin ubicación
- **WHEN** el administrador abre el detalle de un pedido Confirmado con ubicación pendiente
- **THEN** el detalle indica que la ubicación está pendiente y ofrece corregir la dirección
