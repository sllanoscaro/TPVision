# Design

## Context

La motivación está en `proposal.md` y el comportamiento, en `specs/sales-forecast/spec.md`. Lo que condiciona el diseño:

- **El historial de 2026 está incompleto.** Se revisó la planilla "Pellet 1": tiene una hoja por lote de proveedor (lotes 1 a 21, de enero a octubre de 2026, unas 6.800 bolsas). Los lotes 1 a 7, el 64 % de las bolsas, no tienen fecha. Los lotes 8 a 11 tienen solo fecha de llegada, y desde el 12 hay fecha por venta (día y mes). Entre el 7 de octubre y el inicio del sistema no hay registro. El equipo completará el historial con el administrador usando sus registros de compras.
- **Hay una sola temporada, y además incompleta.** El volumen se concentra en el abastecimiento anticipado de verano y otoño: lotes de 900 a 1.368 bolsas entre enero y abril, contra lotes de unas 85 bolsas desde julio.
- **La base actual solo tiene datos de prueba:** dos productos "Pellet Prueba" y un pedido Finalizado del 10 de diciembre de 2026.
- **Lo que ya existe y se reutiliza:**
  - `inventory/stock.py` calcula en bodega, comprometido y disponible por producto, sin guardarlos;
  - `Order.delivered_at` guarda la fecha y hora real de entrega;
  - la zona horaria es `America/Santiago`;
  - la sección `/proyeccion` existe en `src/sections.ts` con `implemented: false`;
  - el backend se monta en el contenedor como `/app` (`compose.yaml`).

## Goals / Non-Goals

**Goals:**
- Un cálculo determinista y explicable que se pueda probar con escenarios de fechas fijas.
- Que el historial se cargue de forma repetible: corregir el CSV y volver a cargarlo da el mismo resultado.
- Que el administrador entienda en qué se basa la cifra y cuánto confiar en ella.

**Non-Goals:**
- Guardar proyecciones pasadas para medir su error. Se puede agregar después, cuando haya proyecciones que comparar.
- Parámetros configurables desde la interfaz, como el largo de la ventana o de las 6 semanas.
- Tareas programadas: la proyección se calcula en cada consulta.

## Decisions

### 1. Una app `forecast` con su propia tabla de historial

Modelo `SalesHistoryPeriod` con `start_date`, `end_date` (ambas incluidas), `bags` (entero ≥ 0) y `note` (texto opcional). Tiene restricciones en la base: `bags >= 0` y `start_date <= end_date`. La contigüidad y la ausencia de traslapes se validan en el comando, que siempre reemplaza la tabla completa.

**Alternativas descartadas:**
- **Cargar el historial como `Shipment`.** Sumaría unas 6.800 bolsas a la bodega sin las ventas que las descontaron. Corregirlo exigiría un ajuste enorme que ensuciaría los movimientos de Inventario.
- **Cargar el historial como `Order`.** Necesitaría clientes, direcciones e historial de estados que no aportan a la proyección. Además mezclaría datos personales antiguos con el sistema y alteraría el stock.
- **Una tabla mensual.** El formato por período admite meses, lotes y días con una sola estructura, y la regla de reparto queda en el código, con pruebas.

### 2. Carga con `manage.py import_sales_history <archivo> [--dry-run]`

- **Formato:** CSV en UTF-8, aceptando el BOM que agregan Excel y Google Sheets. Separador coma, encabezado obligatorio `desde,hasta,bolsas,nota` y fechas `AAAA-MM-DD`.
- **Validación:** se valida todo el archivo antes de escribir, acumulando los errores con su número de fila, como pide la spec. Si hay alguno, termina con `CommandError` y no toca la tabla.
- **Escritura:** si no hay errores, borra y crea los períodos dentro de `transaction.atomic()`.
- **`--dry-run`:** valida y muestra un resumen por mes sin guardar. Sirve para revisar las cifras con el administrador antes de cargarlas.
- **Ubicación del archivo:** se guarda en `backend/data/`, que se agrega a `.gitignore`, y se lee como `/app/data/<archivo>.csv` dentro del contenedor. Contiene cifras del negocio y no se versiona.

**Alternativa descartada:** una pantalla de carga o edición. Se descartó en la exploración (opción b): el historial se carga una vez y después crece solo con los pedidos.

### 3. La serie diaria se calcula en cada consulta, en Python

- `daily_sales(start, end) -> dict[date, float]`:
  - hasta la fecha de corte, cada período aporta `bags / días` a cada uno de sus días;
  - después del corte, se suman las líneas de los pedidos Entregados y Finalizados agrupadas por `TruncDate("delivered_at", tzinfo=America/Santiago)`.
