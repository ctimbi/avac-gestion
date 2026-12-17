import json
from pathlib import Path

import pytest

from avac_diag.privacy import Guardia
from avac_diag.reader import Lector, Respuesta

FIX = Path(__file__).parent / "fixtures"
MOODLE = FIX / "moodle"
INSTANCIA = "https://avac.example.edu/demo"
CURSO = 777


def leer(nombre: str) -> str:
    return (MOODLE / nombre).read_text(encoding="utf-8")


def rutas_por_defecto() -> dict:
    b = INSTANCIA
    return {
        f"{b}/course/view.php?id=777": leer("view.html"),
        "AJAX": (MOODLE / "estado.json").read_text(encoding="utf-8"),
        f"{b}/course/edit.php?id=777": leer("course_edit.html"),
        f"{b}/course/completion.php?id=777": leer("course_completion.html"),
        f"{b}/course/modedit.php?update=1001": leer("error.html"),
        f"{b}/course/modedit.php?update=1002": leer("modedit_page.html"),
        f"{b}/course/modedit.php?update=1003": leer("modedit_assign.html"),
        f"{b}/course/modedit.php?update=1004": leer("modedit_forum.html"),
        f"{b}/course/modedit.php?update=1005": leer("modedit_quiz.html"),
        f"{b}/grade/grading/manage.php?contextid=6003&component=mod_assign&area=submissions":
            leer("grading_manage.html"),
        f"{b}/mod/quiz/edit.php?cmid=1005": leer("quiz_edit.html"),
        f"{b}/grade/edit/tree/index.php?id=777": leer("gradebook.html"),
        f"{b}/question/edit.php?courseid=777": leer("question_edit.html"),
        f"{b}/report/outline/index.php?id=777": leer("outline.html"),
    }


class TransporteFalso:
    """Serves fixtures by URL and records every request."""

    def __init__(self, rutas: dict, redirecciones: dict | None = None):
        self.rutas = rutas
        self.redirecciones = redirecciones or {}
        self.pedidas: list[tuple[str, str]] = []

    def get(self, url: str) -> Respuesta:
        self.pedidas.append(("GET", url))
        if url in self.redirecciones:
            return Respuesta(303, "", self.redirecciones[url])
        if url in self.rutas:
            valor = self.rutas[url]
            return valor if isinstance(valor, Respuesta) else Respuesta(200, valor)
        return Respuesta(404, "No encontrado")

    def post(self, url: str, cuerpo: str) -> Respuesta:
        self.pedidas.append(("POST", url))
        if "lib/ajax/service.php" in url and "AJAX" in self.rutas:
            return Respuesta(200, self.rutas["AJAX"])
        return Respuesta(404, "")


@pytest.fixture(autouse=True)
def _home_aislado(tmp_path_factory, monkeypatch):
    """No test reads the real ~/.avac-gestion (sessions, mis-criterios.md)."""
    monkeypatch.setenv("AVAC_DIAG_HOME", str(tmp_path_factory.mktemp("home")))
    monkeypatch.delenv("AVAC_DIAG_MIS_CRITERIOS", raising=False)


@pytest.fixture
def transporte():
    return TransporteFalso(rutas_por_defecto())


@pytest.fixture
def lector(transporte):
    return Lector(Guardia(INSTANCIA, CURSO), transporte, pausa=0, registro=lambda m: None)


@pytest.fixture
def aula(lector):
    from avac_diag.reader import leer_aula

    return leer_aula(lector)


@pytest.fixture
def criterios_ejemplo():
    from avac_diag.evaluate import cargar_criterios

    return cargar_criterios(FIX / "criterios_ejemplo.yaml")


def guardar_json(ruta: Path, datos) -> None:
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
