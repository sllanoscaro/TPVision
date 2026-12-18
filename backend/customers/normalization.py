"""Normalización de celulares chilenos y de textos para la búsqueda."""

import re
import unicodedata

_NON_DIGITS = re.compile(r"\D")


class InvalidMobileError(ValueError):
    """El texto no corresponde a un celular chileno."""


def normalize_cl_mobile(value: str | None) -> str:
    """Devuelve el celular con el formato `+569XXXXXXXX`.

    Acepta el número con o sin `+56` y con espacios, guiones o paréntesis.
    Rechaza teléfonos fijos y números con una cantidad de dígitos incorrecta.
    """
    digits = _NON_DIGITS.sub("", value or "")
    if len(digits) == 11 and digits.startswith("56"):
        digits = digits[2:]
    if len(digits) != 9 or not digits.startswith("9"):
        raise InvalidMobileError(value)
    return f"+56{digits}"


def normalize_search(text: str | None) -> str:
    """Texto en minúsculas, sin tildes y con los espacios simplificados."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(without_marks.lower().split())


def only_digits(text: str | None) -> str:
    return _NON_DIGITS.sub("", text or "")