- Los valores son decimales (`float`) porque el reparto no siempre es exacto. El redondeo se hace solo en las cifras finales.
- El volumen es mínimo: menos de 400 días de historial y unos 50 clientes. No se justifica materializar la serie.

**Alternativa descartada:** guardar la serie en una tabla. Habría que mantenerla al día cada vez que cambia un pedido o se recarga el historial.

### 4. Calendario y parámetros

Constantes en `forecast/projection.py`:

| Constante | Valor | Por qué |
|---|---|---|
| `WINDOW_DAYS` | 30 | Lo pide REQ-05. La ventana va de hoy a hoy + 29. |
| `LAST_YEAR_OFFSET` | 364 días (52 semanas) | Compara los mismos días de la semana, porque los repartos se concentran en ciertos días. Además evita el caso del 29 de febrero. |
| `RECENT_DAYS` | 42 (6 semanas) | Bastante corto para reflejar el ritmo actual y bastante largo para que un lote suelto no lo distorsione. |
| `GROWTH_DAYS` | 91 (13 semanas) | Un trimestre suaviza el ruido entre lotes al comparar contra el año anterior. |

"Hoy" es `timezone.localdate()`. Los períodos que terminan "ayer" excluyen el día en curso, que todavía está incompleto.

### 5. Un cálculo por niveles, no un modelo estadístico

Holt-Winters, SARIMA y Prophet necesitan al menos dos ciclos anuales para separar la temporada de la tendencia, y aquí hay menos de uno. Ajustarlos daría una cifra con apariencia de precisión, pero sin respaldo. El método por niveles de la spec cumple tres cosas:

1. Usa la mejor referencia disponible en cada momento.
2. Dice cuál usó.
3. Mejora solo a medida que se acumulan datos.

Queda documentado como trabajo futuro: pasar a Holt-Winters cuando haya dos temporadas, alrededor de 2028. Por eso el cálculo vive en una sola función, `project(today) -> Projection`, que se puede reemplazar sin cambiar la API.

### 6. Redondeo

Todo se calcula con decimales y solo se redondean las cifras que se informan (proyección, estimados y límites del rango), con `Decimal.quantize(..., ROUND_HALF_UP)`. El factor de crecimiento se informa con dos decimales. Se evita `round()` de Python porque redondea al par más cercano (2,5 → 2), y el administrador no lo esperaría.

### 7. API: `GET /api/forecast/`

Usa el permiso por defecto, que exige una sesión con un correo permitido. Responde:

```json
{
  "window": {"from": "2026-12-12", "to": "2027-01-10"},
  "projection": 600,
  "range": {"low": 150, "high": 600},
  "committed": {"bags": 80, "orders": 5},
  "estimate": {"bags": 600, "method": "last_year"},
  "last_year": {"bags": 600, "from": "2025-12-13", "to": "2026-01-11", "growth_factor": null},
  "recent": {"bags": 150, "from": "2026-10-31", "to": "2026-12-11"},
  "stock": {"in_warehouse": 250, "difference": 350, "stale": false}
}
```

- `range` es `null` si no existen ambos estimados.
- `estimate` es `null` si no hay datos suficientes. `method` vale `last_year` o `recent`.
- `last_year` y `recent` son `null` cuando el criterio no está disponible. `growth_factor` es `null` cuando no se pudo medir (la spec lo trata como factor 1).
- `stock.difference` es la proyección menos lo que hay en bodega: positivo significa que faltan bolsas y negativo, que sobran.
- `stock.stale` es verdadero si algún producto tiene bolsas en bodega negativas.

El frontend arma los textos a partir de estos datos. El backend no devuelve frases, para que las pruebas de cada lado sean independientes.

### 8. Comparación con el stock

Usa `inventory.stock.levels()` y suma `in_warehouse` de todos los productos. La comparación es contra **en bodega** y no contra **disponible**, porque la proyección ya incluye lo comprometido. Comparar contra el disponible lo descontaría dos veces.

### 9. Pantalla Proyección

Se planificó con ui-ux-pro-max y sigue el sistema visual existente: tokens de `styles/tokens.css`, CSS Modules, iconos de Phosphor y los componentes `PageHeader`, `LoadState` y `ButtonLink`.

