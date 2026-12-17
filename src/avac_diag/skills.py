"""`avac-diag instalar-skills` / `desinstalar-skills`: copy the bundled skills into the personal skills folders.

Claude (Desktop «Code» tab and Claude Code) reads ~/.claude/skills/<name>/SKILL.md.
Codex (ChatGPT desktop app, Codex CLI and IDE extension) reads $HOME/.agents/skills/<name>/SKILL.md
(https://learn.chatgpt.com/docs/build-skills, formerly https://developers.openai.com/codex/skills).

A marker file inside each copied folder records that this tool created it: only those
folders are replaced or removed, unless --forzar. Nothing outside <target>/<skill> is touched.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from avac_diag import __version__
from avac_diag.config import ErrorUsuario

SKILLS = ("diagnosticar-aula", "recomendar-mejoras")
MARCA = ".avac-diag-instalado"


@dataclass(frozen=True)
class Agente:
    clave: str
    nombre: str
    config: str  # folder under $HOME whose presence means the agent is used here
    comando: str  # its CLI, if on PATH
    skills: tuple[str, ...]  # personal skills folder, relative to $HOME

    def carpeta(self, hogar: Path) -> Path:
        return hogar.joinpath(*self.skills)

    def detectado(self, hogar: Path) -> bool:
        return (hogar / self.config).is_dir() or shutil.which(self.comando) is not None


AGENTES = (
    Agente("claude", "Claude (app de escritorio, pestaña Code, y Claude Code)", ".claude", "claude",
           (".claude", "skills")),
    Agente("codex", "Codex (app de ChatGPT/Codex y Codex CLI)", ".codex", "codex", (".agents", "skills")),
)


def carpeta_origen() -> Path:
    """The skills to copy: the repository checkout, else the copy bundled in the package (hatch_build.py)."""
    aqui = Path(__file__).resolve()
    for base in (aqui.parents[2] / "skills", aqui.parent / "data" / "skills"):
        if all((base / s / "SKILL.md").is_file() for s in SKILLS):
            return base
    raise ErrorUsuario("No se encontraron las skills de la herramienta. Reinstale avac-diag.")


def elegir_agentes(claude: bool, codex: bool, todas: bool, hogar: Path) -> tuple[list[Agente], str | None]:
    """Explicit flags win; otherwise the agents detected on this computer, or all if none is detected."""
    if todas:
        return list(AGENTES), None
    pedidos = [a for a in AGENTES if (a.clave == "claude" and claude) or (a.clave == "codex" and codex)]
    if pedidos:
        return pedidos, None
    detectados = [a for a in AGENTES if a.detectado(hogar)]
    if detectados:
        return detectados, None
    return list(AGENTES), "No se detectó Claude ni Codex en este equipo; las skills se instalan para los dos."


@dataclass
class Informe:
    lineas: list[str] = field(default_factory=list)
    cambios: int = 0
    omitidas: int = 0

    def mensajes(self) -> list[str]:
        return self.lineas


def _es_nuestra(destino: Path) -> bool:
    return not destino.is_symlink() and destino.is_dir() and (destino / MARCA).is_file()


def _borrar(destino: Path) -> None:
    """Remove <target>/<skill>: a link or file is unlinked (never followed), a folder removed."""
    if destino.is_symlink() or destino.is_file():
        destino.unlink()
    elif destino.is_dir():
        shutil.rmtree(destino)


def _copiar(origen: Path, destino: Path) -> None:
    """Copy into a temporary sibling, add the marker, then move it into place."""
    temporal = destino.with_name(f".{destino.name}.{os.getpid()}.tmp")
    if temporal.exists() or temporal.is_symlink():
        _borrar(temporal)
    shutil.copytree(origen, temporal, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", MARCA, ".DS_Store"))
    (temporal / MARCA).write_text(
        f"Instalada por avac-diag {__version__}. Para quitarla: avac-diag desinstalar-skills\n", encoding="utf-8")
    try:
        temporal.rename(destino)
    except OSError:
        shutil.rmtree(temporal, ignore_errors=True)
        raise


def instalar(claude: bool = False, codex: bool = False, todas: bool = False, forzar: bool = False,
             hogar: Path | None = None) -> Informe:
    hogar = hogar or Path.home()
    origen = carpeta_origen()
    agentes, nota = elegir_agentes(claude, codex, todas, hogar)
    informe = Informe()
    if nota:
        informe.lineas.append(nota)
    for agente in agentes:
        base = agente.carpeta(hogar)
        base.mkdir(parents=True, exist_ok=True)
        informe.lineas.append(f"{agente.nombre}: {base}")
        for nombre in SKILLS:
            destino = base / nombre
            existe = destino.exists() or destino.is_symlink()
            if existe and not _es_nuestra(destino) and not forzar:
                informe.omitidas += 1
                informe.lineas.append(f"  - «{nombre}»: no se cambió. Ya hay una skill con ese nombre que no instaló "
                                      "esta herramienta. Para reemplazarla, use --forzar.")
                continue
            if existe:
                _borrar(destino)
            _copiar(origen / nombre, destino)
            informe.cambios += 1
            informe.lineas.append(f"  - «{nombre}»: {'actualizada' if existe else 'instalada'}.")
    if informe.cambios:
        informe.lineas.append("Listo. Cierre por completo la aplicación (Claude o ChatGPT/Codex) y vuelva a abrirla "
                              "para que reconozca las skills.")
    return informe


def desinstalar(claude: bool = False, codex: bool = False, forzar: bool = False,
                hogar: Path | None = None) -> Informe:
    """Remove the skills this tool installed (all agents unless one is chosen)."""
    hogar = hogar or Path.home()
    agentes = [a for a in AGENTES if (a.clave == "claude" and claude) or (a.clave == "codex" and codex)]
    informe = Informe()
    for agente in agentes or list(AGENTES):
        base = agente.carpeta(hogar)
        for nombre in SKILLS:
            destino = base / nombre
            if not (destino.exists() or destino.is_symlink()):
                continue
            if not _es_nuestra(destino) and not forzar:
                informe.omitidas += 1
                informe.lineas.append(f"{agente.nombre}: «{nombre}» no se quitó porque no la instaló esta "
                                      "herramienta. Para quitarla de todos modos, use --forzar.")
                continue
            _borrar(destino)
            informe.cambios += 1
            informe.lineas.append(f"{agente.nombre}: «{nombre}» quitada de {base}.")
    if not informe.lineas:
        informe.lineas.append("No había skills de avac-diag instaladas.")
    return informe


def instaladas(hogar: Path | None = None) -> list[tuple[Agente, list[str]]]:
    """For `verificar`: which of the skills are present in each agent's personal folder."""
    hogar = hogar or Path.home()
    return [(a, [s for s in SKILLS if (a.carpeta(hogar) / s / "SKILL.md").is_file()]) for a in AGENTES]
