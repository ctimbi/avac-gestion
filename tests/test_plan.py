import json
import zipfile

import pytest

from avac_diag.cli import main
from avac_diag.plan import buscar_plan, candidatos, puntaje_nombre
from avac_diag.privacy import Guardia, RutaNoPermitida
from avac_diag.ra import extraer_desde_archivo
from avac_diag.reader import Lector, Respuesta
from conftest import TransporteFalso
from fpdf_min import pdf_con_texto

B = "https://avac.example.edu/grado68"
CURSO = 2829
PDF_RA = pdf_con_texto(["PLAN ANALITICO", "Resultados de aprendizaje", "RA1: Analiza casos.", "RA2: Aplica normas.",
                        "CONTENIDOS"])
PDF_SIN_RA = pdf_con_texto(["Planificacion de actividades", "Semana 1: Introduccion"])
MODEDIT = ('<html><script>M.cfg = {"contextid":%d,"sesskey":"x"};</script><div id="region-main">'
           f'<form><input type="hidden" name="course" value="{CURSO}"></form></div></html>')


def _seccion(numero, *modulos):
    return {"numero": numero, "modulos": [
        {"cmid": cmid, "tipo": tipo, "nombre": nombre, "visible": True} for cmid, tipo, nombre in modulos]}


AULA = {"secciones": [
    _seccion(0, (1, "forum", "Avisos"), (2, "resource", "Planiificacion de Actividades"),
             (3, "resource", "Guía de bienvenida"), (4, "url", "Sílabo en línea")),
    _seccion(1, (5, "resource", "Plan Analítico - Sistemas Distribuidos"), (6, "resource", "Diapositivas"),
             (7, "assign", "Plan analítico de la tarea")),
]}


def test_puntaje_de_nombres():
    assert puntaje_nombre("Plan Analítico - Sistemas Distribuidos") == 10
    assert puntaje_nombre("PROGRAMA ANALÍTICO") == 10
    assert puntaje_nombre("Sílabo") == 9
    assert puntaje_nombre("Syllabus") == 9
    assert puntaje_nombre("Plan de la asignatura") == 8
    assert puntaje_nombre("Planiificacion de Actividades") == 4
    assert puntaje_nombre("Diapositivas de clases") == 0


def test_candidatos_en_orden():
    lista = candidatos(AULA["secciones"])
    assert [c["cmid"] for c in lista] == [5, 4, 2, 3]
    assert lista[0] == {"cmid": 5, "tipo": "resource", "nombre": "Plan Analítico - Sistemas Distribuidos",
                        "seccion": 1, "visible": True, "puntaje": 10}


@pytest.fixture
def g():
    guardia = Guardia(B, CURSO)
    guardia.cmids = {2, 3, 5, 6, 1003}
    guardia.recursos = {2, 3, 5, 6}
    guardia.contextos_recurso = {5: 7005}
    return guardia


@pytest.mark.parametrize("url", [
    f"{B}/mod/resource/view.php?id=5&redirect=1",
    f"{B}/mod/resource/view.php?id=5",
    f"{B}/pluginfile.php/7005/mod_resource/content/3/Plan%20anal%C3%ADtico.pdf",
    f"{B}/pluginfile.php/7005/mod_resource/content/3/plan.pdf?forcedownload=1",
    f"{B}/pluginfile.php/7005/mod_resource/content/3/carpeta/plan.docx",
    f"{B}/pluginfile.php?file=%2F7005%2Fmod_resource%2Fcontent%2F3%2Fplan.pdf",
])
def test_archivos_permitidos(g, url):
    g.verificar(url)


