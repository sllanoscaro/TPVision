# address-location Specification

## Purpose

Ubica en el mapa las direcciones de entrega del negocio y permite al administrador confirmar que la ubicación es correcta, para que las rutas de despacho y los kilómetros se calculen sobre puntos reales.

## Requirements

### Requirement: Previsualización de una dirección
Al ubicar una dirección, el sistema SHALL buscarla junto con su comuna en Google Geocoding y mostrar al administrador la dirección tal como Google la interpretó y un enlace "Ver en Google Maps" a la ubicación encontrada. La ubicación MUST guardarse solo cuando el administrador la confirma.

#### Scenario: Dirección encontrada
- **WHEN** el administrador escribe "Av. Alemania 0671" en Temuco y pide previsualizar
- **THEN** el sistema muestra la dirección interpretada por Google, por ejemplo "Av. Alemania 0671, Temuco, Araucanía", el enlace "Ver en Google Maps" y las opciones de confirmar o volver a editar

#### Scenario: Volver a editar
- **WHEN** el administrador revisa la previsualización y elige volver a editar
- **THEN** el sistema no guarda la ubicación y conserva el texto escrito para corregirlo

#### Scenario: Confirmar la ubicación
- **WHEN** el administrador confirma la previsualización
- **THEN** el sistema guarda la dirección escrita por el administrador junto con la ubicación encontrada

### Requirement: Dirección no encontrada
Si Google no encuentra la dirección, la encuentra fuera de la comuna indicada o no responde, el sistema SHALL informarlo en español y SHALL permitir guardar la dirección sin ubicación, marcada como "Ubicación pendiente".

#### Scenario: Dirección sin resultados
- **WHEN** Google no encuentra ningún resultado para la dirección
- **THEN** el sistema informa que no pudo ubicar la dirección y ofrece corregirla o guardarla con ubicación pendiente

#### Scenario: Resultado en otra comuna
- **WHEN** el administrador indica Padre Las Casas y Google ubica la dirección en otra comuna
- **THEN** el sistema advierte que la ubicación no corresponde a la comuna indicada y no la ofrece para confirmar

#### Scenario: Servicio de Google no disponible
- **WHEN** Google no responde al previsualizar
- **THEN** el sistema informa que no pudo consultar la ubicación y permite guardar la dirección con ubicación pendiente

### Requirement: Ver una ubicación en Google Maps
El sistema SHALL ofrecer, para una dirección ubicada, un enlace que abre esa ubicación en Google Maps, en la app del teléfono si está instalada. El sistema MUST NOT incrustar mapas en sus pantallas.

#### Scenario: Abrir la ubicación desde el teléfono
- **WHEN** el administrador toca "Ver en Google Maps" en su teléfono
- **THEN** se abre Google Maps en la ubicación guardada

#### Scenario: Dirección sin ubicación
- **WHEN** la dirección tiene ubicación pendiente
- **THEN** el sistema no muestra el enlace e indica que la ubicación está pendiente
