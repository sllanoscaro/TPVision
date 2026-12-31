# Spec Delta

## ADDED Requirements

### Requirement: Ofrecer el aviso de un cargamento
Al registrar un cargamento, la sección Inventario SHALL ofrecer avisar a los clientes, sin enviar nada por sí sola. La misma opción SHALL estar disponible después en la lista de movimientos para cada cargamento que no esté anulado. El registro del cargamento MUST NOT depender del aviso.

#### Scenario: Cargamento recién registrado
- **WHEN** el administrador registra un cargamento
- **THEN** el sistema confirma el registro y ofrece avisar a los clientes

#### Scenario: Seguir sin avisar
- **WHEN** el administrador registra un cargamento y no elige avisar
- **THEN** el cargamento queda registrado, ningún cliente recibe un aviso y la opción sigue disponible en la lista de movimientos

#### Scenario: Cargamento anulado
- **WHEN** un cargamento está anulado
- **THEN** el sistema no permite enviar avisos de ese cargamento, pero muestra el resultado de los que ya se enviaron
