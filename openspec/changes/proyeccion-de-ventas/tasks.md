# Tasks

## 1. Preparación

- [x] 1.1 Trabajar en la rama `feature/proyeccion-de-ventas`, creada desde `develop` según Gitflow. Verificar con `git branch --show-current`
- [x] 1.2 Crear la app de Django `forecast` y registrarla en `INSTALLED_APPS` y sus URLs bajo `/api/` en `config/urls.py`. Agregar `backend/data/` a `.gitignore`. Verificar que `docker compose exec backend uv run python manage.py check` termina sin errores y que `git check-ignore backend/data/historial.csv` lo reporta como ignorado

## 2. Historial de ventas (backend)

- [x] 2.1 Crear `SalesHistoryPeriod` (`start_date`, `end_date`, `bags`, `note`) con las restricciones `bags >= 0` y `start_date <= end_date`, y su migración. Verificar con `makemigrations --check` y con pruebas pytest que cada restricción rechaza un valor inválido
- [x] 2.2 Implementar la lectura y validación del CSV en `forecast/history.py`:
  - UTF-8 con o sin BOM;
  - encabezado `desde,hasta,bolsas,nota`;
  - fechas `AAAA-MM-DD`;
  - bolsas enteras ≥ 0;
  - `hasta` anterior a hoy;
  - períodos ordenados sin traslapes ni huecos.

  Los errores se acumulan con su número de fila y un motivo en español. Verificar con pruebas pytest los escenarios de "Validación del historial" de la spec `sales-forecast`, incluido un archivo con varios errores a la vez
- [x] 2.3 Implementar el comando `import_sales_history <archivo> [--dry-run]`: reemplaza la tabla dentro de una transacción e informa períodos, total y fechas. Con `--dry-run`, muestra un resumen por mes sin guardar. Ante errores, `CommandError` sin tocar la tabla. Verificar con pruebas pytest (`call_command`) los escenarios de "Carga del historial", que `--dry-run` no escribe y que una carga fallida conserva el historial anterior

## 3. Cálculo de la proyección (backend)

- [x] 3.1 Implementar `daily_sales(start, end)` en `forecast/projection.py`: reparte el historial por día hasta la fecha de corte y, después, suma las bolsas de los pedidos Entregados y Finalizados por fecha de `delivered_at` en hora de Chile. Implementar también el inicio de la serie y la regla de "período con datos". Verificar con pruebas pytest los escenarios de "Bolsas vendidas por día" y "Datos disponibles para estimar", incluida una entrega cerca de la medianoche en hora de Chile
- [x] 3.2 Implementar el comprometido de la ventana: pedidos Confirmados y Reprogramados con fecha de entrega hasta el último día, incluidos los atrasados. Verificar con pruebas pytest el escenario "Pedidos dentro y fuera de la ventana"
- [x] 3.3 Implementar el estimado según el año anterior (364 días antes, con el factor de crecimiento sobre 91 días) y según el ritmo reciente (42 días), y `project(today)`: elige el estimado, calcula la proyección y el rango, y redondea con `ROUND_HALF_UP`. Verificar con pruebas pytest con fechas fijas todos los escenarios de "Estimado según el año anterior", "Estimado según el ritmo reciente" y "Proyección y rango", y un caso de redondeo en ,5
- [x] 3.4 Agregar la comparación con el stock: suma de `in_warehouse` de `inventory.stock.levels()`, la diferencia y el indicador `stale`. Verificar con pruebas pytest los escenarios de "Comparación con el stock"
- [x] 3.5 Crear el endpoint `GET /api/forecast/` con la respuesta del design. Verificar con pruebas de API la forma de la respuesta con ambos criterios, solo uno y ninguno, y 401/403 sin sesión
- [x] 3.6 Verificar que todo el backend pasa con `docker compose exec backend uv run pytest`

## 4. Sección Proyección (frontend)

- [x] 4.1 Crear `src/lib/forecast.ts` con el tipo de la respuesta, `getForecast()` sobre `request()` y las funciones puras `explanationText()` y `stockText()`. Verificar con pruebas de Vitest los textos para el año anterior con y sin factor, el ritmo reciente, la falta de datos, faltarían, sobrarían y alcanza justo
- [x] 4.2 Crear `ProjectionPage` en `/proyeccion`, usando ui-ux-pro-max y siguiendo el design:
  - `PageHeader` con la ventana;
  - tarjeta principal con la cifra, el rango y el desglose en `<dl>`;
  - la explicación;
  - la tarjeta de stock con icono y texto, y el aviso de stock desactualizado con enlace a Inventario;
  - el aviso sin datos;
  - los estados de carga y error con "Reintentar";
  - dos columnas desde 1024 px.

  Marcar `implemented: true` en `src/sections.ts`. Verificar con pruebas de Vitest cada escenario de "Sección Proyección" y de "Comparación con el stock", y que Inicio ya no muestra "Próximamente" para Proyección

## 5. Integración y documentación

- [x] 5.1 Documentar en `README.md`:
  - la app `forecast` y el endpoint;
  - el formato del CSV y dónde guardarlo (`backend/data/`);
  - los comandos de carga con y sin `--dry-run`;
  - cómo se calcula la proyección, con sus niveles, parámetros y limitaciones;
  - que Proyección ya no está "próximamente".

  Verificar que los comandos documentados funcionan tal como están escritos, con un CSV de ejemplo de cifras inventadas que no se versiona
- [x] 5.2 Con la app levantada en Docker y un respaldo de la base:
  - cargar un historial de ejemplo;
  - recorrer Proyección con el MCP de Playwright en 390 px, en tablet y en escritorio, con teclado y sin errores propios en la consola;
  - revisar un caso con ambos criterios, uno sin datos suficientes y uno con stock desactualizado.

  Al terminar, restaurar la base desde el respaldo
- [x] 5.3 Verificar que `openspec validate proyeccion-de-ventas --strict`, `uv run pytest`, `npm test`, `npm run lint` y `npm run build` pasan sin errores

## Workflow follow-up

- Preparar con el administrador el CSV real (`backend/data/historial.csv`) resolviendo las preguntas abiertas del design, revisarlo con `--dry-run` y cargarlo.
- Antes del uso real, eliminar o cancelar los pedidos de prueba posteriores al corte del historial.
- Integrar `feature/proyeccion-de-ventas` en `develop` con `--no-ff` tras la revisión.
- Archivar el change con `openspec archive proyeccion-de-ventas` para crear la spec `sales-forecast`.
