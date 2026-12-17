import json

import pytest

from avac_diag.privacy import Guardia
from avac_diag.reader import Lector, SesionExpirada, leer_aula
from conftest import CURSO, INSTANCIA, TransporteFalso, leer, rutas_por_defecto


def _modulos(aula):
    return {m["cmid"]: m for s in aula["secciones"] for m in s["modulos"]}


def test_estructura(aula):
    assert aula["version"] == 1
    assert aula["instancia"] == INSTANCIA
    assert [s["numero"] for s in aula["secciones"]] == [0, 1, 2, 3]
    assert aula["secciones"][3]["visible"] is False
    assert len(_modulos(aula)) == 5
    assert aula["curso"]["nombre"] == "Curso de ejemplo"
    assert aula["curso"]["finalizacion_habilitada"] is True
    assert aula["curso"]["ajustes"]["hiddensections"] == "1"


def test_campos_de_disenio(aula):
    for clave in ("version", "leido", "instancia", "curso", "secciones", "libro", "banco", "actividad_curso", "avisos"):
        assert clave in aula
    s = aula["secciones"][1]
    for clave in ("numero", "nombre", "visible", "resumen_html", "resumen_texto", "restriccion", "modulos"):
        assert clave in s
    m = s["modulos"][0]
    for clave in ("cmid", "tipo", "nombre", "visible", "descripcion_html", "descripcion_texto", "finalizacion",
                  "restriccion", "calificacion", "ajustes", "rubrica", "cuestionario"):
        assert clave in m


def test_detalles_de_modulos(aula):
    m = _modulos(aula)
    tarea = m[1003]
    assert tarea["finalizacion"] == {"modo": 2, "condiciones": ["view", "submit"]}
    assert tarea["calificacion"]["metodo"] == "rubric"
    assert tarea["calificacion"]["maxima"] == 10
    assert tarea["calificacion"]["categoria"] == "Actividades de aprendizaje"
    assert len(tarea["rubrica"]["criterios"]) == 2
    assert tarea["rubrica"]["criterios"][0]["niveles"][2]["puntos"] == 4
    assert "Para qué" in tarea["descripcion_texto"]

    foro = m[1004]
    assert foro["finalizacion"]["condiciones"] == ["posts:2"]
    assert json.loads(foro["restriccion"]["json"])["c"][0]["cm"] == 1003
    assert "Tarea 1" in foro["restriccion"]["texto"]
    assert foro["calificacion"]["maxima"] == 5

    quiz = m[1005]
    assert [p["tipo"] for p in quiz["cuestionario"]["preguntas"]] == ["multichoice", "truefalse", "random"]
    assert len(quiz["cuestionario"]["retro_global"]) == 2
    assert quiz["calificacion"]["maxima"] == 10
    assert m[1002]["finalizacion"]["modo"] == 0


def test_seccion_restringida_y_resumenes(aula):
    assert "Logros de aprendizaje" in aula["secciones"][1]["resumen_texto"]
    assert aula["secciones"][2]["restriccion"]["texto"].startswith("No disponible")
    assert aula["secciones"][1]["restriccion"] is None


def test_pagina_fallida_va_a_avisos(aula):
    assert any("cmid 1001" in a for a in aula["avisos"])
    assert _modulos(aula)[1001]["detalle_leido"] is False
    # The label still has its content from the course page.
    assert "Presentación" in _modulos(aula)[1001]["descripcion_texto"]


def test_libro_banco_actividad(aula):
    cats = aula["libro"]["categorias"]
    assert [c["nombre"] for c in cats if not c["raiz"]] == ["Actividades de aprendizaje", "Evaluación"]
    assert cats[1]["peso"] == 60
    assert {c["nombre"]: c["preguntas"] for c in aula["banco"]["categorias"]}["Unidad 1"] == 8
    assert aula["actividad_curso"][0] == {"cmid": 1002, "nombre": "Guía del curso", "vistas": 12,
                                          "ultimo_acceso_relativo": "2 semanas 1 día"}


def test_privacidad_de_la_salida(aula):
    texto = json.dumps(aula, ensure_ascii=False)
    assert "@" not in texto
    assert "0102030405" not in texto
    assert "Persona Ficticia" not in texto  # side block is never read
    assert "FAKESESSKEY1" not in texto
    assert "987654321" not in texto  # draft item ids are not copied


def test_solo_urls_permitidas(transporte, aula):
    g = Guardia(INSTANCIA, CURSO)
    g.cmids = {1001, 1002, 1003, 1004, 1005}
    g.contextos = {6003}
    for metodo, url in transporte.pedidas:
        if metodo == "GET":
            g.verificar(url)
    assert not any("/user/" in u or "/report/log" in u for _, u in transporte.pedidas)


def test_limite():
    t = TransporteFalso(rutas_por_defecto())
    aula = leer_aula(Lector(Guardia(INSTANCIA, CURSO), t, pausa=0, registro=lambda m: None), limite=2)
    assert sum(1 for s in aula["secciones"] for m in s["modulos"] if m["detalle_leido"]) == 1  # label failed
    assert any("--limite 2" in a for a in aula["avisos"])
    assert not any("modedit.php?update=1005" in u for _, u in t.pedidas)


