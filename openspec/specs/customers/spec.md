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
