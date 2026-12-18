import pytest

from customers.normalization import InvalidMobileError, normalize_cl_mobile, normalize_search


@pytest.mark.parametrize(
    "written",
    [
        "9 1234 5678",
        "912345678",
        "+56 9 1234-5678",
        "56912345678",
        "+56912345678",
        "(+56) 9 1234 5678",
        "9-1234-5678",
        " 9 1234 5678 ",
    ],
)
def test_formas_aceptadas_se_guardan_igual(written):
    assert normalize_cl_mobile(written) == "+56912345678"


@pytest.mark.parametrize(
    "written",
    [
        "45 212 3456",  # fijo de Temuco
        "+56 45 212 3456",  # fijo con código de país
        "2 2345 6789",  # fijo de Santiago
        "9 1234 567",  # un dígito menos
        "9 1234 56789",  # un dígito más
        "+54 9 1234 5678",  # otro país
        "0912345678",  # cero inicial antiguo
        "",
        None,
        "celular",
    ],
)
def test_formas_rechazadas(written):
    with pytest.raises(InvalidMobileError):
        normalize_cl_mobile(written)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("María José Pérez", "maria jose perez"),
        ("  ÑANDÚ   Ñuñoa ", "nandu nunoa"),
        ("JOSE", "jose"),
    ],
)
def test_normalize_search_quita_tildes_y_mayusculas(text, expected):
    assert normalize_search(text) == expected
