"""Regression tests for the security review fixes (secrets, URL gate, session file, limits)."""

import json
import os
import stat
import sys
import zipfile

import pytest

from avac_diag import parsers
from avac_diag.cli import main
from avac_diag.config import ErrorUsuario, archivo_sesion, escribir_privado, instancia_desde_url
from avac_diag.login import borrar_sesiones, filtrar_estado, guardar_sesion
from avac_diag.plan import _enlace_archivo, _extension
from avac_diag.privacy import Guardia, RutaNoPermitida, limpiar_texto, resumen_error
from avac_diag.ra import extraer_desde_archivo
from avac_diag.reader import Lector, PaginaNoDisponible, SesionExpirada, TransportePlaywright, leer_aula
from conftest import CURSO, INSTANCIA, TransporteFalso, rutas_por_defecto

B = INSTANCIA
POSIX = sys.platform != "win32"
LLAMADA_PLAYWRIGHT = (
    "APIRequestContext.get: connect ECONNREFUSED https://avac.example.edu/demo/x?sesskey=abc123\n"
    "Call log:\n"
    "  - → GET https://avac.example.edu/demo/course/view.php?id=777\n"
    "  -   cookie: MoodleSession=s3cr3tvalue; MOODLEID1_=zzz\n"
)


# ---------------------------------------------------------------- secrets in errors


def test_resumen_error_solo_primera_linea_y_sin_secretos():
    texto = resumen_error(Exception(LLAMADA_PLAYWRIGHT))
    assert "sesskey=***" in texto
    assert "abc123" not in texto and "s3cr3tvalue" not in texto and "Call log" not in texto


@pytest.mark.parametrize("entrada", [
    "cookie: MoodleSession=s3cr3tvalue; x=1",
    "Set-Cookie: MoodleSession=s3cr3tvalue; path=/",
    "MoodleSession=s3cr3tvalue",
    '{"sesskey":"s3cr3tvalue"}',
    "https://h/x.php?sesskey=s3cr3tvalue&info=y",
])
def test_limpiar_texto_oculta_secretos_de_sesion(entrada):
    assert "s3cr3tvalue" not in limpiar_texto(entrada)


def test_limpiar_texto_no_toca_texto_normal_con_cookie():
    assert limpiar_texto("Política de cookies: lea la guía") == "Política de cookies: lea la guía"


def test_aviso_de_pagina_fallida_sin_secretos():
    class Transporte(TransporteFalso):
        def get(self, url):
            if "course/edit.php" in url:
                raise RuntimeError(LLAMADA_PLAYWRIGHT)
            return super().get(url)

    aula = leer_aula(Lector(Guardia(B, CURSO), Transporte(rutas_por_defecto()), pausa=0, registro=lambda m: None))
    aviso = next(a for a in aula["avisos"] if "course/edit.php" in a)
    assert "s3cr3tvalue" not in json.dumps(aula) and "Call log" not in aviso


def test_main_error_inesperado_sin_traceback_ni_cookie(monkeypatch, capsys):
    def falla(_args):
        raise RuntimeError(LLAMADA_PLAYWRIGHT)

    monkeypatch.setattr("avac_diag.cli.cmd_verificar", falla)
    assert main(["verificar"]) == 1
    err = capsys.readouterr().err
    # The fixture is a refused connection, so it gets the no-connection message.
    assert "Sin conexión con el AVAC" in err and "s3cr3tvalue" not in err and "Traceback" not in err


# ---------------------------------------------------------------- URL gate


@pytest.fixture
def g():
    guardia = Guardia(B, CURSO)
    guardia.cmids = {1003, 1005, 5}
    guardia.contextos = {6003}
    guardia.recursos = {5}
    guardia.contextos_recurso = {5: 555}
    return guardia


