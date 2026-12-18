"""Why Chromium could not start, in words the teacher can act on (shared by «login» and «informe»)."""

from __future__ import annotations


def motivo_fallo_navegador(detalle: str, que: str = "abrir la ventana") -> str:
    """Explain why the browser could not start, with the fix; `que` says what could not be done."""
    if "EPERM" in detalle or "operation not permitted" in detalle.lower():
        return (f"No se pudo {que}: el sistema no dio permiso. Si un asistente de IA ejecuta "
                "este comando, debe hacerlo fuera del sandbox (con permisos elevados).")
    return "No se pudo abrir Chromium. Ejecute: avac-diag instalar-navegador"
