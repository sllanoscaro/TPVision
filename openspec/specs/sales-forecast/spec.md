# sales-forecast Specification

## Purpose

Proyecta cuántas bolsas se venderán en los próximos 30 días a partir del historial de ventas, previo al sistema y registrado en él, para que el administrador decida cuánto comprar a los proveedores comparando esa cifra con el stock en bodega.

## Requirements

### Requirement: Carga del historial de ventas
El sistema SHALL permitir al equipo cargar, desde la línea de comandos, el historial de ventas previo al sistema desde un archivo CSV con las columnas desde, hasta, bolsas y nota (opcional). Cada fila indica cuántas bolsas se vendieron en total entre dos fechas, ambas incluidas. Una carga exitosa MUST reemplazar todo el historial anterior. El historial MUST NOT guardar clientes ni ventas individuales.

#### Scenario: Carga exitosa
- **WHEN** se carga un archivo válido con 14 períodos que suman 6.800 bolsas, entre el 20 de enero y el 9 de diciembre de 2026
- **THEN** el sistema reemplaza el historial por esos 14 períodos e informa la cantidad de períodos, el total de bolsas y las fechas que cubren

#### Scenario: Nueva carga
- **WHEN** ya hay un historial guardado y se carga otro archivo válido
- **THEN** el historial anterior se descarta y queda solo el del archivo nuevo

### Requirement: Validación del historial
Una carga MUST rechazarse completa, sin modificar el historial guardado, si alguna fila tiene una fecha inválida, una fecha desde posterior a su fecha hasta, una fecha hasta igual o posterior a hoy, o bolsas que no sean un entero mayor o igual que cero. También MUST rechazarse si los períodos se traslapan o dejan días sin cubrir entre la primera y la última fecha. El rechazo SHALL indicar en español cada fila con error y el motivo.

#### Scenario: Fila inválida
- **WHEN** el archivo tiene una fila con 12,5 bolsas y otra con la fecha desde posterior a la fecha hasta
- **THEN** el sistema no modifica el historial e indica ambas filas con su motivo

#### Scenario: Períodos traslapados
- **WHEN** un período termina el 14 de febrero y el siguiente empieza el 10 de febrero
- **THEN** el sistema rechaza la carga e indica que esos períodos se traslapan

#### Scenario: Hueco entre períodos
- **WHEN** un período termina el 7 de octubre y el siguiente empieza el 1 de noviembre
- **THEN** el sistema rechaza la carga e indica que faltan los días del 8 al 31 de octubre

#### Scenario: Período sin ventas
- **WHEN** una fila indica 0 bolsas entre dos fechas
- **THEN** el sistema la acepta y esos días cuentan como días sin ventas

### Requirement: Bolsas vendidas por día
El sistema SHALL obtener las bolsas vendidas de cada día de dos fuentes. Hasta la fecha de corte, que es la última fecha del historial, SHALL usar el historial, repartiendo las bolsas de cada período en partes iguales entre sus días. Después de la fecha de corte, SHALL usar las bolsas de los pedidos Entregados y Finalizados según la fecha real de entrega, en hora de Chile. Sin historial, todos esos pedidos cuentan.

#### Scenario: Período repartido
- **WHEN** el historial tiene un período del 1 al 10 de marzo de 2026 con 100 bolsas
- **THEN** cada uno de esos días cuenta 10 bolsas vendidas

#### Scenario: Pedido posterior al corte
- **WHEN** el historial termina el 9 de diciembre y un pedido con 13 bolsas se entrega el 15 de diciembre
- **THEN** el 15 de diciembre cuenta esas 13 bolsas

#### Scenario: Pedido anterior al corte
- **WHEN** el historial termina el 10 de diciembre y un pedido con 13 bolsas se entregó el 10 de diciembre
- **THEN** ese pedido no se suma, porque ese día ya lo cubre el historial

#### Scenario: Pedidos que no son venta
- **WHEN** un pedido está Pendiente, Confirmado, En reparto, Reprogramado o Cancelado
- **THEN** sus bolsas no cuentan como vendidas

### Requirement: Datos disponibles para estimar
La serie de ventas SHALL comenzar en la primera fecha del historial o, sin historial, en la fecha de la primera entrega registrada. Un período de días MUST considerarse con datos solo si todos sus días son anteriores a hoy y no anteriores al inicio de la serie.

#### Scenario: Período antes del inicio
- **WHEN** la serie comienza el 20 de enero de 2026 y se consulta un período que empieza el 12 de diciembre de 2025
- **THEN** ese período se considera sin datos

### Requirement: Bolsas comprometidas en la ventana
La proyección SHALL cubrir 30 días a partir de hoy, incluido, en hora de Chile. El sistema SHALL calcular como comprometidas las bolsas de los pedidos Confirmados y Reprogramados con fecha de entrega igual o anterior al último día de esa ventana, incluidos los atrasados. Los pedidos Pendientes MUST NOT contarse.

#### Scenario: Pedidos dentro y fuera de la ventana
- **WHEN** hoy es 12 de diciembre y hay un pedido Confirmado de 20 bolsas para el 20 de diciembre, uno Reprogramado de 10 para el 5 de diciembre, uno Confirmado de 30 para el 15 de enero y uno Pendiente de 15 para el 18 de diciembre
- **THEN** el comprometido es de 30 bolsas en 2 pedidos

