"""Paths, instance URLs and session files."""

from __future__ import annotations

import contextlib
import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit, urlunsplit

from avac_diag.moodle_selectores import RUTA_CURSO, SEGMENTOS_MOODLE


class ErrorUsuario(Exception):
    """Error with a message meant for the user (no traceback)."""


def home() -> Path:
    return Path(os.environ.get("AVAC_DIAG_HOME") or (Path.home() / ".avac-gestion")).expanduser()


def carpeta_sesiones() -> Path:
    return home() / "sesiones"


def instancia_desde_url(url: str) -> str:
    """https://host/posgrado2025/course/view.php?id=1 -> https://host/posgrado2025"""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    partes = urlsplit(url)
    if partes.scheme != "https" or not partes.netloc:
        raise ErrorUsuario(f"La dirección no es válida (debe empezar con https://): {url}")
    ruta = partes.path or "/"
    for seg in SEGMENTOS_MOODLE:
        i = ruta.find(seg)
        if i >= 0:
            ruta = ruta[:i]
            break
    ruta = re.sub(r"/index\.php$", "", ruta).rstrip("/")
    return urlunsplit((partes.scheme, partes.netloc.lower(), ruta, "", ""))


def curso_desde_url(url: str) -> tuple[str, int]:
    """Course URL -> (instance, course id). Requires course/view.php?id=N."""
    instancia = instancia_desde_url(url)
    partes = urlsplit(url if "://" in url else "https://" + url)
    if f"/{RUTA_CURSO}" not in partes.path:
        raise ErrorUsuario("Indique la dirección del curso, por ejemplo https://avac.ups.edu.ec/posgrado2025/course/view.php?id=123")
    q = parse_qs(partes.query)
    ident = (q.get("id") or [""])[0]
    if not ident.isdigit():
        raise ErrorUsuario("La dirección del curso no tiene un número de curso válido (?id=...).")
    return instancia, int(ident)


def nombre_sesion(instancia: str) -> str:
    partes = urlsplit(instancia)
    host = partes.netloc.lower().replace(":", "-")
    ruta = partes.path.strip("/").replace("/", "-") or "raiz"
    return f"{host}_{ruta}.json"


def archivo_sesion(instancia: str) -> Path:
    return carpeta_sesiones() / nombre_sesion(instancia)


def sesion_para(instancia: str) -> Path:
    """Session to use: AVAC_DIAG_SESION if set, otherwise the saved one."""
    env = os.environ.get("AVAC_DIAG_SESION")
    if env:
        ruta = Path(env).expanduser()
        if not ruta.is_file():
            raise ErrorUsuario(f"AVAC_DIAG_SESION apunta a un archivo que no existe: {ruta}")
        return ruta
    ruta = archivo_sesion(instancia)
    if not ruta.is_file():
        raise ErrorUsuario(
            f"No hay una sesión guardada para {instancia}.\n"
            f"Ejecute primero: avac-diag login {instancia}"
        )
    return ruta


def proteger_carpeta(ruta: Path) -> None:
    with contextlib.suppress(OSError):
        os.chmod(ruta, 0o700)


def crear_carpeta_privada(ruta: Path) -> None:
    """mkdir -p; a folder created here gets mode 700 (an existing one is left as it is)."""
    ruta.mkdir(parents=True, exist_ok=True, mode=0o700)


def escribir_privado(ruta: Path, datos: bytes | str) -> None:
    """Write a file atomically, with mode 600 from its creation (no readable window)."""
    if isinstance(datos, str):
        datos = datos.encode("utf-8")
    ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporal = ruta.with_name(f".{ruta.name}.{os.getpid()}.tmp")
    fd = os.open(temporal, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
        os.replace(temporal, ruta)
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise


def escribir_json_privado(ruta: Path, datos: Any) -> None:
    """Write `datos` as indented UTF-8 JSON with escribir_privado (mode 600)."""
    escribir_privado(ruta, json.dumps(datos, ensure_ascii=False, indent=2))


def leer_json(ruta: Path) -> Any:
    """Read a JSON file; a missing or invalid file is an ErrorUsuario."""
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ErrorUsuario(f"No existe {ruta}") from exc
    except ValueError as exc:
        raise ErrorUsuario(f"{ruta} no es un JSON válido: {exc}") from exc


def ruta_criterios(explicita: str | None = None) -> Path:
    """Criteria file: --criterios > AVAC_DIAG_CRITERIOS > repo checkout > package data."""
    candidatos: list[Path] = []
    if explicita:
        p = Path(explicita).expanduser()
        if not p.is_file():
            raise ErrorUsuario(f"No existe el archivo de criterios: {p}")
        return p
    env = os.environ.get("AVAC_DIAG_CRITERIOS")
    if env:
        candidatos.append(Path(env).expanduser())
    candidatos.append(Path(__file__).resolve().parents[2] / "criterios" / "criterios.yaml")
    candidatos.append(Path(__file__).resolve().parent / "data" / "criterios.yaml")
    for p in candidatos:
        if p.is_file():
            return p
    raise ErrorUsuario("No se encontró criterios.yaml. Indique la ruta con --criterios.")


def ruta_mis_criterios(explicita: str | None = None) -> Path | None:
    """Teacher's criteria: --mis-criterios > AVAC_DIAG_MIS_CRITERIOS > $AVAC_DIAG_HOME/mis-criterios.md if present."""
    if explicita:
        p = Path(explicita).expanduser()
        if not p.is_file():
            raise ErrorUsuario(f"No existe el archivo de criterios propios: {p}")
        return p
    env = os.environ.get("AVAC_DIAG_MIS_CRITERIOS")
    if env:
        p = Path(env).expanduser()
        if not p.is_file():
            raise ErrorUsuario(f"AVAC_DIAG_MIS_CRITERIOS apunta a un archivo que no existe: {p}")
        return p
    p = home() / "mis-criterios.md"
    return p if p.is_file() else None