def test_sesion_expirada():
    t = TransporteFalso(rutas_por_defecto(),
                        redirecciones={f"{INSTANCIA}/course/view.php?id=777": f"{INSTANCIA}/login/index.php"})
    with pytest.raises(SesionExpirada):
        leer_aula(Lector(Guardia(INSTANCIA, CURSO), t, pausa=0, registro=lambda m: None))


def test_pagina_de_login_detectada():
    rutas = rutas_por_defecto()
    rutas[f"{INSTANCIA}/course/view.php?id=777"] = leer("login.html")
    with pytest.raises(SesionExpirada):
        leer_aula(Lector(Guardia(INSTANCIA, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None))


def test_redireccion_a_ruta_prohibida_no_se_sigue():
    t = TransporteFalso(rutas_por_defecto(),
                        redirecciones={f"{INSTANCIA}/grade/edit/tree/index.php?id=777":
                                       f"{INSTANCIA}/grade/report/grader/index.php?id=777"})
    aula = leer_aula(Lector(Guardia(INSTANCIA, CURSO), t, pausa=0, registro=lambda m: None))
    assert aula["libro"] is None
    assert any("bloqueada" in a for a in aula["avisos"])
    assert not any("grade/report" in u for _, u in t.pedidas)


def test_sin_ajax_usa_la_pagina_del_curso():
    rutas = rutas_por_defecto()
    del rutas["AJAX"]
    aula = leer_aula(Lector(Guardia(INSTANCIA, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None))
    assert any("core_courseformat_get_state" in a for a in aula["avisos"])
    mods = _modulos(aula)
    assert mods[1003]["tipo"] == "assign"
    assert mods[1003]["calificacion"]["metodo"] == "rubric"


def test_libro_y_banco_con_marcado_cambiado_quedan_sin_leer():
    from pathlib import Path

    from avac_diag.evaluate import cargar_criterios, evaluar

    rutas = rutas_por_defecto()
    cambiado = '<div id="region-main"><div class="new-markup"></div></div>'
    rutas[f"{INSTANCIA}/grade/edit/tree/index.php?id=777"] = cambiado
    rutas[f"{INSTANCIA}/question/edit.php?courseid=777"] = cambiado
    rutas[f"{INSTANCIA}/question/bank/managecategories/category.php?courseid=777"] = cambiado
    aula = leer_aula(Lector(Guardia(INSTANCIA, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None))
    assert aula["libro"] is None and aula["banco"] is None
    assert any("libro" in a.lower() and "no se encontró" in a.lower() for a in aula["avisos"])
    criterios = cargar_criterios(Path(__file__).resolve().parents[1] / "criterios" / "criterios.yaml")
    estados = {r["id"]: r["estado"] for r in evaluar(aula, criterios)["resultados"]}
    # The data could not be read: «no_verificable» (review by hand), never «no_aplica» or «no_cumple».
    assert estados["S5-01"] == "no_verificable" and estados["S4-01"] == "no_verificable"


def test_banco_usa_la_pagina_de_categorias_si_question_edit_cambio():
    rutas = rutas_por_defecto()
    rutas[f"{INSTANCIA}/question/edit.php?courseid=777"] = '<div id="region-main"></div>'
    rutas[f"{INSTANCIA}/question/bank/managecategories/category.php?courseid=777"] = (
        '<div id="region-main"><ul><li class="list_item" data-categoryid="5"><a>Unidad 1</a>'
        '<span class="questioncount badge">7</span></li></ul></div>')
    aula = leer_aula(Lector(Guardia(INSTANCIA, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None))
    assert aula["banco"]["categorias"][0]["nombre"] == "Unidad 1"


def test_pagina_del_curso_con_marcado_cambiado():
    from avac_diag.primitives import secciones_con_resumen

    rutas = rutas_por_defecto()
    rutas[f"{INSTANCIA}/course/view.php?id=777"] = (
        '<script>M.cfg = {"sesskey":"FAKESESSKEY1"};</script><div id="region-main"><div class="nuevo"></div></div>')
    aula = leer_aula(Lector(Guardia(INSTANCIA, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None))
    assert any("course/view.php" in a for a in aula["avisos"])
    assert all(s["resumen_texto"] is None for s in aula["secciones"])
    med = secciones_con_resumen(aula)
    assert med.ratio is None and med.sin_datos and "No se pudo leer el resumen" in med.evidencia[-1]


def test_sin_pagina_ni_ajax_no_hay_estructura():
    from avac_diag.reader import PaginaNoDisponible

    rutas = rutas_por_defecto()
    del rutas["AJAX"]
    rutas[f"{INSTANCIA}/course/view.php?id=777"] = '<div id="region-main"></div>'
    with pytest.raises(PaginaNoDisponible):
        leer_aula(Lector(Guardia(INSTANCIA, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None))
