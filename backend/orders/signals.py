"""Señal de cambios en un pedido.

`order_changed(order, fields)` se emite al final de `transition`, `update_order`
y `set_paid` (orders.services), dentro de la misma transacción y con el pedido
bloqueado. `fields` son los campos que cambiaron. La app `dispatch` la escucha
para sacar pedidos de una ruta en Borrador y terminar una ruta En curso, sin
que `orders` dependa de las rutas.
"""

from django.dispatch import Signal

order_changed = Signal()
