"""Pedidos + Pagos reales: lo que Pagos responde debe llegar bien traducido a Pedidos.

PRÁCTICA (CP-21 a CP-24). Reemplace cada pytest.skip por la prueba.
Fixtures disponibles (conftest.py): api_pagos, api_pedidos y consultar_bd.
Use usuarios únicos (por ejemplo con uuid) para no depender de otras pruebas.
"""
import uuid

import pytest


def test_cp21_cada_cobro_se_registra_por_separado(api_pedidos, consultar_bd):
    """CP-21 (fácil). Cree dos pedidos seguidos con tarjeta 5500.

    Esperado: ids distintos, los dos guardados en SQLite con APROBADO, y dos
    detalles "Autorización XXXXXXXX" con códigos diferentes.
    """
    usuario = f"cp21-{uuid.uuid4().hex[:6]}"
    r1 = api_pedidos.post("/pedidos", data={"usuario": usuario, "costo": 1000, "tarjeta": "5500"})
    r2 = api_pedidos.post("/pedidos", data={"usuario": usuario, "costo": 1000, "tarjeta": "5500"})
    assert r1.status == 201 and r2.status == 201
    p1, p2 = r1.json(), r2.json()

    assert p1["id"] != p2["id"]                                   # dos registros distintos
    assert p1["detalle"].startswith("Autorización ")
    assert p2["detalle"].startswith("Autorización ")
    assert p1["detalle"] != p2["detalle"]                         # cada cobro tiene su propio código
    for p in (p1, p2):
        fila = consultar_bd("SELECT * FROM pedidos WHERE id = ?", (p["id"],))
        assert fila["estado_pago"] == "APROBADO"
        assert fila["detalle"] == p["detalle"]


def test_cp22_los_tres_estados_conviven(api_pedidos):
    """CP-22 (fácil). Cree un pedido con 5500, otro con 0000 y otro con 9999; luego GET /pedidos.

    Esperado: los tres aparecen en el listado, cada uno con su estado
    (APROBADO, RECHAZADO y ERROR), sin mezclarse.
    """
    esperados = {"5500": "APROBADO", "0000": "RECHAZADO", "9999": "ERROR"}
    ids = {}
    for tarjeta, estado in esperados.items():
        r = api_pedidos.post("/pedidos", data={"usuario": f"cp22-{uuid.uuid4().hex[:6]}",
                                               "costo": 1000, "tarjeta": tarjeta})
        assert r.status == 201
        ids[r.json()["id"]] = estado

    r = api_pedidos.get("/pedidos")
    assert r.status == 200
    listado = {p["id"]: p["estado_pago"] for p in r.json()}
    for pedido_id, estado in ids.items():
        assert listado[pedido_id] == estado


def test_cp23_un_rechazo_no_es_un_error(api_pagos, api_pedidos):
    """CP-23 (fácil). Con las tarjetas 0000 y 9999, llame primero a Pagos directo y luego a Pedidos.

    Esperado: Pagos responde 200 (rechazo) y 500 (error); Pedidos responde 201
    en ambos casos, con RECHAZADO y ERROR respectivamente.
    """
    # Pagos directo: un rechazo es 200, un error es 500.
    assert api_pagos.post("/pagos", data={"monto": 1000, "tarjeta": "0000"}).status == 200
    assert api_pagos.post("/pagos", data={"monto": 1000, "tarjeta": "9999"}).status == 500

    # Pedidos: en ambos casos crea el pedido (201) y solo cambia el estado.
    for tarjeta, estado in (("0000", "RECHAZADO"), ("9999", "ERROR")):
        r = api_pedidos.post("/pedidos", data={"usuario": f"cp23-{uuid.uuid4().hex[:6]}",
                                               "costo": 1000, "tarjeta": tarjeta})
        assert r.status == 201
        assert r.json()["estado_pago"] == estado


def test_cp24_pedidos_traduce_lo_que_responde_pagos(api_pagos, api_pedidos):
    """CP-24 (medio). Con las tarjetas 5500, 0000, 1234 y 9999: llame a Pagos directo y luego cree el pedido.

    Esperado: el estado de Pedidos es la traducción de lo que respondió Pagos:
      - Pagos 200 con APROBADO  -> APROBADO y detalle que empieza con "Autorización ".
      - Pagos 200 con RECHAZADO -> RECHAZADO y detalle igual al "motivo" de Pagos.
      - Pagos con código 5xx    -> ERROR y detalle "Pagos respondió HTTP <código>".
    """
    for tarjeta in ("5500", "0000", "1234", "9999"):
        rp = api_pagos.post("/pagos", data={"monto": 1000, "tarjeta": tarjeta})
        r = api_pedidos.post("/pedidos", data={"usuario": f"cp24-{uuid.uuid4().hex[:6]}",
                                               "costo": 1000, "tarjeta": tarjeta})
        assert r.status == 201
        pedido = r.json()

        if rp.status >= 500:
            assert pedido["estado_pago"] == "ERROR"
            assert pedido["detalle"] == f"Pagos respondió HTTP {rp.status}"
        elif rp.json()["estado"] == "APROBADO":
            assert pedido["estado_pago"] == "APROBADO"
            assert pedido["detalle"].startswith("Autorización ")
        else:
            assert pedido["estado_pago"] == "RECHAZADO"
            assert pedido["detalle"] == rp.json()["motivo"]