@pytest.mark.parametrize("url", [
    f"{B}/mod/resource/view.php?id=1003",  # an assignment, not a file resource
    f"{B}/mod/resource/view.php?id=9999",  # a resource of another course
    f"{B}/mod/resource/view.php?id=5&forceview=1",
    f"{B}/pluginfile.php/7006/mod_resource/content/3/plan.pdf",  # context not read for this course
    f"{B}/pluginfile.php/9999/mod_resource/content/1/plan.pdf",
    f"{B}/pluginfile.php/7005/assignsubmission_file/submission_files/1/x.pdf",
    f"{B}/pluginfile.php/7005/assignfeedback_file/feedback_files/1/x.pdf",
    f"{B}/pluginfile.php/7005/mod_resource/intro/0/x.pdf",
    f"{B}/pluginfile.php/5/user/private/0/x.pdf",
    f"{B}/pluginfile.php/5/user/icon/boost/f1",
    f"{B}/pluginfile.php/5/user/draft/1/x.pdf",
    f"{B}/pluginfile.php/7005/mod_resource/content/3/../../../5/user/private/x.pdf",
    f"{B}/pluginfile.php/7005/mod_resource/content/3/%2e%2e/x.pdf",
    f"{B}/pluginfile.php/7005/mod_resource/content/3/plan.pdf?token=abc",
    f"{B}/pluginfile.php?file=%2F5%2Fuser%2Fprivate%2F0%2Fx.pdf",
    f"{B}/pluginfile.php",
    f"{B}/draftfile.php/5/user/draft/1/x.pdf",
    f"{B}/tokenpluginfile.php/abc/7005/mod_resource/content/3/plan.pdf",
    f"{B}/webservice/pluginfile.php/7005/mod_resource/content/3/plan.pdf",
    f"{B}/mod/folder/view.php?id=5",
    "https://otro.example.edu/grado68/pluginfile.php/7005/mod_resource/content/3/plan.pdf",
])
def test_archivos_prohibidos(g, url):
    with pytest.raises(RutaNoPermitida):
        g.verificar(url)


def _lector(rutas, redirecciones=None, recursos=(2, 3, 5, 6)):
    guardia = Guardia(B, CURSO)
    guardia.recursos = set(recursos)
    guardia.cmids = set(recursos)
    t = TransporteFalso(rutas, redirecciones)
    return Lector(guardia, t, pausa=0, registro=lambda m: None), t


def _archivo(contenido, tipo="application/pdf"):
    return Respuesta(200, "", None, contenido, tipo)


def test_descarga_el_plan_del_curso(tmp_path):
    rutas = {
        f"{B}/course/modedit.php?update=5": MODEDIT % 7005,
        f"{B}/pluginfile.php/7005/mod_resource/content/3/Plan.pdf": _archivo(PDF_RA),
    }
    lector, t = _lector(rutas, {f"{B}/mod/resource/view.php?id=5&redirect=1":
                                f"{B}/pluginfile.php/7005/mod_resource/content/3/Plan.pdf"})
    info = buscar_plan(lector, AULA, tmp_path)
    assert info["estado"] == "descargado"
    assert info["archivo"] == "plan_analitico.pdf"
    assert info["modulo"] == {"cmid": 5, "nombre": "Plan Analítico - Sistemas Distribuidos", "seccion": 1,
                              "tipo": "resource"}
    assert (tmp_path / "plan_analitico.pdf").read_bytes() == PDF_RA
    assert [u for _, u in t.pedidas] == [
        f"{B}/course/view.php?id={CURSO}",  # the «Documentos Académicos» block is looked at first
        f"{B}/course/modedit.php?update=5",
        f"{B}/mod/resource/view.php?id=5&redirect=1",
        f"{B}/pluginfile.php/7005/mod_resource/content/3/Plan.pdf",
    ]


def test_redireccion_a_otro_archivo_se_bloquea(tmp_path):
    rutas = {f"{B}/course/modedit.php?update={c}": MODEDIT % (7000 + c) for c in (2, 3, 5)}
    lector, t = _lector(rutas, {f"{B}/mod/resource/view.php?id={c}&redirect=1":
                                f"{B}/pluginfile.php/5/user/private/0/x.pdf" for c in (2, 3, 5)})
    info = buscar_plan(lector, AULA, tmp_path)
    assert info["estado"] == "no_descargable"  # the «Sílabo» link remains, but it is not a file
    assert info["archivo"] is None
    assert any("no se pudo descargar" in a for a in info["avisos"])
    assert not any("user/private" in u for _, u in t.pedidas)
    assert not list(tmp_path.glob("plan_analitico.*"))


def test_pagina_incrustada_sigue_el_enlace_del_recurso(tmp_path):
    pagina = (f'<html><div id="region-main"><object data="{B}/pluginfile.php/7005/mod_resource/content/3/p.pdf">'
              f'</object><a href="{B}/pluginfile.php/5/user/icon/f1">x</a></div></html>')
    rutas = {
        f"{B}/course/modedit.php?update=5": MODEDIT % 7005,
        f"{B}/mod/resource/view.php?id=5&redirect=1": Respuesta(200, pagina, None, None, "text/html; charset=utf-8"),
        f"{B}/pluginfile.php/7005/mod_resource/content/3/p.pdf": _archivo(PDF_RA),
    }
    lector, _ = _lector(rutas)
    assert buscar_plan(lector, AULA, tmp_path)["estado"] == "descargado"


