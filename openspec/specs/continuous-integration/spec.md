# continuous-integration Specification

## Purpose

Verificar automáticamente cada cambio que llega a las ramas `develop` y `main`: pruebas, tipos, lint, specs de OpenSpec e imágenes de producción. Da una señal objetiva antes de integrar y antes de cada release, sin publicar nada en producción.

## Requirements

### Requirement: Eventos que disparan la verificación
La verificación SHALL ejecutarse automáticamente en cada pull request cuyo destino sea `develop` o `main`, y en cada push a esas ramas. SHALL poder ejecutarse también a mano sobre cualquier rama. Un push a otra rama MUST NOT dispararla.

#### Scenario: Pull request hacia develop
- **WHEN** se abre o se actualiza un pull request de `feature/<change>` hacia `develop`
- **THEN** la verificación se ejecuta sobre el código del pull request y su resultado aparece en el pull request

#### Scenario: Push a main
- **WHEN** se hace push de un release a `main`
- **THEN** la verificación se ejecuta sobre ese commit

#### Scenario: Push a una rama de feature sin pull request
- **WHEN** se hace push a `feature/<change>` y no hay un pull request abierto
- **THEN** la verificación no se ejecuta automáticamente

#### Scenario: Ejecución manual
- **WHEN** el usuario lanza la verificación a mano desde GitHub sobre una rama
- **THEN** la verificación se ejecuta sobre el último commit de esa rama

### Requirement: Pruebas del backend
La verificación SHALL ejecutar la suite completa de pruebas del backend, con la versión de Python del proyecto, las dependencias exactas de su archivo de bloqueo y una base PostgreSQL de la misma versión mayor que usa producción. Una prueba fallida MUST hacer fallar la verificación.

#### Scenario: Suite del backend correcta
- **WHEN** todas las pruebas del backend pasan
- **THEN** el chequeo del backend termina con éxito

#### Scenario: Prueba del backend rota
- **WHEN** una prueba del backend falla
- **THEN** el chequeo del backend falla y su registro muestra qué prueba falló

#### Scenario: Archivo de bloqueo desactualizado
- **WHEN** las dependencias declaradas del backend no coinciden con su archivo de bloqueo
- **THEN** el chequeo del backend falla sin ejecutar las pruebas

### Requirement: Pruebas del frontend
La verificación SHALL ejecutar la suite completa de pruebas del frontend con las dependencias exactas de su archivo de bloqueo. Una prueba fallida MUST hacer fallar la verificación.

#### Scenario: Prueba del frontend rota
- **WHEN** una prueba del frontend falla
- **THEN** el chequeo del frontend falla y su registro muestra qué prueba falló

### Requirement: Tipos y lint del frontend
La verificación SHALL revisar los tipos de todo el código TypeScript del frontend, incluidas las pruebas, y SHALL ejecutar el lint. Un error de tipos o un error de lint MUST hacer fallar la verificación. Las advertencias de lint MUST quedar visibles en el registro, pero MUST NOT hacerla fallar.

#### Scenario: Error de tipos
- **WHEN** un cambio introduce un error de tipos en el frontend
- **THEN** la verificación falla antes de que el error llegue a la publicación

#### Scenario: Solo advertencias de lint
- **WHEN** el lint encuentra advertencias pero ningún error
- **THEN** el chequeo pasa y las advertencias aparecen en su registro

### Requirement: Validación de OpenSpec
La verificación SHALL validar en modo estricto todas las specs vigentes de OpenSpec. SHALL validar también en modo estricto cada change en curso que ya tenga specs o que declare que no las necesita. Un change en curso que solo tiene propuesta MUST NOT hacer fallar la verificación.

#### Scenario: Spec vigente inválida
- **WHEN** una spec de `openspec/specs/` no pasa la validación estricta
- **THEN** la verificación falla y su registro indica qué spec y qué problema

#### Scenario: Change en curso con specs inválidas
- **WHEN** un change en curso tiene specs y alguna no pasa la validación estricta
- **THEN** la verificación falla

#### Scenario: Change en curso con solo la propuesta
- **WHEN** un change en curso tiene `proposal.md` y todavía no tiene specs
- **THEN** ese change no se valida y la verificación no falla por él

### Requirement: Construcción de las imágenes de producción
La verificación SHALL construir las imágenes de producción del backend y del frontend a partir de los mismos archivos que usa el servidor. Una imagen que no se construye MUST hacer fallar la verificación. Las imágenes MUST NOT publicarse en ningún registro.

#### Scenario: Imagen de producción rota
- **WHEN** un cambio impide construir la imagen de producción del backend o del frontend
- **THEN** la verificación falla antes del release

#### Scenario: Imágenes construidas
- **WHEN** las dos imágenes se construyen sin errores
- **THEN** el chequeo pasa y ninguna imagen queda publicada fuera del runner

### Requirement: Resultado por chequeo
Cada grupo de chequeos (backend, frontend, OpenSpec e imágenes) SHALL reportar su resultado por separado, de modo que una falla indique qué parte del proyecto la causó. La verificación MUST considerarse fallida si cualquiera de ellos falla.

#### Scenario: Falla solo el frontend
- **WHEN** las pruebas del frontend fallan y los demás chequeos pasan
- **THEN** el pull request muestra fallido solo el chequeo del frontend y la verificación completa queda fallida

### Requirement: Sin secretos ni servicios externos
La verificación SHALL ejecutarse sin secretos del proyecto ni credenciales reales. MUST NOT llamar a Google Maps, a Google OAuth ni a Meta. Si una prueba necesita un valor de configuración, la verificación SHALL usar un valor falso.

#### Scenario: Repositorio sin secretos configurados
- **WHEN** el repositorio de GitHub no tiene ningún secreto configurado
- **THEN** todos los chequeos pueden pasar

#### Scenario: Pull request desde un fork
- **WHEN** alguien abre un pull request desde un fork del repositorio público
- **THEN** la verificación se ejecuta sin acceso de escritura al repositorio y sin exponer ningún secreto

### Requirement: Sin despliegue automático
La verificación MUST NOT conectarse al servidor de producción, publicar una versión ni modificar el repositorio. La publicación SHALL seguir siendo manual, como define `deployment`.

#### Scenario: Release verificado
- **WHEN** la verificación de un push a `main` termina con éxito
- **THEN** producción sigue en la versión anterior hasta que alguien ejecute la publicación manual en el servidor

### Requirement: Mismos chequeos en local
El README SHALL documentar qué verifica la CI y cómo ejecutar en el entorno local los mismos chequeos, para reproducir una falla antes de hacer push.

#### Scenario: Reproducir una falla de la CI
- **WHEN** la verificación falla en GitHub
- **THEN** el desarrollador puede ejecutar en local, siguiendo el README, el mismo chequeo que falló
