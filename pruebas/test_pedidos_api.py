"""Pedidos + Pagos + SQLite reales, sin interfaz grafica.

Aquí no hay dobles: Pedidos llama al Pagos real dentro de Docker y escribe en la
base real. Cada prueba verifica el resultado en tres lugares: la respuesta de
Pedidos, el archivo SQLite y la consulta GET de Pedidos.
"""
import uuid

import pytest


# --- CP-11 a CP-13 -------------------------------------------------------------
# Una prueba que se ejecuta 3 veces, una por tarjeta, creando un pedido en Pedidos:
#   CP-11 5500 -> 201 y APROBADO
#   CP-12 0000 -> 201 y RECHAZADO
#   CP-13 9999 -> 201 y ERROR (Pagos respondió 500, pero el pedido igual se guarda)
@pytest.mark.parametrize(
    "tarjeta, estado_esperado",
    [("5500", "APROBADO"), ("0000", "RECHAZADO"), ("9999", "ERROR")],
    ids=["aprobado", "rechazado", "error"],
)
def test_pedido_se_guarda_con_el_estado_del_pago(api_pedidos, consultar_bd, tarjeta, estado_esperado):
    # Usuario único (sufijo aleatorio) para encontrar este pedido sin depender de otras pruebas.
    usuario = f"api-{estado_esperado.lower()}-{uuid.uuid4().hex[:6]}"

    # 1) La respuesta de Pedidos.
    r = api_pedidos.post("/pedidos", data={"usuario": usuario, "costo": 1800, "tarjeta": tarjeta})

    assert r.status == 201
    pedido = r.json()
    assert pedido["estado_pago"] == estado_esperado

    # 2) Lo que quedó guardado en SQLite (leído directamente del archivo).
    fila = consultar_bd("SELECT * FROM pedidos WHERE id = ?", (pedido["id"],))
    assert fila is not None, "El pedido no quedo guardado en SQLite"
    assert fila["usuario"] == usuario
    assert fila["estado_pago"] == estado_esperado

    # 3) Lo que devuelve Pedidos al consultar ese pedido por su id.
    assert api_pedidos.get(f"/pedidos/{pedido['id']}").json()["estado_pago"] == estado_esperado


# ---------------------------------------------------------------------------
# PRÁCTICA (CP-25 a CP-28). Reemplace cada pytest.skip por la prueba.
# Use como guía la prueba de arriba (api_pedidos y consultar_bd).
# ---------------------------------------------------------------------------

def test_cp25_el_detalle_se_guarda_igual(api_pedidos, consultar_bd):
    """CP-25 (fácil). Con las tarjetas 5500, 0000 y 9999 (recorridas dentro de la prueba).

    Esperado: el "detalle" de la respuesta es igual al de SQLite, y vale:
    5500 -> empieza con "Autorización "; 0000 -> "Fondos insuficientes";
    9999 -> "Pagos respondió HTTP 500".
    """
    casos = {"5500": None, "0000": "Fondos insuficientes", "9999": "Pagos respondió HTTP 500"}
    for tarjeta, detalle_esperado in casos.items():
        r = api_pedidos.post("/pedidos", data={"usuario": f"cp25-{uuid.uuid4().hex[:6]}",
                                               "costo": 1000, "tarjeta": tarjeta})
        assert r.status == 201
        pedido = r.json()
        fila = consultar_bd("SELECT * FROM pedidos WHERE id = ?", (pedido["id"],))

        assert fila["detalle"] == pedido["detalle"]               # respuesta y base coinciden
        if detalle_esperado is None:
            assert pedido["detalle"].startswith("Autorización ")
        else:
            assert pedido["detalle"] == detalle_esperado


def test_cp26_el_costo_con_decimales_llega_intacto(api_pedidos, consultar_bd):
    """CP-26 (fácil). Cree un pedido con costo 2500.75.

    Esperado: 2500.75 en la respuesta, en GET /pedidos/{id} y en SQLite
    (sin redondeo ni conversión a entero).
    """
    r = api_pedidos.post("/pedidos", data={"usuario": f"cp26-{uuid.uuid4().hex[:6]}",
                                           "costo": 2500.75, "tarjeta": "5500"})
    assert r.status == 201
    pedido = r.json()

    assert pedido["costo"] == 2500.75
    assert api_pedidos.get(f"/pedidos/{pedido['id']}").json()["costo"] == 2500.75
    assert consultar_bd("SELECT costo FROM pedidos WHERE id = ?", (pedido["id"],))["costo"] == 2500.75


def test_cp27_datos_invalidos_no_se_guardan(api_pedidos, consultar_bd):
    """CP-27 (fácil). Envíe un pedido con costo 0 y otro con tarjeta "12", cada uno con un usuario único.

    Esperado: HTTP 422 en ambos y ningún registro en SQLite para esos usuarios.
    """
    invalidos = [
        {"usuario": f"cp27-costo-{uuid.uuid4().hex[:6]}", "costo": 0, "tarjeta": "5500"},
        {"usuario": f"cp27-tarjeta-{uuid.uuid4().hex[:6]}", "costo": 1000, "tarjeta": "12"},
    ]
    for datos in invalidos:
        r = api_pedidos.post("/pedidos", data=datos)
        assert r.status == 422
        assert consultar_bd("SELECT * FROM pedidos WHERE usuario = ?", (datos["usuario"],)) is None


def test_cp28_el_listado_trae_lo_mas_reciente_primero(api_pedidos):
    """CP-28 (medio). Cree dos pedidos seguidos y luego llame a GET /pedidos.

    Esperado: HTTP 200, aparecen ambos y el segundo creado va antes que el primero.
    Ojo: la base ya tiene pedidos de otras pruebas; compare posiciones relativas,
    no el tamaño de la lista.
    """
    r1 = api_pedidos.post("/pedidos", data={"usuario": f"cp28-a-{uuid.uuid4().hex[:6]}",
                                            "costo": 1000, "tarjeta": "5500"})
    r2 = api_pedidos.post("/pedidos", data={"usuario": f"cp28-b-{uuid.uuid4().hex[:6]}",
                                            "costo": 1000, "tarjeta": "5500"})
    primero, segundo = r1.json()["id"], r2.json()["id"]

    r = api_pedidos.get("/pedidos")
    assert r.status == 200
    ids = [p["id"] for p in r.json()]
    assert primero in ids and segundo in ids
    assert ids.index(segundo) < ids.index(primero)                # el más reciente va primero