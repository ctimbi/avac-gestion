import pytest

from avac_diag import parsers
from avac_diag.html_utils import contexto_id, es_pagina_login, mensaje_error, sesskey, texto
from conftest import leer


def test_estado_ajax():
    est = parsers.parsear_estado((__import__("conftest").MOODLE / "estado.json").read_text())
    assert [s["numero"] for s in est["secciones"]] == [0, 1, 2, 3]
    assert est["modulos"][1004]["tiene_restriccion"] is True
    assert est["secciones"][2]["cmlist"] == [1005]


def test_estado_ajax_error():
    import pytest
    with pytest.raises(ValueError):
        parsers.parsear_estado([{"error": True, "exception": {"message": "Sin permiso"}}])


def test_utilidades_html():
    html = leer("view.html")
    assert sesskey(html) == "FAKESESSKEY1"
    assert contexto_id(leer("modedit_assign.html")) == 6003
    assert es_pagina_login(leer("login.html"))
    assert not es_pagina_login(html)
    assert "No se puede encontrar" in mensaje_error(leer("error.html"))


def test_texto_bloques_e_inline():
    assert texto("<p><strong>Para</strong> qué</p><p>b</p>") == "Para qué\nb"


def test_modedit_excluye_tokens():
    d = parsers.parsear_modedit(leer("modedit_assign.html"))
    for clave in d["ajustes"]:
        assert "sesskey" not in clave and not clave.startswith("_qf__") and "itemid" not in clave
    assert "course" not in d["ajustes"]  # hidden ids are not settings


def test_calificacion_foro_con_valoraciones_desactivadas():
    d = parsers.parsear_modedit(leer("modedit_forum.html"))
    cal = parsers.calificacion_desde_ajustes("forum", d["ajustes"], d["etiquetas"])
    assert cal["metodo"] == "simple" and "areas" not in cal


def test_finalizacion_generica():
    f = parsers.finalizacion_desde_ajustes({"completion": "2", "completionview": "1", "completionrepliesenabled": "1",
                                            "completionreplies": "2", "completionexpected[enabled]": "1",
                                            "completionpassgrade": "1", "completionusegrade": "1"})
    assert f == {"modo": 2, "condiciones": ["view", "replies:2", "passgrade", "grade"]}
    manual = parsers.finalizacion_desde_ajustes({"completion": "1", "completionview": "1"})
    assert manual == {"modo": 1, "condiciones": []}
    assert parsers.finalizacion_desde_ajustes({}) is None


def test_guia_de_evaluacion():
    html = """<div id="region-main"><div class="gradingform_guide"><table><tr class="criterion">
    <td class="shortname">Argumento</td><td class="criteriondescription">Sostiene la tesis</td>
    <td class="maxscore">5</td></tr></table></div></div>"""
    d = parsers.parsear_definicion_calificacion(html)
    assert d["metodo"] == "guide"
    assert d["criterios"][0]["nombre"] == "Argumento"
    assert d["criterios"][0]["descripcion"] == "Sostiene la tesis"
    assert d["criterios"][0]["maxima"] == 5


def test_leccion():
    html = """<div id="region-main"><table class="generaltable"><thead><tr><th>Título</th></tr></thead><tbody>
    <tr><td>Inicio</td><td>Opción múltiple</td><td>Página siguiente<br>Esta página</td><td></td></tr>
    </tbody></table></div>"""
    d = parsers.parsear_edicion_leccion(html)
    assert d["paginas"] == [{"titulo": "Inicio", "tipo": "Opción múltiple",
                             "saltos": ["Página siguiente", "Esta página"]}]


def test_banco_desde_pagina_de_categorias():
    html = """<div id="region-main"><ul><li class="list_item" data-categoryid="5"><a>Unidad 1</a>
    <span class="questioncount badge">7</span></li></ul></div>"""
    assert parsers.parsear_banco(html) == [{"nombre": "Unidad 1", "preguntas": 7, "contexto": None, "id": "5"}]


# Markup changed: a page without its main anchor raises, so the reader records a
# warning and the field stays None («no se pudo leer»), never an empty result.
CAMBIADO = '<div id="region-main"><div class="new-markup"><p>Contenido</p></div></div>'


def test_vista_curso_con_marcado_cambiado():
    with pytest.raises(ValueError, match="secciones"):
        parsers.parsear_vista_curso(CAMBIADO)
    with pytest.raises(ValueError, match="region-main"):
        parsers.parsear_vista_curso("<html><body></body></html>")


def test_libro_con_marcado_cambiado():
    with pytest.raises(ValueError, match="no se encontró|No se encontró"):
        parsers.parsear_libro(CAMBIADO)
    with pytest.raises(ValueError, match="categorías"):
        parsers.parsear_libro('<div id="region-main"><table><tr><td>x</td></tr></table></div>')


def test_banco_con_marcado_cambiado():
    with pytest.raises(ValueError, match="categorías del banco"):
        parsers.parsear_banco(CAMBIADO)


def test_banco_vacio_no_es_marcado_cambiado():
    assert parsers.parsear_banco('<div id="region-main"><select name="category"></select></div>') == []
