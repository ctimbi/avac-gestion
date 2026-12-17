"""Interactive sign-in: the user signs in (Microsoft SSO) in a visible Chromium window."""

from __future__ import annotations

import contextlib
import json
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from avac_diag.config import ErrorUsuario, archivo_sesion, carpeta_sesiones, escribir_privado, proteger_carpeta
from avac_diag.moodle_selectores import FRAGMENTO_LOGIN, RUTA_INICIO_SESION, SEL_FORMULARIO_LOGIN_JS
from avac_diag.privacy import resumen_error

if TYPE_CHECKING:
    from playwright.sync_api import Page

ESPERA_MAXIMA_S = 300

_JS_SESION = f"""() => {{
  const ok = !!(window.M && M.cfg && M.cfg.sesskey);
  const formulario = document.querySelector('{SEL_FORMULARIO_LOGIN_JS}');
  return ok && !formulario;
}}"""


def _sesion_lista(pagina: Page, instancia: str) -> bool:
    url = pagina.url or ""
    if not url.startswith(instancia + "/") or FRAGMENTO_LOGIN in url:
        return False
    try:
        return bool(pagina.evaluate(_JS_SESION))
    except Exception:  # noqa: BLE001 - page may be navigating
        return False


def _dominio_coincide(host: str, dominio: str) -> bool:
    """Cookie domain matching (RFC 6265): the cookie would be sent to `host`."""
    dominio = (dominio or "").lower().lstrip(".")
    return bool(dominio) and (host == dominio or host.endswith("." + dominio))


def filtrar_estado(estado: Any, instancia: str) -> dict[str, list[Any]]:
    """Keep only the cookies and the storage of the instance host.

    The sign-in also leaves cookies of the identity provider (Microsoft SSO); they
    are not needed to read the course, so they are never written to disk.
    """
    partes = urlsplit(instancia)
    host = (partes.hostname or "").lower()
    origen = f"{partes.scheme}://{partes.netloc.lower()}"
    return {
        "cookies": [c for c in estado.get("cookies") or [] if _dominio_coincide(host, c.get("domain", ""))],
        "origins": [o for o in estado.get("origins") or [] if (o.get("origin") or "").lower() == origen],
    }


def guardar_sesion(destino: Path, estado: Any, instancia: str) -> None:
    escribir_privado(destino, json.dumps(filtrar_estado(estado, instancia), ensure_ascii=False))


def borrar_sesiones(instancia: str | None) -> list[Path]:
    """Delete the saved session of `instancia`, or every saved session when it is None."""
    if instancia is not None:
        candidatas = [archivo_sesion(instancia)]
    else:
        carpeta = carpeta_sesiones()
        candidatas = sorted(carpeta.glob("*.json")) if carpeta.is_dir() else []
    borradas = []
    for ruta in candidatas:
        if ruta.is_file():
            ruta.unlink()
            borradas.append(ruta)
    return borradas


def iniciar_sesion(instancia: str, espera_s: int = ESPERA_MAXIMA_S) -> Path:
    """Open a visible browser at <instance>/login/index.php and save the storageState."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    destino = archivo_sesion(instancia)
    destino.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    proteger_carpeta(destino.parent)

    print(f"Se abrirá un navegador. Inicie sesión en {instancia} con su cuenta institucional.", file=sys.stderr)
    print(f"Tiene hasta {espera_s // 60} minutos. No cierre la ventana hasta que se lo indiquemos.", file=sys.stderr)
    with sync_playwright() as pw:
        try:
            navegador = pw.chromium.launch(headless=False)
        except PlaywrightError as exc:
            raise ErrorUsuario(
                "No se pudo abrir Chromium. Ejecute: avac-diag instalar-navegador\n"
                f"Detalle: {resumen_error(exc)}"
            ) from exc
        try:
            contexto = navegador.new_context()
            pagina = contexto.new_page()
            pagina.goto(f"{instancia}/{RUTA_INICIO_SESION}")
            limite = time.monotonic() + espera_s
            while time.monotonic() < limite:
                if not navegador.is_connected():
                    raise ErrorUsuario("Se cerró el navegador antes de terminar el inicio de sesión.")
                if any(_sesion_lista(p, instancia) for p in contexto.pages):
                    guardar_sesion(destino, contexto.storage_state(), instancia)
                    print("Sesión iniciada. Ya puede cerrar el navegador.", file=sys.stderr)
                    return destino
                time.sleep(2)
            raise ErrorUsuario("Se agotó el tiempo de espera (5 minutos) sin completar el inicio de sesión.")
        except PlaywrightError as exc:
            raise ErrorUsuario(f"El navegador se cerró o falló: {resumen_error(exc)}") from exc
        finally:
            with contextlib.suppress(Exception):
                navegador.close()
