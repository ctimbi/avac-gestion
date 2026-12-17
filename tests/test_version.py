"""The version lives in src/avac_diag/__init__.py; every manifest must repeat it."""

import json
import tomllib
from pathlib import Path

import pytest

from avac_diag import __version__

REPO = Path(__file__).resolve().parents[1]
MANIFIESTOS = [".claude-plugin/plugin.json", ".codex-plugin/plugin.json", "gemini-extension.json"]


@pytest.mark.parametrize("manifiesto", MANIFIESTOS)
def test_manifiesto_con_la_version_del_paquete(manifiesto):
    datos = json.loads((REPO / manifiesto).read_text(encoding="utf-8"))
    assert datos["version"] == __version__, f"{manifiesto}: actualice «version» a {__version__}"


def test_pyproject_toma_la_version_de_init():
    proyecto = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in proyecto["project"]
    assert "version" in proyecto["project"]["dynamic"]
    assert proyecto["tool"]["hatch"]["version"]["path"] == "src/avac_diag/__init__.py"
