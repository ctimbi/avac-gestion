"""Command line interface for avac-diag: parse arguments, call one action, print, map errors."""

from __future__ import annotations

import argparse
import contextlib
import sys

from avac_diag import __version__
from avac_diag.config import ErrorUsuario, instancia_desde_url
from avac_diag.privacy import ocultar_secretos, resumen_error


def _imprimir(lineas: list[str]) -> int:
    for linea in lineas:
        print(linea)
    return 0


def cmd_verificar(_args: argparse.Namespace) -> int:
    from avac_diag.verify import verificar

    return verificar()


def cmd_instalar_navegador(_args: argparse.Namespace) -> int:
    from avac_diag.verify import instalar_navegador

    return instalar_navegador()


def cmd_instalar_skills(args: argparse.Namespace) -> int:
    from avac_diag.skills import instalar

    informe = instalar(claude=args.claude, codex=args.codex, todas=args.todas, forzar=args.forzar)
    _imprimir(informe.mensajes())
    return 1 if informe.omitidas and not informe.cambios else 0


def cmd_desinstalar_skills(args: argparse.Namespace) -> int:
    from avac_diag.skills import desinstalar

    return _imprimir(desinstalar(claude=args.claude, codex=args.codex, forzar=args.forzar).mensajes())


def cmd_login(args: argparse.Namespace) -> int:
    from avac_diag.login import iniciar_sesion

    ruta = iniciar_sesion(instancia_desde_url(args.instancia))
    return _imprimir([f"Sesión guardada en {ruta}"])


def cmd_logout(args: argparse.Namespace) -> int:
    from avac_diag.login import borrar_sesiones

    if args.todas == bool(args.instancia):
        raise ErrorUsuario("Indique la instancia (avac-diag logout <url-instancia>) o use --todas.")
    instancia = instancia_desde_url(args.instancia) if args.instancia else None
    borradas = borrar_sesiones(instancia)
    if borradas:
        return _imprimir([f"Se borraron {len(borradas)} sesión(es) guardada(s)."])
    return _imprimir(["No había sesiones guardadas" + (f" para {instancia}." if instancia else ".")])


def cmd_leer(args: argparse.Namespace) -> int:
    from avac_diag.acciones import leer_curso

    lectura = leer_curso(args.url_curso, args.salida, limite=args.limite, pausa=args.pausa,
                         con_plan=not args.sin_plan)
    return _imprimir(lectura.mensajes())


def cmd_ra(args: argparse.Namespace) -> int:
    from avac_diag.acciones import extraer_ra

    return _imprimir(extraer_ra(args.archivo, args.salida).mensajes())


def cmd_evaluar(args: argparse.Namespace) -> int:
    from avac_diag.acciones import evaluar_carpeta

    return _imprimir(evaluar_carpeta(args.carpeta, args.criterios, args.mis_criterios,
                                     args.sin_mis_criterios).mensajes())


def cmd_informe(args: argparse.Namespace) -> int:
    from avac_diag.acciones import escribir_informe

    return _imprimir(escribir_informe(args.carpeta).mensajes())


