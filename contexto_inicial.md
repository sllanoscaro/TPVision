# Proyecto de Desarrollo ICC718

## 1. Contexto y Problemática del Proyecto
El proyecto surge a partir de un negocio familiar dedicado a la compra y venta de pellets en las ciudades de Temuco y Padre Las Casas, Chile, iniciado a principios de 2026. Actualmente, el negocio cuenta con una cartera de aproximadamente **50 clientes** y es operado por un **único administrador** (Enzo Llanos).

**Problemática Principal (AS-IS):**
La gestión manual e individual de ventas, inventario y logística a través de planillas Excel genera un enorme cuello de botella operativo. El administrador enfrenta problemas de desorden en los datos, dificultad para calcular el stock en tiempo real y una alta carga laboral en la coordinación y planificación de despachos, lo que limita la capacidad del negocio para crecer.

**Objetivo de la Solución (TO-BE):**
Automatizar y centralizar la gestión operativa y comercial para reducir la carga de trabajo del administrador. Se busca desarrollar una plataforma (mezcla de CRM y ERP ligero) que agilice el ciclo de venta, controle el inventario, optimice rutas de despacho mediante heurísticas/algoritmos y automatice la comunicación con los clientes vía WhatsApp.

---

## 2. Stakeholders identificados
*   **Administrador del negocio (Usuario Principal):** Ejecuta y supervisa toda la operación actual. Es la principal fuente de conocimiento, validador de procesos y el único usuario directo de la plataforma. (Alto Poder / Alto Interés).
*   **Clientes Finales (~50 personas):** Actores pasivos en el uso del sistema, pero su experiencia de compra mejorará mediante las notificaciones automáticas y entregas optimizadas. (Bajo Poder / Alto Interés).
*   **Proveedores Forestales:** Actores pasivos. Sus reglas de negocio (volúmenes de venta, tiempos de entrega) condicionan el abastecimiento e inventario del sistema. (Alto Poder / Bajo Interés).
*   **Equipo de Desarrollo:** Encargado de elicitación, análisis, diseño y desarrollo bajo restricciones académicas. (Alto Poder / Alto Interés).

---

## 3. Resumen de la Entrevista de Elicitación
Se realizó una entrevista estructurada de ~45 minutos al Administrador.
* **Cuello de botella principal:** El manejo de Excel (desorden de clientes, costos y proveedores; cálculo manual de inventario).
* **Requisitos de corto plazo (Urgentes):** Registro automatizado de ventas, control de stock en tiempo real, optimización de rutas y mejora de la comunicación con los clientes por WhatsApp.
* **Logística actual para el despacho:** Se organiza "en el momento" priorizando días de entrega y cercanía (ej. primero Padre Las Casas, luego Temuco). Para el nuevo sistema, se busca un **balance entre el horario disponible del cliente y la capacidad de carga del vehículo**.
* **Inteligencia Artificial (IA):** Se determinó que, sujeto a la calidad de los datos, la proyección más valiosa a futuro es estimar el **volumen total de ventas mensual** para coordinar compras con los proveedores. No se descarta también utilizar modelos predictivos para estimar: cuándo se acabará el inventario, cuándo se recuperará el costo de inversión, los clientes más fieles, periodos de menor/mayor demanda, etc.

---

## 4. Stack Tecnológico Propuesto

* **Frontend:** React.js (última versión estable)
* **Backend:** Python (Django) y UV como gestor de proyecto y paquetes
* **Base de Datos:** PostgreSQL (última versión estable)
* **Despliegue:** Docker en local para MVP
* **APIs Externas:** API de WhatsApp Business (para el manejo de clientes) y Google Maps API / OpenStreetMap (para cálculo de rutas durante el despacho).

---

## 5. Requerimientos MVP (Especificación IEEE 830)

| N°         | Nombre de requisito                                                                                                                                                                | Tipo         | Prioridad |
| :--------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------- | :-------- |
| **REQ-01** | El sistema debe registrar cada pedido almacenando obligatoriamente el nombre del cliente, dirección, cantidad de bolsas, monto total y estado actual.                              | Funcional    | Esencial  |
| **REQ-02** | El sistema debe calcular el stock disponible descontando automáticamente las cantidades vendidas y sumando cargamentos nuevos.                                                     | Funcional    | Esencial  |
| **REQ-03** | El sistema debe generar una secuencia de entrega diaria (Padre Las Casas/Temuco), según las especificaciones del pedido y el límite de capacidad de carga del vehículo de entrega. | Funcional    | Esencial  |
| **REQ-04** | El sistema debe enviar un mensaje automático vía WhatsApp a los clientes cuando el estado de su pedido se haya actualizado                                                         | Funcional    | Esencial  |
| **REQ-05** | El sistema debe calcular la proyección del volumen total de ventas (bolsas) para los próximos 30 días usando el registro histórico.                                                | Funcional    | Deseable  |
| **REQ-06** | El sistema web debe tener diseño responsivo (adaptable a escritorio y móvil).                                                                                                      | No Funcional | Esencial  |
| **REQ-07** | El sistema debe usar una BD relacional que impida clientes duplicados (idempotencia) y garantice la persistencia histórica.                                                        | No Funcional | Esencial  |

---

## 6. Historias de Usuario

1.  **Como** administrador del negocio, **quiero** contar con un registro automatizado de ventas, para mantener el control de mi inventario en tiempo real y evitar confusiones del Excel.
2.  **Como** administrador del negocio, **quiero** optimizar las rutas de despacho equilibrando disponibilidad del cliente y capacidad del vehículo, para realizar mis entregas de manera eficiente.
3.  **Como** administrador del negocio, **quiero** enviar notificaciones automáticas a mis clientes a través de WhatsApp, para informarles sobre sus pedidos y reducir mi carga laboral.
4.  **Como** administrador del negocio, **quiero** proyectar el volumen total de ventas mensual basándome en datos históricos, para tomar decisiones de abastecimiento precisas.
