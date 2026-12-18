import pytest


@pytest.fixture
def make_product(stocked_make_product):
    """Estas pruebas confirman pedidos sin tratar del stock: parten con stock de sobra."""
    return stocked_make_product
