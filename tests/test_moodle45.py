"""Regression tests built from sanitized snippets of real AVAC (Moodle 4.5) pages."""

import json
from pathlib import Path

from avac_diag import parsers
from avac_diag.html_utils import contexto_id
from avac_diag.primitives import banco_con_categorias, modulos_con_finalizacion

M45 = Path(__file__).parent / "fixtures" / "moodle45"


def leer(nombre):
    return (M45 / nombre).read_text(encoding="utf-8")


def test_estado_usa_el_nombre_del_plugin_y_no_el_nombre_visible():
    datos = {"course": {"id": 1}, "section": [{"id": 1, "number": 0, "cmlist": [5]}],
             "cm": [{"id": 5, "name": "Avisos", "modname": "Foro", "module": "forum", "plugin": "mod_forum",
                     "sectionid": 1}]}
    est = parsers.parsear_estado([{"error": False, "data": json.dumps(datos)}])
    assert est["modulos"][5]["tipo"] == "forum"
    assert est["modulos"][5]["tipo_nombre"] == "Foro"


def test_finalizacion_bloqueada_en_tarea():
    d = parsers.parsear_modedit(leer("modedit_tarea_bloqueada.html"))
    assert d["ajustes"]["completion"] == "2"
    assert d["finalizacion"] == {"modo": 2, "condiciones": ["submit"]}
    assert "course" not in d["ajustes"] and "introeditor[itemid]" not in d["ajustes"]
    assert contexto_id(leer("modedit_tarea_bloqueada.html")) == 7001
    assert parsers.areas_calificacion_avanzada("assign", d["ajustes"]) == [("mod_assign", "submissions")]


def test_finalizacion_sin_campo_completion_se_deriva():
    assert parsers.finalizacion_desde_ajustes({"completionsubmit": "1", "completionview": "0"}) == \
        {"modo": 2, "condiciones": ["submit"]}
    assert parsers.finalizacion_desde_ajustes({"completionview": "0"}) == {"modo": 0, "condiciones": []}


def test_foro_calificacion_completa_y_valoraciones():
    d = parsers.parsear_modedit(leer("modedit_foro_bloqueado.html"))
    assert d["finalizacion"] == {"modo": 2, "condiciones": ["posts:1", "discussions:1", "replies:2"]}
    cal = parsers.calificacion_desde_ajustes("forum", d["ajustes"], d["etiquetas"])
    assert cal["maxima"] == 10 and cal["metodo"] == "simple"
    assert cal["categoria"] == "Aprendizaje colaborativo"
    assert cal["aprobacion"] == "6,00"
    val = parsers.valoraciones_foro(d["ajustes"], d["etiquetas"])
    assert val == {"agregacion": "Promedio de calificaciones", "tipo": "point", "maxima": 5.0,
                   "escala": None, "categoria": "Sin categorizar"}


def test_cuestionario_bloqueado():
    d = parsers.parsear_modedit(leer("modedit_cuestionario_bloqueado.html"))
    assert d["finalizacion"] == {"modo": 2, "condiciones": ["grade"]}
    cal = parsers.calificacion_desde_ajustes("quiz", d["ajustes"], d["etiquetas"])
    assert cal["maxima"] == 10 and cal["categoria"] == "Aprendizaje autónomo"
    assert d["retro_global"] == [{"desde": "70%", "texto": "Muy bien. Continúe con la unidad 2."},
                                 {"desde": None, "texto": "Repase la lectura 1."}]
    assert d["revision"]["attempt"] == ["during", "immediately"]
    assert d["revision"]["overallfeedback"] == ["open"]
    assert "quizpassword" not in d["ajustes"]
    assert "filemanager_sebconfigfile" not in d["ajustes"]
    assert "tags" not in d["ajustes"]


def test_taller_radio_manda_sobre_casillas():
    d = parsers.parsear_modedit(leer("modedit_taller.html"))
    assert d["finalizacion"] == {"modo": 0, "condiciones": []}
    cal = parsers.calificacion_desde_ajustes("workshop", d["ajustes"], d["etiquetas"])
    assert cal["maxima"] == 80 and cal["metodo"] == "rubric" and cal["maxima_evaluacion"] == 20


def test_rubrica_con_estado_y_opciones():
    r = parsers.parsear_definicion_calificacion(leer("gestion_rubrica.html"))
    assert r["metodo"] == "rubric"
    assert r["nombre"] == "Rúbrica: revisión del equipo"
    assert r["estado"] == "Listo para su uso"
    assert r["descripcion"] == "Tres criterios con cuatro niveles."
    assert [n["puntos"] for n in r["criterios"][0]["niveles"]] == [1, 2, 3, 4]
    assert r["criterios"][0]["descripcion"] == "Revisión de la lista"
    assert r["opciones"]["alwaysshowdefinition"] is True
    assert r["opciones"]["enableremarks"] is False
    assert r["opciones"]["sortlevelsasc"] == "Ascendente por número de puntos"


