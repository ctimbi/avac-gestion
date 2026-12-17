import json

import pytest

from avac_diag import __version__
from avac_diag.cli import main
from avac_diag.config import ErrorUsuario, curso_desde_url, instancia_desde_url, nombre_sesion
from conftest import FIX, guardar_json


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_evaluar_con_ejemplo(tmp_path, aula, capsys):
    guardar_json(tmp_path / "aula.json", aula)
    guardar_json(tmp_path / "ra.json", {"ra": [{"id": "RA1", "texto": "Analiza."}]})
    assert main(["evaluar", str(tmp_path), "--criterios", str(FIX / "criterios_ejemplo.yaml")]) == 0
    ev = json.loads((tmp_path / "evaluacion.json").read_text(encoding="utf-8"))
    assert ev["alineamiento"]["ra"] == ["RA1 Analiza."]
    salida = capsys.readouterr().out
    assert "cumple" in salida and "no verificable" in salida


def test_evaluar_sin_aula(tmp_path):
    assert main(["evaluar", str(tmp_path)]) == 2


def test_ra_cli(tmp_path):
    archivo = tmp_path / "plan.md"
    archivo.write_text("## Resultados de aprendizaje\n- Analiza casos.\n## Contenidos\n", encoding="utf-8")
    assert main(["ra", str(archivo), "--salida", str(tmp_path / "out")]) == 0
    d = json.loads((tmp_path / "out" / "ra.json").read_text(encoding="utf-8"))
    assert d["ra"] == [{"id": "RA1", "texto": "Analiza casos."}]


def test_urls():
    assert instancia_desde_url("https://avac.ups.edu.ec/posgrado2025/course/view.php?id=1") == "https://avac.ups.edu.ec/posgrado2025"
    assert instancia_desde_url("avac.ups.edu.ec/grado68/") == "https://avac.ups.edu.ec/grado68"
    assert instancia_desde_url("https://avac.ups.edu.ec/courselab/login/index.php") == "https://avac.ups.edu.ec/courselab"
    assert curso_desde_url("https://avac.ups.edu.ec/posgrado2025/course/view.php?id=982") == (
        "https://avac.ups.edu.ec/posgrado2025", 982)
    assert nombre_sesion("https://avac.ups.edu.ec/posgrado2025") == "avac.ups.edu.ec_posgrado2025.json"
    assert nombre_sesion("http://localhost:8080") == "localhost-8080_raiz.json"
    with pytest.raises(ErrorUsuario):
        curso_desde_url("https://avac.ups.edu.ec/posgrado2025/my/")


def test_leer_sin_sesion(tmp_path, monkeypatch):
    monkeypatch.setenv("AVAC_DIAG_HOME", str(tmp_path))
    monkeypatch.delenv("AVAC_DIAG_SESION", raising=False)
    assert main(["leer", "https://avac.example.edu/demo/course/view.php?id=777"]) == 2


def test_fecha_inicio_igual_a_la_lectura_se_marca_sin_definir():
    from datetime import datetime

    from avac_diag.reader import marcar_fecha_inicio_sin_definir

    ahora = datetime(2026, 12, 17, 10, 31)
    aula = {"curso": {"ajustes": {"startdate": "2026-12-17 10:31"}}}
    marcar_fecha_inicio_sin_definir(aula, ahora)
    assert aula["curso"]["ajustes"]["startdate"].startswith("sin definir")

    aula = {"curso": {"ajustes": {"startdate": "2026-09-01 00:00"}}}
    marcar_fecha_inicio_sin_definir(aula, ahora)
    assert aula["curso"]["ajustes"]["startdate"] == "2026-09-01 00:00"
