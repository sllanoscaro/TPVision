"""Los dos formularios de WhatsApp Flows para pedir (decisiones 1 a 3 del diseño
del change pedidos-por-whatsapp).

Los formularios son estáticos y se publican a mano en Meta: `manage.py
whatsapp_flows` escribe sus JSON en `whatsapp/flows/`. Los productos, los precios,
las fechas y los valores iniciales viajan como datos de la primera pantalla
(`order_forms.py`), y las demás los leen con referencias globales. Si cambia algo
aquí, hay que generar los archivos y volver a publicarlos en Meta.
"""

import json
from pathlib import Path

VERSION = "7.3"
SLOTS = 10
FLOWS_DIR = Path(__file__).resolve().parent / "flows"

# Primera pantalla: la que abre el mensaje, con todos los datos.
ENTRY_SCREEN = "PRODUCTS"
OPT_IN_LABEL = "Quiero recibir avisos cuando llegue un cargamento"

EXAMPLE_WINDOWS = [
    {"id": "09:00-12:00", "title": "09:00 a 12:00"},
    {"id": "12:00-15:00", "title": "12:00 a 15:00"},
    {"id": "15:00-18:00", "title": "15:00 a 18:00"},
    {"id": "18:00-21:00", "title": "18:00 a 21:00"},
]
COMMUNES = [{"id": "TEMUCO", "title": "Temuco"}, {"id": "PLC", "title": "Padre Las Casas"}]


def slot_names() -> list[str]:
    """Nombres de los campos de bolsas, por posición: q1 a q10."""
    return [f"q{n}" for n in range(1, SLOTS + 1)]


def _data(name: str) -> str:
    return f"${{screen.{ENTRY_SCREEN}.data.{name}}}"


def _text(example: str) -> dict:
    return {"type": "string", "__example__": example}


def _flag(example: bool) -> dict:
    return {"type": "boolean", "__example__": example}


def _values(example: dict[str, str]) -> dict:
    """Valores iniciales de un formulario."""
    return {
        "type": "object",
        "properties": {name: {"type": "string"} for name in example},
        "__example__": example,
    }


def _entry_data(new_customer: bool) -> dict:
    data = {
        "token": _text("00000000-0000-0000-0000-000000000000"),
        "fee": _text("Despacho: $2.000"),
        "more_visible": _flag(True),
        "quantities": _values({name: "" for name in slot_names()} | {"q1": "10"}),
        "min_date": _text("2027-01-02"),
        "max_date": _text("2027-01-31"),
        "windows": {
            "type": "array",
            "items": {"type": "object", "properties": {"id": {"type": "string"}, "title": {"type": "string"}}},
            "__example__": EXAMPLE_WINDOWS,
        },
        "delivery": _values({"date": "2027-01-04", "window": "18:00-21:00"}),
    }
    for n in range(1, SLOTS + 1):
        data[f"name{n}"] = _text(f"Pellet Sur {n} kg")
        data[f"price{n}"] = _text("$4.500 por bolsa")
        # En la vista previa quedan tres productos: así se comprueba que los demás se ocultan.
        data[f"visible{n}"] = _flag(n <= 3)
    if new_customer:
        data["customer"] = _values({"name": "", "address": "", "commune": ""})
    return data


def _screen(id: str, title: str, form: str, init_values: str, children: list[dict], **extra) -> dict:
    return {
        "id": id,
        "title": title,
        **extra,
        "layout": {
            "type": "SingleColumnLayout",
            "children": [{"type": "Form", "name": form, "init-values": init_values, "children": children}],
        },
    }


def _go_to(screen: str) -> dict:
    return {
        "type": "Footer",
        "label": "Continuar",
        "on-click-action": {"name": "navigate", "next": {"type": "screen", "name": screen}, "payload": {}},
    }


def _send(payload: dict) -> dict:
    return {
        "type": "Footer",
        "label": "Enviar pedido",
        "on-click-action": {"name": "complete", "payload": payload},
    }


def build(new_customer: bool) -> dict:
    steps = 3 if new_customer else 2
    products: list[dict] = []
    for n, field in enumerate(slot_names(), start=1):
        visible = f"${{data.visible{n}}}"
        products += [
            {"type": "TextSubheading", "text": f"${{data.name{n}}}", "visible": visible},
            {
                "type": "TextInput",
                "name": field,
                "label": "Bolsas",
                "input-type": "number",
                "required": False,
                "helper-text": f"${{data.price{n}}}",
                "visible": visible,
            },
        ]
    products += [
        {
            "type": "TextBody",
            "text": "Tenemos más productos. Para pedir otro, escríbenos al contacto que viene en el mensaje.",
            "visible": "${data.more_visible}",
        },
        {"type": "TextCaption", "text": "${data.fee}"},
        _go_to("DELIVERY"),
    ]

    # Se arma aquí, en la última pantalla: lee cada campo de la suya.
    answer = {"token": _data("token")}
    answer |= {name: f"${{screen.{ENTRY_SCREEN}.form.{name}}}" for name in slot_names()}
    if new_customer:
        answer |= {name: f"${{screen.DELIVERY.form.{name}}}" for name in ("date", "window")}
        answer |= {name: f"${{form.{name}}}" for name in ("name", "address", "commune", "notices")}
    else:
        answer |= {name: f"${{form.{name}}}" for name in ("date", "window")}

    last = {"terminal": True, "success": True}
    screens = [
        _screen(
            ENTRY_SCREEN,
            f"Tu pedido (1 de {steps})",
            "products_form",
            "${data.quantities}",
            products,
            data=_entry_data(new_customer),
        ),
        _screen(
            "DELIVERY",
            f"Entrega (2 de {steps})",
            "delivery_form",
            _data("delivery"),
            [
                {
                    "type": "DatePicker",
                    "name": "date",
                    "label": "Fecha de entrega",
                    "required": True,
                    "min-date": _data("min_date"),
                    "max-date": _data("max_date"),
                },
                {
                    "type": "RadioButtonsGroup",
                    "name": "window",
                    "label": "Horario",
                    "required": True,
                    "data-source": _data("windows"),
                },
                _go_to("CUSTOMER") if new_customer else _send(answer),
            ],
            **({} if new_customer else last),
        ),
    ]
    if new_customer:
        screens.append(
            _screen(
                "CUSTOMER",
                "Tus datos (3 de 3)",
                "customer_form",
                _data("customer"),
                [
                    {
                        "type": "TextInput",
                        "name": "name",
                        "label": "Nombre y apellido",
                        "input-type": "text",
                        "required": True,
                        "max-chars": "120",
                    },
                    {
                        "type": "TextInput",
                        "name": "address",
                        "label": "Dirección",
                        "input-type": "text",
                        "required": True,
                        "max-chars": "200",
                        "helper-text": "Calle y número, y el departamento si corresponde.",
                    },
                    {
                        "type": "RadioButtonsGroup",
                        "name": "commune",
                        "label": "Comuna",
                        "required": True,
                        "data-source": COMMUNES,
                    },
                    {"type": "OptIn", "name": "notices", "label": OPT_IN_LABEL, "required": False},
                    _send(answer),
                ],
                **last,
            )
        )
    return {"version": VERSION, "screens": screens}


def files() -> dict[Path, str]:
    """Contenido de cada archivo que se pega en el Builder de Meta."""
    flows = {"pedido": build(new_customer=False), "pedido_cliente_nuevo": build(new_customer=True)}
    return {
        FLOWS_DIR / f"{name}.json": json.dumps(flow, ensure_ascii=False, indent=2) + "\n"
        for name, flow in flows.items()
    }
