"""`avac-diag verificar`: environment checks."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from avac_diag import __version__
from avac_diag.config import ErrorUsuario, carpeta_sesiones, ruta_criterios, ruta_mis_criterios
from avac_diag.privacy import resumen_error


def _linea(estado: bool, texto: str) -> None:
    print(f"[{'OK' if estado else 'FALTA'}] {texto}")


def _verificar_playwright() -> bool:
    """Playwright is installed and its Chromium (needed for «login») is present."""
    try:
        import importlib.metadata as md

        from playwright.sync_api import sync_playwright
    except ImportError:
        _linea(False, "Playwright no está instalado. Reinstale avac-diag.")
        return False
    _linea(True, f"Playwright {md.version('playwright')}")
    try:
        with sync_playwright() as pw:
            ruta = Path(pw.chromium.executable_path)
    except Exception as exc:  # noqa: BLE001
        _linea(False, f"Chromium de Playwright ({resumen_error(exc)})")
        return False
    cr_ok = ruta.exists()
    _linea(cr_ok, "Chromium de Playwright (necesario para «login»)"
           + ("" if cr_ok else ". Ejecute: avac-diag instalar-navegador"))
    return cr_ok


def _verificar_criterios() -> bool:
    try:
        _linea(True, f"Criterios: {ruta_criterios()}")
    except ErrorUsuario as exc:
        _linea(False, str(exc))
        return False
    return True


def _verificar_mis_criterios() -> bool:
    """The teacher's mis-criterios.md, if there is one, must parse."""
    from avac_diag.mis_criterios import cargar

    try:
        ruta = ruta_mis_criterios()
        if ruta is None:
            return True
        mis = cargar(ruta)
    except ErrorUsuario as exc:
        _linea(False, f"Criterios propios: {exc}")
        return False
    _linea(True, f"Criterios propios: {ruta} ({len(mis.criterios)} criterios, {len(mis.no_usar)} en «No usar»)")
    return True


def _listar_skills() -> None:
    """Informative only: the skills may also come from a plugin, which is not visible here."""
    from avac_diag.skills import SKILLS, instaladas

    completas = [a for a, presentes in instaladas() if len(presentes) == len(SKILLS)]
    for agente in completas:
        print(f"Skills personales en {agente.carpeta(Path.home())}: {', '.join(SKILLS)}")
    if not completas:
        print("No hay skills personales instaladas (si usa el plugin, no hacen falta). "
              "Para instalarlas en Claude o Codex: avac-diag instalar-skills")


def _listar_sesiones() -> None:
    env = os.environ.get("AVAC_DIAG_SESION")
    if env:
        _linea(Path(env).expanduser().is_file(), f"AVAC_DIAG_SESION: {env}")
    carpeta = carpeta_sesiones()
    sesiones = sorted(carpeta.glob("*.json")) if carpeta.is_dir() else []
    if not sesiones:
        print(f"No hay sesiones guardadas en {carpeta}. Use: avac-diag login <url-instancia>")
        return
    print(f"Sesiones guardadas en {carpeta}:")
    for s in sesiones:
        fecha = datetime.fromtimestamp(s.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        print(f"  - {s.stem} (guardada {fecha})")


def verificar() -> int:
    print(f"avac-diag {__version__}")
    py_ok = sys.version_info >= (3, 11)
    _linea(py_ok, f"Python {platform.python_version()} ({platform.system()} {platform.machine()})")
    ok = py_ok
    ok = _verificar_playwright() and ok
    ok = _verificar_criterios() and ok
    ok = _verificar_mis_criterios() and ok
    _listar_skills()
    _listar_sesiones()
    print("Todo listo." if ok else "Hay elementos pendientes.")
    return 0 if ok else 1


def instalar_navegador() -> int:
    """Install Playwright's Chromium with the tool's own Python; returns the exit code."""
    print("Instalando Chromium para Playwright…", file=sys.stderr)
    return subprocess.call([sys.executable, "-m", "playwright", "install", "chromium"])