### Requirement: Estimado según el año anterior
Si el período que empieza 52 semanas antes de hoy y dura 30 días tiene datos, el sistema SHALL estimar las bolsas de la ventana como las vendidas en ese período, multiplicadas por un factor de crecimiento. El factor SHALL ser lo vendido en las 13 semanas que terminan ayer dividido por lo vendido en esas mismas 13 semanas un año antes, si ambas tienen datos y la segunda es mayor que cero. Si no, el factor MUST ser 1.

#### Scenario: Sin crecimiento medible
- **WHEN** en el período que empieza 52 semanas antes de hoy se vendieron 600 bolsas y las 13 semanas de un año antes no tienen datos
- **THEN** el estimado según el año anterior es de 600 bolsas, con factor 1

#### Scenario: Con crecimiento medible
- **WHEN** en el período que empieza 52 semanas antes de hoy se vendieron 600 bolsas, en las últimas 13 semanas 1.100 y en esas mismas 13 semanas un año antes 1.000
- **THEN** el estimado según el año anterior es de 660 bolsas, con factor 1,1

#### Scenario: Sin año anterior
- **WHEN** el período que empieza 52 semanas antes de hoy comienza antes del inicio de la serie
- **THEN** no hay estimado según el año anterior

### Requirement: Estimado según el ritmo reciente
Si las 6 semanas que terminan ayer tienen datos, el sistema SHALL estimar las bolsas de la ventana como el promedio diario vendido en esas 6 semanas multiplicado por 30.

#### Scenario: Ritmo reciente
- **WHEN** en las 6 semanas que terminan ayer se vendieron 210 bolsas
- **THEN** el estimado según el ritmo reciente es de 150 bolsas

#### Scenario: Menos de 6 semanas de datos
- **WHEN** la serie comenzó hace 20 días
- **THEN** no hay estimado según el ritmo reciente

### Requirement: Proyección y rango
El estimado SHALL ser el del año anterior si existe y, si no, el del ritmo reciente. La proyección SHALL ser el mayor valor entre el estimado y el comprometido, redondeado a bolsas enteras. Si existen ambos estimados, el sistema SHALL informar como rango el menor y el mayor de ellos, cada uno nunca por debajo del comprometido. Si no existe ninguno, la proyección MUST ser solo el comprometido y MUST indicarse que no hay datos suficientes para estimar.

#### Scenario: Ambos criterios
- **WHEN** el estimado según el año anterior es de 600 bolsas, el del ritmo reciente es de 150 y el comprometido es de 80
- **THEN** la proyección es de 600 bolsas, con un rango de 150 a 600

#### Scenario: Comprometido mayor que el estimado
- **WHEN** solo existe el estimado según el ritmo reciente, de 150 bolsas, y el comprometido es de 180
- **THEN** la proyección es de 180 bolsas, sin rango

#### Scenario: Sin datos suficientes
- **WHEN** no existe ningún estimado y el comprometido es de 30 bolsas
- **THEN** la proyección es de 30 bolsas y se indica que no hay datos suficientes para estimar

### Requirement: Sección Proyección
La sección Proyección SHALL mostrar las fechas de la ventana, la proyección en bolsas, el rango cuando exista y el desglose entre comprometido (con su cantidad de pedidos) y estimado. SHALL explicar en palabras qué criterio se usó, el período en que se basó y el factor de crecimiento aplicado o que no se pudo medir.

#### Scenario: Proyección según el año anterior
- **WHEN** el administrador abre Proyección y se usó el estimado según el año anterior con factor 1
- **THEN** ve la proyección y una explicación que nombra las fechas del período del año anterior e indica que el crecimiento todavía no se puede medir

#### Scenario: Proyección según el ritmo reciente
- **WHEN** el administrador abre Proyección y se usó el estimado según el ritmo reciente
- **THEN** ve la proyección y una explicación que indica que se basa en las ventas de las últimas 6 semanas y que no hay ventas del mismo período del año anterior

#### Scenario: Sin datos suficientes
- **WHEN** no hay datos suficientes para estimar
- **THEN** la sección lo indica, muestra solo el comprometido y explica que la proyección mejorará a medida que se registren entregas

### Requirement: Comparación con el stock
La sección Proyección SHALL comparar la proyección con la suma de las bolsas en bodega de todos los productos e indicar cuántas bolsas faltarían o sobrarían. Si algún producto tiene bolsas en bodega negativas, SHALL advertir que el stock no está al día y sugerir un conteo en Inventario.

#### Scenario: Faltan bolsas
- **WHEN** la proyección es de 600 bolsas y hay 250 en bodega
- **THEN** la sección indica que faltarían 350 bolsas

#### Scenario: Sobran bolsas
- **WHEN** la proyección es de 600 bolsas y hay 700 en bodega
- **THEN** la sección indica que sobrarían 100 bolsas

#### Scenario: Stock desactualizado
- **WHEN** un producto tiene -40 bolsas en bodega
- **THEN** la sección advierte que el stock no está al día y enlaza a Inventario
