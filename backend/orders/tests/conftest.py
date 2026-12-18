import pytest


@pytest.fixture
def make_product(stocked_make_product):
    """Las pruebas de pedidos parten con stock de sobra; las de stock lo fijan con `stock=`."""
    return stocked_make_product
