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
from avac_diag.moodle_selectores import (
    FRAGMENTO_LOGIN,
    RUTA_INICIO_SESION,
    SEL_BOTON_SSO,
    SEL_FORMULARIO_LOGIN_JS,
)
from avac_diag.privacy import resumen_error

if TYPE_CHECKING:
    from playwright.sync_api import Page

ESPERA_MAXIMA_S = 600
AVISO_CADA_S = 60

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


def _motivo_fallo_navegador(detalle: str) -> str:
    """Explain why the sign-in browser could not start, with the fix."""
    if "EPERM" in detalle or "operation not permitted" in detalle.lower():
        return ("No se pudo abrir la ventana: el sistema no dio permiso. Si un asistente de IA ejecuta "
                "este comando, debe hacerlo fuera del sandbox (con permisos elevados).")
    return "No se pudo abrir Chromium. Ejecute: avac-diag instalar-navegador"


def _esperar(contexto: Any, segundos: float) -> None:
    """Wait while letting Playwright process browser events.

    With the sync API, ``time.sleep`` blocks the event loop, so ``page.url`` and
    ``context.pages`` stop updating and a finished sign-in is never seen.
    """
    paginas = list(contexto.pages)
    if paginas:
        with contextlib.suppress(Exception):
            paginas[0].wait_for_timeout(segundos * 1000)
            return
    time.sleep(segundos)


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


def _abrir_inicio_sesion(pagina: Page, instancia: str) -> None:
    """Open the login page and, when the instance offers institutional SSO, start it.

    One click less for the teacher, and the window lands directly on the Microsoft
    sign-in instead of Moodle's own username/password form.
    """
    pagina.goto(f"{instancia}/{RUTA_INICIO_SESION}")
    with contextlib.suppress(Exception):
        pagina.bring_to_front()
        boton = pagina.locator(SEL_BOTON_SSO).first
        if boton.count():
            boton.click()


def iniciar_sesion(instancia: str, espera_s: int = ESPERA_MAXIMA_S) -> Path:
    """Open a visible browser, start the sign-in and save the storageState once signed in."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    destino = archivo_sesion(instancia)
    destino.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    proteger_carpeta(destino.parent)

    minutos = espera_s // 60
    print("Se abrirá una ventana nueva del navegador «Google Chrome for Testing».", file=sys.stderr)
    print(f"Inicie sesión en esa ventana con su cuenta institucional ({instancia}). "
          "No use su navegador habitual: la herramienta solo ve esa ventana.", file=sys.stderr)
    print(f"Tiene hasta {minutos} minutos. No cierre la ventana hasta que se lo indiquemos.", file=sys.stderr)
    with sync_playwright() as pw:
        try:
            navegador = pw.chromium.launch(headless=False)
        except PlaywrightError as exc:
            raise ErrorUsuario(f"{_motivo_fallo_navegador(str(exc))}\nDetalle: {resumen_error(exc)}") from exc
        try:
            contexto = navegador.new_context()
            _abrir_inicio_sesion(contexto.new_page(), instancia)
            inicio = time.monotonic()
            proximo_aviso = inicio + AVISO_CADA_S
            while time.monotonic() - inicio < espera_s:
                if not navegador.is_connected():
                    raise ErrorUsuario("Se cerró el navegador antes de terminar el inicio de sesión.")
                if any(_sesion_lista(p, instancia) for p in contexto.pages):
                    guardar_sesion(destino, contexto.storage_state(), instancia)
                    print("Sesión iniciada. Ya puede cerrar el navegador.", file=sys.stderr)
                    return destino
                if time.monotonic() >= proximo_aviso:
                    quedan = max(1, round((espera_s - (time.monotonic() - inicio)) / 60))
                    print(f"Esperando el inicio de sesión en la ventana «Google Chrome for Testing»… "
                          f"(quedan unos {quedan} min)", file=sys.stderr)
                    proximo_aviso += AVISO_CADA_S
                _esperar(contexto, 2)
            raise ErrorUsuario(f"Se agotó el tiempo de espera ({minutos} minutos) sin completar el inicio de sesión. "
                               f"Vuelva a ejecutar: avac-diag login {instancia}")
        except PlaywrightError as exc:
            raise ErrorUsuario(f"El navegador se cerró o falló: {resumen_error(exc)}") from exc
        finally:
            with contextlib.suppress(Exception):
                navegador.close()