- **Estructura**, en una columna en teléfono:
  1. `PageHeader` con el título "Proyección" y un subtítulo con la ventana ("12 dic – 10 ene").
  2. **Tarjeta principal:**
     - la cifra con `--text-2xl` o mayor y `font-variant-numeric: tabular-nums`, seguida de "bolsas";
     - el rango debajo, en texto secundario ("entre 150 y 600");
     - el desglose como `<dl>`: Comprometido (N bolsas en M pedidos) y Estimado.
  3. **Explicación:** un párrafo con el criterio, el período base (con `formatLongDate`) y el factor o el aviso de que no se pudo medir.
  4. **Tarjeta de stock:**
     - "En bodega: N bolsas";
     - "Faltarían N bolsas", con `WarningCircle` y el color de advertencia como en Inventario, o "Sobrarían N bolsas", con `CheckCircle`;
     - si el stock está desactualizado, un aviso con enlace a Inventario.
- **Desde 1024 px**, que es el corte que ya usa la app, la tarjeta principal y la de stock quedan en dos columnas. La explicación ocupa el ancho completo y se limita a unos 70 caracteres por línea.
- **Sin datos suficientes:** la tarjeta principal muestra el comprometido y un aviso con `--color-info-soft` que explica que la proyección mejora a medida que se registran entregas. No se muestra un "0" engañoso.
- **Accesibilidad:**
  - encabezados `h1`, `h2` sin saltos;
  - los íconos son `aria-hidden` y el significado siempre va en el texto;
  - el color nunca es la única señal;
  - números con separador de miles (`formatInteger`);
  - el estado de carga usa `LoadingState` (`role="status"`) y el error, el patrón existente con "Reintentar".
- **Navegación:** `implemented: true` en `src/sections.ts`. Inicio deja de mostrar "Próximamente" para Proyección sin cambios adicionales.
- **Código:** `src/lib/forecast.ts` tiene el tipo de la respuesta, la consulta y las funciones puras que arman los textos (`explanationText`, `stockText`), probadas aparte. Así se evitan los avisos de lint por exportar funciones junto a componentes, como pasó en `control-de-stock`.

## Risks / Trade-offs

- **[Historial reconstruido con aproximaciones]:** repartir un lote en partes iguales hasta el siguiente aplana los picos reales. → La explicación siempre nombra el período base, y el README documenta cómo se armó el historial. Con el uso, los datos del sistema, que tienen fecha real, reemplazan la referencia aproximada.
- **[Factor de crecimiento extremo con pocos datos]:** si un trimestre de referencia fue muy bajo, el factor se dispara. → El factor se muestra en la explicación. No se aplica un tope arbitrario, pero se revisa cuando exista el primer factor real (desde enero de 2027).
- **[Pedidos de prueba en la base]:** un pedido de prueba Entregado o Finalizado después del corte contaría como venta. → El CSV debe llegar hasta el día anterior al uso real del sistema, y antes de ese uso se limpian los pedidos de prueba que queden después del corte. Queda como paso de la puesta en marcha.
- **[Entregas que no se registran en el sistema]:** si el administrador sigue anotando ventas solo en el Excel, la serie subestima. → Esto se resuelve en el proceso, no en el código. La explicación muestra en qué se basa la cifra, así una cifra baja se nota.
- **[Comprometido mayor que lo que de verdad se venderá]:** un pedido Confirmado puede cancelarse. → Se acepta: es la mejor información disponible, y el stock ya lo trata igual.
- **[Ventana alrededor del 29 de febrero]:** al usar 364 días no se compara el mismo día del calendario. → Se acepta: la diferencia es de un día y mantiene los días de la semana alineados.

## Migration Plan

1. Aplicar la migración `forecast.0001_initial`. Crea una tabla vacía y no modifica datos existentes.
2. Preparar `backend/data/historial.csv` con el administrador.
3. Ejecutar `docker compose exec backend uv run python manage.py import_sales_history /app/data/historial.csv --dry-run` y revisar el resumen por mes.
4. Cargar sin `--dry-run` y revisar la sección Proyección.

**Rollback:** el historial se puede recargar en cualquier momento. Si hiciera falta quitar la función, se revierte la migración de `forecast` y `implemented: false` en `src/sections.ts`. Ninguna otra app depende de `forecast`.

## Open Questions

Se resuelven con el administrador al preparar el CSV y no cambian specs ni tareas:

- Si el consumo propio ("Yo") cuenta como venta. La propuesta es que no.
- Cómo leer las fechas dudosas de la planilla ("3/7" en un lote de agosto, "25/6" en uno de septiembre y una fecha ilegible en la hoja del lote 12).
- Con qué registros se cubre el hueco entre el 7 de octubre y el inicio del sistema.