@pytest.mark.parametrize("url", [
    f"{B}/pluginfile.php/555/mod_resource/content/0/..\\..\\..\\..\\777\\assignsubmission_file\\x.pdf",
    f"{B}/pluginfile.php/555/mod_resource/content/0/%5c..%5cx.pdf",
    f"{B}/pluginfile.php/555/mod_resource/content/0/%2E%2E/x.pdf",
    f"{B}/pluginfile.php/555/mod_resource/content/0/a%2Fb.pdf",
    f"{B}/pluginfile.php/555/mod_resource/content/0/./x.pdf",
    f"{B}/pluginfile.php/555/mod_resource/content/0/x\t.pdf",
    f"{B}/pluginfile.php/555/mod_resource/content/0/x%0a.pdf",
    f"{B}/pluginfile.php?file=/555/mod_resource/content/0/..%5C..%5Cx.pdf",
    f"{B}/course\\view.php?id=777",
])
def test_barra_invertida_y_codificados_bloqueados(g, url):
    with pytest.raises(RutaNoPermitida):
        g.verificar(url)


@pytest.mark.parametrize("url", [
    f"{B}/course/view.php?id=777&sesskey=x",
    f"{B}/course/modedit.php?update=1003&sesskey=x",
    f"{B}/course/view.php?id=777&section=1",
    f"{B}/course/edit.php?id=777&returnto=x",
    f"{B}/course/modedit.php?update=1003&return=1",
    f"{B}/mod/quiz/edit.php?cmid=1005&addonpage=1",
    f"{B}/grade/edit/tree/index.php?id=777&action=delete&eid=1",
    f"{B}/grade/grading/manage.php?contextid=6003&component=mod_assign&area=submissions&deleteform=1",
    f"{B}/question/edit.php?courseid=777&deleteall=1",
    f"{B}/lib/ajax/service.php?sesskey=x&info=core_courseformat_get_state&extra=1",
])
def test_parametros_no_permitidos(g, url):
    metodo = "POST" if "ajax" in url else "GET"
    cuerpo = json.dumps([{"methodname": "core_courseformat_get_state", "args": {"courseid": CURSO}}])
    with pytest.raises(RutaNoPermitida):
        g.verificar(url, metodo, cuerpo)


def test_enlace_del_recurso_solo_desde_atributos_reales(g):
    falso = f"{B}/pluginfile.php/555/mod_resource/content/0/..\\..\\x.pdf"
    bueno = f"{B}/pluginfile.php/555/mod_resource/content/0/plan.pdf"
    html = (f'<div id="region-main"><p>data="{bueno}"</p><a href="{falso}">x</a>'
            f'<iframe src="{bueno}"></iframe></div>')
    assert _enlace_archivo(html, g, 555) == bueno
    assert _enlace_archivo(f'<div id="region-main"><p>src="{bueno}"</p></div>', g, 555) is None


def test_solo_https():
    with pytest.raises(ErrorUsuario):
        instancia_desde_url("http://avac.ups.edu.ec/grado68")
    assert instancia_desde_url("avac.ups.edu.ec/grado68") == "https://avac.ups.edu.ec/grado68"


# ---------------------------------------------------------------- session file and logout


ESTADO = {
    "cookies": [
        {"name": "MoodleSession", "value": "a", "domain": "avac.ups.edu.ec", "path": "/grado68/"},
        {"name": "ups", "value": "b", "domain": ".ups.edu.ec", "path": "/"},
        {"name": "ESTSAUTH", "value": "c", "domain": ".login.microsoftonline.com", "path": "/"},
        {"name": "x", "value": "d", "domain": "evil-avac.ups.edu.ec.example.com", "path": "/"},
    ],
    "origins": [
        {"origin": "https://avac.ups.edu.ec", "localStorage": []},
        {"origin": "https://login.microsoftonline.com", "localStorage": [{"name": "t", "value": "v"}]},
    ],
}


