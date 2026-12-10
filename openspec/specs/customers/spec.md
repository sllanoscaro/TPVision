# customers Specification

## Purpose

Mantiene el registro de los clientes del negocio, identificados por su celular sin duplicados, con los datos de entrega habituales que se usan al registrar sus pedidos.

## Requirements

### Requirement: Registro de clientes
El sistema SHALL permitir registrar un cliente con nombre, celular, dirección y comuna, todos obligatorios. La comuna MUST ser Temuco o Padre Las Casas.

#### Scenario: Registro con datos completos
- **WHEN** el administrador registra un cliente con nombre, celular, dirección y comuna válidos
- **THEN** el sistema guarda el cliente y lo muestra en la lista de clientes como activo

#### Scenario: Falta un dato obligatorio
- **WHEN** el administrador intenta registrar un cliente sin nombre, celular, dirección o comuna
- **THEN** el sistema no lo guarda e indica en español qué dato falta

#### Scenario: Comuna fuera de cobertura
- **WHEN** se intenta registrar un cliente con una comuna distinta de Temuco o Padre Las Casas
- **THEN** el sistema rechaza el registro

### Requirement: Celular normalizado
El sistema SHALL aceptar celulares chilenos escritos con o sin `+56`, con o sin espacios, guiones o paréntesis, y SHALL guardarlos con el formato `+569XXXXXXXX`. El sistema MUST rechazar números que no correspondan a un celular chileno, incluidos los teléfonos fijos.

#### Scenario: Distintas formas de escribir el mismo número
- **WHEN** el administrador escribe "9 1234 5678", "912345678", "+56 9 1234-5678" o "56912345678"
- **THEN** el sistema guarda en todos los casos `+56912345678`

#### Scenario: Número que no es celular
- **WHEN** el administrador escribe un teléfono fijo, como "45 212 3456", o un número con una cantidad de dígitos incorrecta
- **THEN** el sistema no guarda el cliente e informa que el celular no es válido

### Requirement: Clientes sin duplicados
El sistema MUST impedir que dos clientes tengan el mismo celular, comparando siempre el número ya normalizado, y SHALL garantizarlo también ante solicitudes simultáneas.

#### Scenario: Celular ya registrado
- **WHEN** el administrador registra o edita un cliente con un celular que, normalizado, ya pertenece a otro cliente
- **THEN** el sistema no guarda los cambios, informa que ese celular ya está registrado e indica a qué cliente pertenece

#### Scenario: Celular de un cliente desactivado
- **WHEN** el celular ingresado pertenece a un cliente desactivado
- **THEN** el sistema también rechaza el duplicado y ofrece reactivar ese cliente

### Requirement: Horario habitual de entrega
El sistema SHALL permitir guardar en el cliente, de forma opcional, una franja horaria habitual para días laborales (lunes a viernes) y otra para fin de semana (sábado y domingo). Cada franja MUST tener una hora de inicio anterior a su hora de término.

#### Scenario: Cliente con horario habitual
- **WHEN** el administrador guarda para un cliente la franja de 18:00 a 21:00 en días laborales y deja vacío el fin de semana
- **THEN** el sistema guarda la franja de días laborales y deja el cliente sin horario habitual de fin de semana

#### Scenario: Franja inválida
- **WHEN** el administrador ingresa una franja cuya hora de inicio es igual o posterior a la de término
- **THEN** el sistema no la guarda e informa que la franja no es válida

### Requirement: Edición de clientes
El sistema SHALL permitir editar todos los datos de un cliente, respetando las mismas validaciones del registro. Editar un cliente MUST NOT cambiar la dirección, la comuna ni la franja horaria ya guardadas en sus pedidos.

#### Scenario: Cambio de dirección del cliente
- **WHEN** el administrador cambia la dirección habitual de un cliente que tiene pedidos
- **THEN** los pedidos nuevos usan la dirección nueva y los pedidos existentes conservan la que tenían

### Requirement: Eliminación y desactivación de clientes
El sistema SHALL permitir eliminar un cliente solo si no tiene pedidos. Un cliente con pedidos SHALL poder desactivarse y reactivarse. Un cliente desactivado MUST NOT ofrecerse al crear pedidos, pero sus pedidos y datos MUST conservarse.

#### Scenario: Eliminar un cliente sin pedidos
- **WHEN** el administrador elimina un cliente que no tiene pedidos
- **THEN** el sistema lo elimina

#### Scenario: Eliminar un cliente con pedidos
- **WHEN** el administrador intenta eliminar un cliente que tiene pedidos
- **THEN** el sistema no lo elimina y ofrece desactivarlo

#### Scenario: Cliente desactivado al crear un pedido
- **WHEN** el administrador crea un pedido
- **THEN** el sistema no ofrece los clientes desactivados

### Requirement: Búsqueda de clientes
El sistema SHALL mostrar la lista de clientes y permitir buscarlos por nombre, sin distinguir mayúsculas ni tildes, o por celular, escrito en cualquiera de los formatos aceptados. La lista SHALL permitir mostrar u ocultar los clientes desactivados.

#### Scenario: Búsqueda por nombre
- **WHEN** el administrador busca "jose" y existe la clienta "María José Pérez"
- **THEN** el sistema la muestra en los resultados

#### Scenario: Búsqueda por celular
- **WHEN** el administrador busca "9 1234 5678"
- **THEN** el sistema muestra el cliente cuyo celular es `+56912345678`

#### Scenario: Abrir Clientes
- **WHEN** la persona autenticada abre la sección Clientes
- **THEN** el sistema muestra la lista de clientes y la opción de registrar uno nuevo, en lugar del aviso de sección disponible próximamente

#### Scenario: Clientes desactivados ocultos
- **WHEN** el administrador abre la lista de clientes sin pedir ver los desactivados
- **THEN** el sistema muestra solo los clientes activos
