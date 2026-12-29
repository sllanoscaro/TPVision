"""Flow JSON de los formularios de pedido: archivos generados y límites de Meta."""

import json
import re

import pytest

from whatsapp import order_flows

FLOWS = {"registrado": order_flows.build(False), "nuevo": order_flows.build(True)}
flows = pytest.mark.parametrize("flow", FLOWS.values(), ids=FLOWS)
LABEL_LIMITS = {"TextInput": 20, "RadioButtonsGroup": 30, "DatePicker": 40, "Footer": 35, "OptIn": 120}


def components(screen: dict) -> list[dict]:
    form = screen["layout"]["children"][0]
    return [form, *form["children"]]


def test_los_archivos_publicados_coinciden_con_el_codigo():
    for path, content in order_flows.files().items():
        assert path.read_text(encoding="utf-8") == content, f"Ejecuta «manage.py whatsapp_flows»: {path.name}"


@flows
def test_limites_de_meta(flow):
    for screen in flow["screens"]:
        assert re.fullmatch(r"[A-Z_]+", screen["id"]) and screen["id"] != "SUCCESS"
        parts = components(screen)
        assert len(parts) <= 50
        assert sum(part["type"] == "Footer" for part in parts) == 1
        for part in parts:
            assert len(part.get("label", "")) <= LABEL_LIMITS.get(part["type"], 0)
            helper = part.get("helper-text", "")
            assert helper.startswith("${") or len(helper) <= 80
            if isinstance(part.get("data-source"), list):
                assert all(len(option["title"]) <= 30 for option in part["data-source"])


@flows
def test_solo_la_ultima_pantalla_termina_y_las_demas_avanzan(flow):
    *steps, last = flow["screens"]
    assert last["terminal"] and components(last)[-1]["on-click-action"]["name"] == "complete"
    for screen, following in zip(steps, flow["screens"][1:]):
        action = components(screen)[-1]["on-click-action"]
        assert "terminal" not in screen
        assert (action["name"], action["next"]["name"]) == ("navigate", following["id"])


@flows
def test_cada_referencia_existe(flow):
    data, fields = {}, {}
    for screen in flow["screens"]:
        data[screen["id"]] = set(screen.get("data", {}))
        fields[screen["id"]] = {part["name"] for part in components(screen)[1:] if "name" in part}
        assert all("__example__" in value for value in screen.get("data", {}).values())
    known = {"data": data, "form": fields}
    for screen in flow["screens"]:
        references = re.findall(r"\$\{([^}]+)\}", json.dumps(screen))
        assert references
        for reference in references:
            parts = reference.split(".")
            owner = screen["id"]
            if parts[0] == "screen":
                owner, parts = parts[1], parts[2:]
            assert parts[1] in known[parts[0]][owner], reference


def test_la_respuesta_trae_todos_los_datos():
    def payload(flow):
        return set(components(flow["screens"][-1])[-1]["on-click-action"]["payload"])

    base = {"token", "date", "window", *order_flows.slot_names()}
    assert payload(FLOWS["registrado"]) == base
    assert payload(FLOWS["nuevo"]) == base | {"name", "address", "commune", "notices"}