def test_guia_de_evaluacion_real():
    g = parsers.parsear_definicion_calificacion(leer("gestion_guia.html"))
    assert g["metodo"] == "guide" and g["estado"] == "Listo para su uso"
    assert g["criterios"] == [{"nombre": "Carpetas clave",
                               "descripcion": "Lista las carpetas y explica su importancia.",
                               "descripcion_evaluadores": "Verifique que sean carpetas reales.",
                               "maxima": 3.0}]


def test_preguntas_aleatorias():
    q = parsers.parsear_edicion_cuestionario(leer("cuestionario_edicion.html"))
    assert q["calificacion_maxima"] == 10
    assert q["preguntas"][0] == {"tipo": "truefalse", "puntos": 1.0, "aleatoria": False,
                                 "nombre": "P1 Confidencialidad"}
    assert q["preguntas"][1]["aleatoria"] is True
    assert q["preguntas"][1]["categoria"] == "U2 Respaldos"
    assert q["preguntas"][1]["puntos"] == 2


def test_libro_con_agregacion_y_maximos():
    libro = parsers.parsear_libro(leer("libro.html"))
    raiz, practica = libro["categorias"]
    assert raiz["raiz"] and raiz["agregacion"] == "Suma" and raiz["maxima"] == 100
    assert raiz["opciones"] == ["Excluir calificaciones vacías"]
    assert practica == {"nombre": "Práctica", "peso": 60.0, "maxima": 60.0, "agregacion": "Media de calificaciones",
                        "opciones": [], "nivel": 2, "raiz": False,
                        "items": [{"nombre": "Práctica: revisión del equipo", "cmid": 2001, "peso": None,
                                   "maxima": 10.0}]}
    assert raiz["items"] == [{"nombre": "Caso: correo sospechoso", "cmid": 2005, "peso": 40.0, "maxima": 100.0}]


def test_banco_con_contextos():
    cats = parsers.parsear_banco(leer("banco.html"))
    por_nombre = {c["nombre"]: c for c in cats}
    assert por_nombre["U2 Respaldos"] == {"nombre": "U2 Respaldos", "preguntas": 8, "contexto": "curso", "id": "5"}
    assert por_nombre["Compartida del programa"]["contexto"] == "categoria"
    assert por_nombre["Por defecto en Sistema"]["contexto"] == "sistema"
    assert not any(c["nombre"].startswith("Superior") for c in cats)
    med = banco_con_categorias({"banco": {"categorias": cats}}, minimo=4)
    # Only the course's own categories count: Ejemplos, U1, U2 (not «Por defecto», not shared ones).
    assert med.ratio == 0.75


def test_restriccion_sin_mostrar_mas():
    vista = parsers.parsear_vista_curso(leer("seccion_restringida.html"))
    assert vista["secciones"]["num:2"]["restriccion_texto"] == \
        "No disponible hasta que: La actividad Práctica: revisión del equipo esté marcada como realizada"
    assert vista["modulos"][2003]["restriccion_texto"] == \
        "No disponible hasta que: La actividad Lectura esté marcada como realizada"


def test_primitiva_finalizacion_cuenta_modos_derivados():
    aula = {"secciones": [{"numero": 1, "visible": True, "modulos": [
        {"cmid": 1, "tipo": "assign", "nombre": "A", "visible": True,
         "finalizacion": parsers.finalizacion_desde_ajustes({"completion": "2", "completionsubmit": "1"})},
        {"cmid": 2, "tipo": "forum", "nombre": "F", "visible": True,
         "finalizacion": parsers.finalizacion_desde_ajustes({"completionpostsenabled": "1", "completionposts": "2"})},
        {"cmid": 3, "tipo": "page", "nombre": "P", "visible": True,
         "finalizacion": parsers.finalizacion_desde_ajustes({"completion": "0"})},
    ]}]}
    med = modulos_con_finalizacion(aula, tipos=["assign", "forum", "page"])
    assert (med.aplicables, med.cumplen) == (3, 2)


def test_fechas_compactadas():
    from avac_diag.html_utils import compactar_fechas

    v = compactar_fechas({"duedate[day]": "17", "duedate[month]": "12", "duedate[year]": "2026", "duedate[hour]": "9",
                          "duedate[minute]": "5", "duedate[enabled]": "1",
                          "cutoffdate[day]": "1", "cutoffdate[month]": "1", "cutoffdate[year]": "2027",
                          "cutoffdate[enabled]": "0",
                          "timelimit[number]": "0", "timelimit[enabled]": "0"})
    assert v == {"duedate": "2026-12-17 09:05", "cutoffdate": "desactivada",
                 "timelimit[number]": "0", "timelimit[enabled]": "0"}


def test_ocultos_solo_si_son_ajustes():
    d = parsers.parsear_modedit(leer("modedit_cuestionario_bloqueado.html"))
    assert d["ajustes"]["grade"] == "10"
    assert "boundary_repeats" not in d["ajustes"]