def cmd_plantilla_criterios(args: argparse.Namespace) -> int:
    from avac_diag.acciones import escribir_plantilla

    return _imprimir(escribir_plantilla(args.ruta, args.forzar).mensajes())


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="avac-diag",
        description="Diagnóstico de solo lectura de un aula del AVAC (Moodle 4.5).",
    )
    p.add_argument("--version", action="version", version=f"avac-diag {__version__}")
    sub = p.add_subparsers(dest="comando", required=True, metavar="comando")

    s = sub.add_parser("verificar",
                       help="Revisa Python, Playwright, Chromium, los criterios, las skills y las sesiones guardadas.")
    s.set_defaults(func=cmd_verificar)

    s = sub.add_parser("instalar-navegador", help="Instala Chromium para Playwright.")
    s.set_defaults(func=cmd_instalar_navegador)

    s = sub.add_parser("instalar-skills",
                       help="Copia las skills en su carpeta personal de Claude y de Codex (app de escritorio o CLI).")
    s.add_argument("--claude", action="store_true", help="Solo para Claude (~/.claude/skills)")
    s.add_argument("--codex", action="store_true", help="Solo para Codex (~/.agents/skills)")
    s.add_argument("--todas", action="store_true",
                   help="Para Claude y Codex, aunque no estén instalados (por defecto, los que se detectan)")
    s.add_argument("--forzar", action="store_true",
                   help="Reemplaza también una skill con el mismo nombre que no instaló esta herramienta")
    s.set_defaults(func=cmd_instalar_skills)

    s = sub.add_parser("desinstalar-skills", help="Quita las skills que instaló «instalar-skills».")
    s.add_argument("--claude", action="store_true", help="Solo de Claude")
    s.add_argument("--codex", action="store_true", help="Solo de Codex")
    s.add_argument("--forzar", action="store_true",
                   help="Quita también una skill con el mismo nombre que no instaló esta herramienta")
    s.set_defaults(func=cmd_desinstalar_skills)

    s = sub.add_parser("login", help="Abre el navegador para que usted inicie sesión y guarda la sesión.")
    s.add_argument("instancia", help="URL de la instancia, por ejemplo https://avac.ups.edu.ec/posgrado2025")
    s.set_defaults(func=cmd_login)

    s = sub.add_parser("logout", help="Borra la sesión guardada de una instancia (o todas con --todas).")
    s.add_argument("instancia", nargs="?", help="URL de la instancia, por ejemplo https://avac.ups.edu.ec/posgrado2025")
    s.add_argument("--todas", action="store_true", help="Borra todas las sesiones guardadas")
    s.set_defaults(func=cmd_logout)

    s = sub.add_parser("leer", help="Lee el aula (solo lectura) y escribe aula.json.")
    s.add_argument("url_curso", help="URL del curso: …/course/view.php?id=123")
    s.add_argument("--salida", help="Carpeta de salida (por defecto diagnostico-aula-<id>)")
    s.add_argument("--limite", type=int, help="Detalla solo los primeros N módulos (para pruebas)")
    s.add_argument("--pausa", type=float, default=0.6, help="Segundos entre páginas (por defecto 0.6)")
    s.add_argument("--sin-plan", action="store_true", help="No busca ni descarga el plan analítico del aula")
    s.set_defaults(func=cmd_leer)

    s = sub.add_parser("ra", help="Extrae los resultados de aprendizaje del plan analítico (PDF, .docx, .txt o .md).")
    s.add_argument("archivo", nargs="?",
                   help="Archivo del plan analítico. Si se omite, usa el que «leer» descargó en la carpeta de salida.")
    s.add_argument("--salida", help="Carpeta de salida (por defecto la actual)")
    s.set_defaults(func=cmd_ra)

    s = sub.add_parser("evaluar", help="Aplica los criterios automáticos y escribe evaluacion.json.")
    s.add_argument("carpeta", help="Carpeta con aula.json (y ra.json si existe)")
    s.add_argument("--criterios", help="Ruta de criterios.yaml (por defecto, el del repositorio o el incluido)")
    s.add_argument("--mis-criterios", help="Ruta de mis-criterios.md, con criterios propios del docente "
                                           "(por defecto, ~/.avac-gestion/mis-criterios.md si existe)")
    s.add_argument("--sin-mis-criterios", action="store_true", help="Evalúa solo con los criterios base")
    s.set_defaults(func=cmd_evaluar)

    s = sub.add_parser("informe",
                       help="Escribe el informe del diagnóstico (diagnostico.md y .html) desde diagnostico.json.")
    s.add_argument("carpeta", help="Carpeta con diagnostico.json (por ejemplo diagnostico-aula-123)")
    s.set_defaults(func=cmd_informe)

    s = sub.add_parser("plantilla-criterios",
                       help="Escribe una plantilla de mis-criterios.md para agregar criterios propios.")
    s.add_argument("ruta", nargs="?", help="Dónde escribirla (por defecto ~/.avac-gestion/mis-criterios.md)")
    s.add_argument("--forzar", action="store_true", help="Reemplaza el archivo si ya existe")
    s.set_defaults(func=cmd_plantilla_criterios)
    return p


def _salida_utf8() -> None:
    for flujo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(flujo, "reconfigure", None)
        if reconfigurar is None:
            continue
        with contextlib.suppress(ValueError):
            reconfigurar(encoding="utf-8", errors="replace")


_SENALES_SIN_CONEXION = (
    "ENOTFOUND", "EAI_AGAIN", "ECONNREFUSED", "ENETUNREACH",
    "ERR_NAME_NOT_RESOLVED", "ERR_INTERNET_DISCONNECTED", "ERR_NETWORK_ACCESS_DENIED",
)
MENSAJE_SIN_CONEXION = (
    "Sin conexión con el AVAC. Compruebe su conexión a internet. Si un asistente de IA "
    "ejecuta este comando, debe hacerlo fuera del sandbox (con permisos elevados)."
)


def _sin_conexion(detalle: str) -> bool:
    """True when an error means the AVAC could not be reached."""
    return any(senal in detalle for senal in _SENALES_SIN_CONEXION)


def main(argv: list[str] | None = None) -> int:
    _salida_utf8()
    args = construir_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ErrorUsuario as exc:
        print(f"Error: {ocultar_secretos(str(exc))}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Cancelado.", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - no traceback: it may carry the session cookie
        detalle = resumen_error(exc)
        if _sin_conexion(detalle):
            print(f"Error: {MENSAJE_SIN_CONEXION}\nDetalle: {detalle}", file=sys.stderr)
        else:
            print(f"Error inesperado ({type(exc).__name__}): {detalle}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