def test_prefiere_el_documento_con_resultados_de_aprendizaje(tmp_path):
    aula = {"secciones": [_seccion(0, (2, "resource", "Planificación de actividades"),
                                      (3, "resource", "Documento general"))]}
    rutas = {f"{B}/course/modedit.php?update={c}": MODEDIT % (7000 + c) for c in (2, 3)}
    rutas[f"{B}/pluginfile.php/7002/mod_resource/content/1/a.pdf"] = _archivo(PDF_SIN_RA)
    rutas[f"{B}/pluginfile.php/7003/mod_resource/content/1/b.pdf"] = _archivo(PDF_RA)
    lector, _ = _lector(rutas, {
        f"{B}/mod/resource/view.php?id=2&redirect=1": f"{B}/pluginfile.php/7002/mod_resource/content/1/a.pdf",
        f"{B}/mod/resource/view.php?id=3&redirect=1": f"{B}/pluginfile.php/7003/mod_resource/content/1/b.pdf",
    })
    info = buscar_plan(lector, aula, tmp_path)
    assert info["modulo"]["cmid"] == 3
    assert info["estado"] == "descargado"


def test_planificacion_sin_resultados_de_aprendizaje_no_cuenta(tmp_path):
    aula = {"secciones": [_seccion(0, (2, "resource", "Planiificacion de Actividades"))]}
    lector, _ = _lector({f"{B}/course/modedit.php?update=2": MODEDIT % 7002,
                         f"{B}/pluginfile.php/7002/mod_resource/content/1/a.xlsx":
                             _archivo(b"PK...", "application/vnd.ms-excel")},
                        {f"{B}/mod/resource/view.php?id=2&redirect=1":
                         f"{B}/pluginfile.php/7002/mod_resource/content/1/a.xlsx"})
    info = buscar_plan(lector, aula, tmp_path)
    assert info["estado"] == "no_encontrado" and info["archivo"] is None
    assert "se revisó" in info["avisos"][0]
    assert not list(tmp_path.glob("plan_analitico.*"))


def test_silabo_sin_resultados_de_aprendizaje_queda_como_sin_ra(tmp_path):
    aula = {"secciones": [_seccion(0, (2, "resource", "Sílabo de la asignatura"))]}
    lector, _ = _lector({f"{B}/course/modedit.php?update=2": MODEDIT % 7002,
                         f"{B}/pluginfile.php/7002/mod_resource/content/1/a.pdf": _archivo(PDF_SIN_RA)},
                        {f"{B}/mod/resource/view.php?id=2&redirect=1":
                         f"{B}/pluginfile.php/7002/mod_resource/content/1/a.pdf"})
    info = buscar_plan(lector, aula, tmp_path)
    assert info["estado"] == "sin_ra"
    assert info["archivo"] == "plan_analitico.pdf"


def test_sin_candidatos(tmp_path):
    lector, t = _lector({})
    info = buscar_plan(lector, {"secciones": [_seccion(1, (6, "resource", "Diapositivas"))]}, tmp_path)
    assert info["estado"] == "no_encontrado" and info["candidatos"] == []
    assert [u for _, u in t.pedidas] == [f"{B}/course/view.php?id={CURSO}"]


def test_ra_sin_archivo_usa_el_plan_descargado(tmp_path, capsys):
    (tmp_path / "plan_analitico.pdf").write_bytes(PDF_RA)
    (tmp_path / "aula.json").write_text(json.dumps({"plan_analitico": {
        "estado": "descargado", "archivo": "plan_analitico.pdf",
        "modulo": {"cmid": 5, "nombre": "Plan analítico", "seccion": 0, "tipo": "resource"}}}), encoding="utf-8")
    assert main(["ra", "--salida", str(tmp_path)]) == 0
    d = json.loads((tmp_path / "ra.json").read_text(encoding="utf-8"))
    assert d["origen"] == "aula" and d["modulo"]["cmid"] == 5
    assert [r["id"] for r in d["ra"]] == ["RA1", "RA2"]
    assert "Plan analítico" in capsys.readouterr().out


def test_ra_sin_archivo_ni_plan_pide_el_archivo(tmp_path, capsys):
    assert main(["ra", "--salida", str(tmp_path)]) == 2
    assert "Indique el archivo" in capsys.readouterr().err


def test_docx(tmp_path):
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    cuerpo = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"
                     for t in ["Resultados de aprendizaje", "RA1: Analiza casos.", "Contenidos"])
    ruta = tmp_path / "plan.docx"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body>{cuerpo}</w:body></w:document>')
    assert [r["texto"] for r in extraer_desde_archivo(ruta)["ra"]] == ["Analiza casos."]
