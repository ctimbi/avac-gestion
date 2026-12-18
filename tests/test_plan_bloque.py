"""Syllabus from the «Documentos Académicos» block, and its units table."""

import base64
import json

import pytest

from avac_diag.html_utils import docs_academicos
from avac_diag.plan import NOMBRE_BLOQUE, buscar_plan
from avac_diag.privacy import AJAX_PROGRAMA, Guardia, RutaNoPermitida
from avac_diag.ra import _columnas, _ra_de_unidad
from avac_diag.reader import Lector, Respuesta
from conftest import TransporteFalso
from fpdf_min import pdf_con_texto

B = "https://avac.example.edu/grado68"
CURSO = 2829
PDF_RA = pdf_con_texto(["PROGRAMA ANALITICO", "Resultados de aprendizaje", "RA1: Analiza casos.", "CONTENIDOS"])
VISTA = ('<html><script>M.cfg = {"sesskey":"k1"};</script>'
         "require(['block_academicdocs/academicdocs'], function(amd) {amd.init(\"402860\", \"docente@ups.edu.ec\");"
         "});</html>")
SERVICIO = f"{B}/lib/ajax/service.php?sesskey=k1&info={AJAX_PROGRAMA}"


class _Transporte(TransporteFalso):
    def __init__(self, rutas, respuesta_servicio):
        super().__init__(rutas)
        self.respuesta = respuesta_servicio
        self.cuerpos: list[str] = []

    def post(self, url, cuerpo):
        self.pedidas.append(("POST", url))
        self.cuerpos.append(cuerpo)
        return Respuesta(200, self.respuesta)


def _respuesta(pdf: bytes) -> str:
    return json.dumps([{"error": False, "data": {"message": "", "pdf": base64.b64encode(pdf).decode(),
                                                  "filetype": "pdf"}}])


def _lector(rutas, respuesta):
    t = _Transporte(rutas, respuesta)
    return Lector(Guardia(B, CURSO), t, pausa=0, registro=lambda m: None), t


def test_lee_los_datos_del_bloque():
    assert docs_academicos(VISTA) == ("402860", "docente@ups.edu.ec")
    assert docs_academicos("<html></html>") is None


def test_descarga_el_programa_del_bloque(tmp_path):
    lector, t = _lector({f"{B}/course/view.php?id={CURSO}": VISTA}, _respuesta(PDF_RA))
    info = buscar_plan(lector, {"secciones": []}, tmp_path)
    assert info["estado"] == "descargado"
    assert info["modulo"] == {"cmid": None, "nombre": NOMBRE_BLOQUE, "seccion": None, "tipo": "bloque"}
    assert (tmp_path / "plan_analitico.pdf").read_bytes() == PDF_RA
    assert t.pedidas == [("GET", f"{B}/course/view.php?id={CURSO}"), ("POST", SERVICIO)]
    llamada = json.loads(t.cuerpos[0])[0]
    assert llamada == {"index": 0, "methodname": AJAX_PROGRAMA,
                       "args": {"shortname": "402860", "email": "docente@ups.edu.ec"}}
    # The e-mail is only sent to the AVAC: it is never written to aula.json.
    assert "docente@" not in json.dumps(info)


def test_error_del_bloque_se_informa_y_sigue_con_los_modulos(tmp_path):
    error = json.dumps([{"error": True, "exception": {"message": "Detectado valor de parámetro no válido"}}])
    lector, _ = _lector({f"{B}/course/view.php?id={CURSO}": VISTA}, error)
    info = buscar_plan(lector, {"secciones": []}, tmp_path)
    assert info["estado"] == "no_encontrado"
    assert any("Documentos Académicos" in a and "no válido" in a for a in info["avisos"])


def test_el_bloque_debe_entregar_un_pdf(tmp_path):
    lector, _ = _lector({f"{B}/course/view.php?id={CURSO}": VISTA}, _respuesta(b"<html>no</html>"))
    info = buscar_plan(lector, {"secciones": []}, tmp_path)
    assert info["estado"] == "no_encontrado"
    assert not list(tmp_path.glob("plan_analitico.*"))


@pytest.mark.parametrize("args", [
    {"shortname": "999999", "email": "docente@ups.edu.ec"},  # another course
    {"shortname": "402860", "email": "otra@ups.edu.ec"},      # another person
    {"shortname": "402860", "email": "docente@ups.edu.ec", "extra": 1},
])
def test_la_guardia_solo_permite_el_programa_de_este_curso(args):
    g = Guardia(B, CURSO)
    g.docs_academicos = ("402860", "docente@ups.edu.ec")
    cuerpo = json.dumps([{"index": 0, "methodname": AJAX_PROGRAMA, "args": args}])
    with pytest.raises(RutaNoPermitida):
        g.verificar(SERVICIO, "POST", cuerpo)


def test_la_guardia_rechaza_el_servicio_sin_leer_antes_el_bloque():
    cuerpo = json.dumps([{"index": 0, "methodname": AJAX_PROGRAMA,
                          "args": {"shortname": "402860", "email": "docente@ups.edu.ec"}}])
    with pytest.raises(RutaNoPermitida):
        Guardia(B, CURSO).verificar(SERVICIO, "POST", cuerpo)


def test_columnas_de_la_tabla_de_unidades():
    cabecera = ["Unidades\nTemáticas", "Contenidos de la Unidad",
                "Resultados de Aprendizaje de la\nAsignatura correspondientes a\ncada", "Indicadores de Logro",
                "TOTAL DE\nHORAS POR\nUNIDAD"]
    assert _columnas(cabecera) == {"unidad": 0, "contenidos": 1, "ra": 2, "logro": 3, "horas": 4}


def test_ra_de_la_unidad_por_su_texto():
    ra = [{"id": "RA1", "texto": "Conoce y aplica técnicas de tolerancia a fallos."},
          {"id": "RA2", "texto": "Diseña e implementa aplicaciones."}]
    assert _ra_de_unidad("Diseña e implementa\naplicaciones.", ra) == "RA2"
    assert _ra_de_unidad("Otro resultado", ra) is None