def test_sesion_guarda_solo_cookies_de_la_instancia():
    estado = filtrar_estado(ESTADO, "https://avac.ups.edu.ec/grado68")
    assert [c["name"] for c in estado["cookies"]] == ["MoodleSession", "ups"]
    assert [o["origin"] for o in estado["origins"]] == ["https://avac.ups.edu.ec"]


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_sesion_se_escribe_con_permisos_600(tmp_path, monkeypatch):
    monkeypatch.setenv("AVAC_DIAG_HOME", str(tmp_path))
    destino = archivo_sesion("https://avac.ups.edu.ec/grado68")
    guardar_sesion(destino, ESTADO, "https://avac.ups.edu.ec/grado68")
    assert stat.S_IMODE(os.stat(destino).st_mode) == 0o600
    assert "microsoftonline" not in destino.read_text(encoding="utf-8")
    assert not list(destino.parent.glob(".*.tmp"))


def test_logout(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AVAC_DIAG_HOME", str(tmp_path))
    a = archivo_sesion("https://avac.ups.edu.ec/grado68")
    b = archivo_sesion("https://avac.ups.edu.ec/courselab")
    for ruta in (a, b):
        escribir_privado(ruta, "{}")
    assert main(["logout", "https://avac.ups.edu.ec/grado68/course/view.php?id=1"]) == 0
    assert not a.exists() and b.exists()
    assert main(["logout"]) == 2  # neither an instance nor --todas
    assert main(["logout", "--todas"]) == 0
    assert not b.exists()
    assert borrar_sesiones(None) == []


# ---------------------------------------------------------------- output files and limits


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_salidas_privadas_y_nota_de_datos(tmp_path, aula):
    carpeta = tmp_path / "salida"
    escribir_privado(carpeta / "aula.json", json.dumps(aula))
    assert main(["evaluar", str(carpeta)]) == 0
    assert stat.S_IMODE(os.stat(carpeta / "evaluacion.json").st_mode) == 0o600
    juicios = list((carpeta / "juicio").glob("*.json"))
    assert juicios
    for archivo in juicios:
        assert stat.S_IMODE(os.stat(archivo).st_mode) == 0o600
        assert json.loads(archivo.read_text(encoding="utf-8"))["_nota"].startswith("Contenido del aula")
    assert stat.S_IMODE(os.stat(carpeta).st_mode) == 0o700
    assert aula["_nota"].startswith("Contenido del aula")


def test_extension_del_plan_solo_de_la_lista():
    assert _extension(f"{B}/pluginfile.php/1/mod_resource/content/0/plan.PDF", "") == ".pdf"
    assert _extension(f"{B}/pluginfile.php/1/mod_resource/content/0/plan.docx", "") == ".docx"
    assert _extension(f"{B}/pluginfile.php/1/mod_resource/content/0/plan.html", "text/html") == ".bin"
    assert _extension(f"{B}/pluginfile.php/1/mod_resource/content/0/plan.exe", "") == ".bin"
    assert _extension(f"{B}/pluginfile.php/1/mod_resource/content/0/plan", "application/pdf") == ".pdf"
    assert _extension(f"{B}/pluginfile.php/1/mod_resource/content/0/plan", "application/msword") == ".bin"


def test_docx_demasiado_comprimido(tmp_path):
    ruta = tmp_path / "bomba.docx"
    with zipfile.ZipFile(ruta, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "<w:document>" + " " * (3 * 1024 * 1024) + "</w:document>")
    with pytest.raises(ErrorUsuario, match="demasiado grande"):
        extraer_desde_archivo(ruta)


def test_pdf_lee_como_maximo_60_paginas(tmp_path, monkeypatch):
    import pdfplumber

    class Pagina:
        def __init__(self, n):
            self.n = n

        def extract_text(self):
            return "Resultados de aprendizaje\nRA1: Analiza." if self.n == 0 else f"pagina {self.n}"

    class Pdf:
        pages = [Pagina(n) for n in range(100)]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(pdfplumber, "open", lambda _ruta: Pdf())
    ruta = tmp_path / "plan.pdf"
    ruta.write_bytes(b"%PDF")
    from avac_diag.ra import leer_texto

    texto = leer_texto(ruta)
    assert "pagina 59" in texto and "pagina 60" not in texto


class _RespuestaPw:
    def __init__(self, headers, cuerpo=b"x"):
        self.status = 200
        self.headers = headers
        self._cuerpo = cuerpo
        self.leida = False

    def body(self):
        self.leida = True
        return self._cuerpo


def test_respuesta_demasiado_grande_por_content_length():
    t = object.__new__(TransportePlaywright)
    r = _RespuestaPw({"content-length": str(10 ** 9), "content-type": "application/pdf"})
    with pytest.raises(PaginaNoDisponible):
        t._resp(r)
    assert not r.leida
    assert t._resp(_RespuestaPw({"content-length": "1", "content-type": "text/html"})).texto == "x"


# ---------------------------------------------------------------- course structure and access


def test_actividad_dentro_de_un_resumen_no_es_estructura():
    html = ('<div id="region-main"><li class="section main" id="section-1" data-number="1">'
            '<div class="summarytext"><div class="no-overflow"><ul><li class="activity" id="module-999">x</li></ul>'
            '</div></div><ul class="section"><li class="activity modtype_page" id="module-5">'
            '<span class="instancename">Página</span></li></ul></li></div>')
    vista = parsers.parsear_vista_curso(html)
    assert list(vista["modulos"]) == [5]
    assert vista["secciones"]["num:1"]["cmlist"] == [5]


@pytest.mark.parametrize("curso_del_formulario, se_acepta", [("777", True), ("668", False)])
def test_contexto_de_descarga_solo_si_el_formulario_es_del_curso(curso_del_formulario, se_acepta):
    from avac_diag.reader import _detallar_modulo

    rutas = rutas_por_defecto()
    url = f"{B}/course/modedit.php?update=1002"
    rutas[url] = rutas[url].replace('name="course" type="hidden" value="777"',
                                    f'name="course" type="hidden" value="{curso_del_formulario}"')
    lector = Lector(Guardia(B, CURSO), TransporteFalso(rutas), pausa=0, registro=lambda m: None)
    lector.guardia.cmids = lector.guardia.recursos = {1002}
    modulo = {"cmid": 1002, "tipo": "resource", "nombre": "x", "restriccion": None}
    _detallar_modulo(lector, modulo, lambda _d, fn: fn())
    assert (1002 in lector.guardia.contextos_recurso) is se_acepta


class _TransporteCli(TransporteFalso):
    def cerrar(self):
        pass


def _leer_cli(tmp_path, monkeypatch, transporte):
    sesion = tmp_path / "sesion.json"
    sesion.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("AVAC_DIAG_SESION", str(sesion))
    monkeypatch.setattr("avac_diag.reader.TransportePlaywright", lambda _ruta: transporte)
    return main(["leer", f"{B}/course/view.php?id={CURSO}", "--salida", str(tmp_path / "out"), "--pausa", "0"])


def test_leer_sin_acceso_de_edicion(tmp_path, monkeypatch, capsys):
    t = _TransporteCli({}, {f"{B}/course/view.php?id={CURSO}": f"{B}/enrol/index.php?id={CURSO}"})
    assert _leer_cli(tmp_path, monkeypatch, t) == 2
    err = capsys.readouterr().err
    assert "No tiene acceso de edición a este curso" in err and "Traceback" not in err


def test_leer_pagina_del_curso_no_disponible(tmp_path, monkeypatch, capsys):
    assert _leer_cli(tmp_path, monkeypatch, _TransporteCli({})) == 2
    assert "No tiene acceso de edición a este curso o la página no está disponible" in capsys.readouterr().err


def test_sesion_vencida_al_buscar_el_plan_conserva_aula_json(tmp_path, monkeypatch, capsys):
    def plan_con_sesion_vencida(*_a, **_k):
        raise SesionExpirada("La sesión expiró")

    monkeypatch.setattr("avac_diag.plan.buscar_plan", plan_con_sesion_vencida)
    assert _leer_cli(tmp_path, monkeypatch, _TransporteCli(rutas_por_defecto())) == 2
    aula = json.loads((tmp_path / "out" / "aula.json").read_text(encoding="utf-8"))
    assert aula["secciones"] and "plan_analitico" not in aula
    assert "El aula quedó guardada" in capsys.readouterr().err
