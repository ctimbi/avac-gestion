import json

import pytest

from avac_diag.privacy import Guardia, RutaNoPermitida, limpiar, limpiar_texto

B = "https://avac.example.edu/demo"


@pytest.fixture
def g():
    guardia = Guardia(B, 777)
    guardia.cmids = {1003, 1005}
    guardia.contextos = {6003}
    return guardia


def ajax(curso=777, metodo="core_courseformat_get_state"):
    return json.dumps([{"index": 0, "methodname": metodo, "args": {"courseid": curso}}])


@pytest.mark.parametrize("url", [
    f"{B}/course/view.php?id=777",
    f"{B}/course/edit.php?id=777",
    f"{B}/course/completion.php?id=777",
    f"{B}/course/modedit.php?update=1003",
    f"{B}/grade/edit/tree/index.php?id=777",
    f"{B}/grade/grading/manage.php?contextid=6003&component=mod_assign&area=submissions",
    f"{B}/question/edit.php?courseid=777",
    f"{B}/question/banks.php?courseid=777",
    f"{B}/question/bank/managecategories/category.php?courseid=777",
    f"{B}/mod/quiz/edit.php?cmid=1005",
    f"{B}/mod/lesson/edit.php?id=1005",
    f"{B}/report/outline/index.php?id=777",
])
def test_permitidas(g, url):
    g.verificar(url)


@pytest.mark.parametrize("url", [
    f"{B}/user/index.php?id=777",
    f"{B}/user/profile.php?id=5",
    f"{B}/report/log/index.php?id=777",
    f"{B}/report/outline/user.php?id=5&course=777&mode=outline",
    f"{B}/report/participation/index.php?id=777",
    f"{B}/report/completion/index.php?course=777",
    f"{B}/grade/report/grader/index.php?id=777",
    f"{B}/grade/report/user/index.php?id=777",
    f"{B}/mod/forum/view.php?id=1004",
    f"{B}/mod/forum/discuss.php?d=1",
    f"{B}/mod/assign/view.php?id=1003&action=grading",
    f"{B}/mod/quiz/report.php?id=1005&mode=overview",
    f"{B}/message/index.php",
    f"{B}/enrol/users.php?id=777",
    f"{B}/my/",
    f"{B}/course/view.php?id=668",
    f"{B}/course/edit.php?id=668",
    f"{B}/course/modedit.php?update=9999",
    f"{B}/mod/quiz/edit.php?cmid=9999",
    f"{B}/grade/grading/manage.php?contextid=1",
    f"{B}/question/edit.php?courseid=668",
    "https://otro.example.edu/demo/course/view.php?id=777",
    "http://avac.example.edu/demo/course/view.php?id=777",
    "https://avac.example.edu/otra/course/view.php?id=777",
    f"{B}/course/../user/index.php?id=777",
])
def test_prohibidas(g, url):
    with pytest.raises(RutaNoPermitida):
        g.verificar(url)


def test_excepcion_report_outline_solo_curso_y_sin_parametros_extra(g):
    g.verificar(f"{B}/report/outline/index.php?id=777")
    with pytest.raises(RutaNoPermitida):
        g.verificar(f"{B}/report/outline/index.php?id=668")
    with pytest.raises(RutaNoPermitida):
        g.verificar(f"{B}/report/outline/index.php?id=777&mode=user")
    with pytest.raises(RutaNoPermitida):
        g.verificar(f"{B}/report/outline/indexx.php?id=777")


def test_ajax_solo_get_state_del_curso(g):
    url = f"{B}/lib/ajax/service.php?sesskey=x&info=core_courseformat_get_state"
    g.verificar(url, "POST", ajax())
    with pytest.raises(RutaNoPermitida):
        g.verificar(url, "POST", ajax(curso=668))
    with pytest.raises(RutaNoPermitida):
        g.verificar(url, "POST", ajax(metodo="core_enrol_get_enrolled_users"))
    with pytest.raises(RutaNoPermitida):
        g.verificar(f"{B}/lib/ajax/service.php?sesskey=x&info=core_message_send", "POST", ajax())
    with pytest.raises(RutaNoPermitida):
        g.verificar(url, "GET")


def test_post_fuera_de_ajax_prohibido(g):
    with pytest.raises(RutaNoPermitida):
        g.verificar(f"{B}/course/modedit.php?update=1003", "POST", "x")


def test_limpiar_correos_y_cedulas():
    t = limpiar_texto("Escriba a ana.perez@example.edu o mailto:x@y.org; CI 0102030405, tel 099123456")
    assert "@" not in t
    assert "0102030405" not in t
    assert "099123456" in t  # 9 digits: not an ID number


def test_limpiar_conserva_fechas_de_restricciones():
    js = '{"op":"&","c":[{"type":"date","d":">=","t":1735689600}]}'
    assert limpiar_texto(js) == js
    assert "1735689600" not in limpiar_texto("Número 1735689600 suelto")


def test_limpiar_recursivo():
    datos = limpiar({"a": ["x@y.com", {"b": "1234567890"}], "n": 1735689600})
    assert datos == {"a": ["[correo oculto]", {"b": "[número oculto]"}], "n": 1735689600}


def test_limpiar_cedula_con_guion_y_telefonos():
    t = limpiar_texto("CI 010203040-5; cel 099 123 4567, 099-123-4567, +593 99 123 4567, (+593) 2 234 5678")
    for dato in ("010203040-5", "4567", "5678"):
        assert dato not in t
    assert limpiar_texto("Semana 2026-12-17, 3 créditos") == "Semana 2026-12-17, 3 créditos"


def test_paginas_de_moodle_selectores_estan_en_la_lista_permitida():
    from avac_diag import moodle_selectores as sel
    from avac_diag.privacy import _PAGINAS

    leidas = {valor for nombre, valor in vars(sel).items()
              if nombre.startswith("RUTA_") and nombre not in ("RUTA_AJAX", "RUTA_INICIO_SESION")}
    assert leidas <= set(_PAGINAS)
