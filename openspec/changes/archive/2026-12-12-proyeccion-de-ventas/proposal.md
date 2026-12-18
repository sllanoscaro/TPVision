# Proposal

## Why

El administrador compra pellet a los proveedores por lotes y hoy decide cuánto pedir mirando el Excel y su memoria. REQ-05 pide que el sistema calcule cuántas bolsas se venderán en los próximos 30 días a partir del historial, y la historia de usuario 4 explica el propósito: tomar decisiones de abastecimiento precisas.

Ese historial no está en el sistema. Los pedidos registrados son pocos y recientes. La historia de 2026 está en la planilla "Pellet 1", organizada por lote de proveedor y con dos tercios de las bolsas sin fecha, y en registros externos del administrador, como facturas y transferencias. Hay que llevar esos datos al sistema y proyectar con un cálculo que funcione con menos de una temporada de datos.

## What Changes

- **Historial de ventas previo al sistema.** El equipo, junto al administrador, limpia y completa la planilla con los registros externos y la deja en un CSV con una fila por período: fecha desde, fecha hasta y bolsas vendidas en ese período, más una nota opcional. Un comando de Django valida el archivo y reemplaza el historial guardado. Solo se guardan totales: ni clientes ni ventas individuales.
- **Serie de ventas.** Las bolsas vendidas por día se obtienen de dos fuentes:
  - hasta la última fecha del historial, del historial, repartiendo cada período en partes iguales por día;
  - después, de los pedidos Entregados y Finalizados, según la fecha real de entrega.

  Los pedidos del sistema se suman solos a la serie, sin carga manual.
- **Proyección de los próximos 30 días**, solo del total de bolsas, sin separar por producto. Es un cálculo por niveles, explicable y sin modelos de IA:
  - **comprometido:** bolsas de los pedidos Confirmados y Reprogramados con fecha de entrega hasta el fin de la ventana;
  - **estimado:** si hay ventas en las mismas fechas del año anterior, se usan esas, ajustadas por el crecimiento cuando se pueda medir; si no, el ritmo diario de las últimas 6 semanas multiplicado por 30;
  - **proyección:** el mayor entre el estimado y el comprometido. Cuando existen ambos criterios del estimado, se muestran como rango.
- **Sección Proyección.** Deja de estar "disponible próximamente" y muestra:
  - la proyección con su rango;
  - el desglose entre comprometido y estimado;
  - una explicación en palabras del criterio usado y del período en que se basa;
  - un aviso cuando no hay datos suficientes para estimar.
- **Cruce con el stock.** La misma pantalla compara la proyección con las bolsas en bodega e indica cuántas faltarían o sobrarían.

Fuera de alcance:

- Gráfico de ventas por mes.
- Proyección por producto o por marca.
- Modelos de series de tiempo o de IA (Holt-Winters, SARIMA, Prophet). Quedan como trabajo futuro cuando haya al menos dos temporadas de datos.
- Editar el historial desde la aplicación.
- Otras proyecciones mencionadas en la entrevista: recuperación de la inversión, clientes más fieles, períodos de mayor y menor demanda.

## Capabilities

### New Capabilities
- `sales-forecast`: historial de ventas previo al sistema y su carga, serie de bolsas vendidas por día, proyección de los próximos 30 días (comprometido, estimado por niveles y rango), sección Proyección y su comparación con el stock en bodega.

### Modified Capabilities

Ninguna.

- `app-shell` no cambia: sus requisitos ya incluyen Proyección en la navegación y su acceso desde Inicio en teléfono. Que la sección deje de estar "próximamente" no altera ningún requisito.
- `orders` e `inventory` tampoco cambian: la proyección solo lee los pedidos y el stock.

## Impact

- **Backend:**
  - una app de Django `forecast` con el modelo del historial, el comando `import_sales_history`, el cálculo de la proyección y el endpoint `GET /api/forecast/`, protegido por el permiso por defecto de `accounts`;
  - lee `orders.models` y `inventory.stock` sin modificarlos.
- **Frontend:**
  - la página de Proyección en `/proyeccion`;
  - `src/lib/forecast.ts`;
  - `implemented: true` para Proyección en `src/sections.ts`.
- **Datos:** una tabla nueva. El historial lo carga el equipo con el CSV preparado junto al administrador. El archivo contiene información del negocio y no se versiona en git.
- **Dependencias:** ninguna nueva.
- **Documentación:** README con el formato del CSV, la carga del historial y cómo se calcula la proyección.
