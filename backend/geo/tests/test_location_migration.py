"""Las migraciones de ubicación dejan a los clientes y pedidos existentes en PENDING."""

import datetime

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("customers", "0001_initial"), ("orders", "0002_delivery_settings_row"), ("products", "0001_initial")]
AFTER = [("customers", "0002_location"), ("orders", "0003_location")]


@pytest.mark.django_db(transaction=True)
def test_filas_existentes_quedan_con_ubicación_pendiente():
    executor = MigrationExecutor(connection)
    executor.migrate(BEFORE)
    old = executor.loader.project_state(BEFORE).apps
    customer = old.get_model("customers", "Customer").objects.create(
        name="Ana", name_search="ana", phone="+56911111111", address="Los Robles 123", commune="PLC"
    )
    old.get_model("orders", "Order").objects.create(
        customer_id=customer.pk,
        address="Los Robles 123",
        commune="PLC",
        delivery_date=datetime.date(2026, 12, 12),
        delivery_fee=2000,
    )

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(AFTER)
    new = executor.loader.project_state(AFTER).apps

    migrated = new.get_model("customers", "Customer").objects.get(pk=customer.pk)
    assert (migrated.location_status, migrated.latitude, migrated.formatted_address) == ("PENDING", None, None)
    order = new.get_model("orders", "Order").objects.get(customer_id=customer.pk)
    assert (order.location_status, order.longitude) == ("PENDING", None)

    # Deja la base en la última migración para las demás pruebas.
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
