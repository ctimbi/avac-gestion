"""What each CLI command does: read the course, extract the learning outcomes, evaluate, write the report.

The CLI (cli.py) only parses arguments, calls one of these functions, prints the
lines it returns and maps errors to exit codes. Errors meant for the user are
raised as ErrorUsuario.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Modules, not names: tests replace reader.TransportePlaywright and plan.buscar_plan.
from avac_diag import plan, reader
from avac_diag.config import (
    ErrorUsuario,
    crear_carpeta_privada,
    curso_desde_url,
    escribir_json_privado,
    escribir_privado,
    home,
    leer_json,
    ruta_criterios,
    ruta_mis_criterios,
    sesion_para,
)
from avac_diag.privacy import NOTA_DATOS, Guardia, RutaNoPermitida, limpiar, resumen_error
from avac_diag.tipos import Aula, Evaluacion, PlanAnalitico, Resumen

# ---------------------------------------------------------------- leer


@dataclass
class Lectura:
    aula: Aula
    destino: Path

    def mensajes(self) -> list[str]:
        secciones = self.aula["secciones"]
        n_mod = sum(len(s["modulos"]) for s in secciones)
        return [
            f"Aula leída: {len(secciones)} secciones, {n_mod} módulos, {len(self.aula['avisos'])} avisos.",
            *plan.describir_plan(self.aula.get("plan_analitico")),
            f"Archivo: {self.destino}",
        ]


def leer_curso(url_curso: str, salida: str | None = None, limite: int | None = None, pausa: float = 0.6,
               con_plan: bool = True) -> Lectura:
    """Read the course into <salida>/aula.json and, with con_plan, download its syllabus."""
    instancia, curso_id = curso_desde_url(url_curso)
    sesion = sesion_para(instancia)
    carpeta = Path(salida or f"diagnostico-aula-{curso_id}")
    destino = carpeta / "aula.json"
    transporte = reader.TransportePlaywright(sesion)
    try:
        lector = reader.Lector(Guardia(instancia, curso_id), transporte, pausa=pausa)
        aula = _leer_aula(lector, limite, instancia)
        reader.marcar_fecha_inicio_sin_definir(aula)
        crear_carpeta_privada(carpeta)
        # Saved before the syllabus search, so an expired session there keeps the reading.
        escribir_json_privado(destino, aula)
        if con_plan:
            lector.registro("Buscando el plan analítico en el aula…")
            aula["plan_analitico"] = _buscar_plan(lector, aula, carpeta, instancia)
            escribir_json_privado(destino, aula)
    finally:
        transporte.cerrar()
    return Lectura(aula, destino)


def _leer_aula(lector: reader.Lector, limite: int | None, instancia: str) -> Aula:
    try:
        return reader.leer_aula(lector, limite=limite)
    except reader.SesionExpirada as exc:
        raise ErrorUsuario(f"La sesión guardada ya no es válida. Ejecute: avac-diag login {instancia}") from exc
    except (RutaNoPermitida, reader.PaginaNoDisponible) as exc:
        raise ErrorUsuario(
            "No tiene acceso de edición a este curso o la página no está disponible: "
            f"{resumen_error(exc)}"
        ) from exc


def _buscar_plan(lector: reader.Lector, aula: Aula, carpeta: Path, instancia: str) -> PlanAnalitico:
    try:
        return limpiar(plan.buscar_plan(lector, aula, carpeta))
    except reader.SesionExpirada as exc:
        raise ErrorUsuario(
            f"El aula quedó guardada en {carpeta / 'aula.json'}, pero la sesión venció mientras se buscaba el plan "
            f"analítico. Ejecute: avac-diag login {instancia} y vuelva a ejecutar «leer»."
        ) from exc


# ---------------------------------------------------------------- ra

_EXTENSIONES_PLAN = (".pdf", ".docx", ".txt", ".md")


@dataclass
class ExtraccionRa:
    datos: dict[str, Any]
    destino: Path
    origen: list[str] = field(default_factory=list)  # which syllabus of the course was used

    def mensajes(self) -> list[str]:
        if self.datos["ra"]:
            resultado = f"Se extrajeron {len(self.datos['ra'])} resultados de aprendizaje."
        elif self.datos["seccion_encontrada"]:
            resultado = "Se encontró la sección, pero no se separaron los resultados. Revise «texto» en ra.json."
        else:
            resultado = "No se encontró la sección «Resultados de aprendizaje». El texto completo está en «texto»."
        unidades = self.datos.get("unidades") or []
        if unidades:
            resultado += (f" Unidades del programa: {len(unidades)}, con contenidos, resultado de aprendizaje "
                          "e indicador de logro de cada una.")
        return [*self.origen, resultado, f"Archivo: {self.destino}"]


def plan_en_carpeta(carpeta: Path) -> tuple[Path, PlanAnalitico | None]:
    """The syllabus downloaded by `leer` into carpeta (plan_analitico.*) and its aula.json entry."""
    plan_aula = None
    aula_ruta = carpeta / "aula.json"
    if aula_ruta.is_file():
        plan_aula = leer_json(aula_ruta).get("plan_analitico") or None
    if plan_aula and plan_aula.get("archivo") and (carpeta / plan_aula["archivo"]).is_file():
        return carpeta / plan_aula["archivo"], plan_aula
    for ext in _EXTENSIONES_PLAN:
        ruta = carpeta / f"{plan.NOMBRE_ARCHIVO}{ext}"
        if ruta.is_file():
            return ruta, plan_aula
    raise ErrorUsuario(
        f"No hay un plan analítico descargado en {carpeta}. "
        "Indique el archivo: avac-diag ra <archivo.pdf|.docx|.txt|.md> --salida <carpeta>"
    )


def extraer_ra(archivo: str | None, salida: str | None) -> ExtraccionRa:
    """Learning outcomes of `archivo`, or of the syllabus `leer` saved in `salida`, into <salida>/ra.json."""
    from avac_diag.ra import extraer_desde_archivo

    carpeta = Path(salida or ".")
    origen: list[str] = []
    if archivo:
        datos = extraer_desde_archivo(Path(archivo))
        datos["origen"] = "archivo"
    else:
        ruta, plan_aula = plan_en_carpeta(carpeta)
        datos = extraer_desde_archivo(ruta)
        datos["origen"] = "aula"
        modulo = plan_aula.get("modulo") if plan_aula else None
        if modulo:
            datos["modulo"] = modulo
        origen.append(f"Se usa el plan analítico del aula: {ruta.name}"
                      + (f" («{modulo['nombre']}»)" if modulo else ""))
    destino = carpeta / "ra.json"
    escribir_json_privado(destino, datos)
    return ExtraccionRa(datos, destino, origen)


# ---------------------------------------------------------------- evaluar


@dataclass
class ResultadoEvaluacion:
    evaluacion: Evaluacion
    destino: Path
    mis_ruta: Path | None = None

    def mensajes(self) -> list[str]:
        r: Resumen = self.evaluacion["resumen"]
        lineas = [
            f"Criterios automáticos: {r['cumple']} cumple, {r['parcial']} parcial, {r['no_cumple']} no cumple, "
            f"{r['no_aplica']} no aplica, {r['no_verificable']} no verificable.",
            f"Criterios de juicio pendientes: {r['pendientes_juicio']}.",
        ]
        propios = self.evaluacion.get("criterios_propios")
        if propios is not None:
            desactivados = self.evaluacion.get("desactivados") or []
            ids = f" ({', '.join(str(d['id']) for d in desactivados)})" if desactivados else ""
            lineas.append(f"Criterios propios del docente: {propios['cantidad']} (de {self.mis_ruta}). "
                          f"Criterios base desactivados: {len(desactivados)}{ids}.")
        if self.evaluacion.get("avisos"):
            lineas.append(f"Avisos: {len(self.evaluacion['avisos'])}. Véalos en «avisos» de evaluacion.json.")
        lineas.append(f"Archivo: {self.destino}")
        return lineas


def evaluar_carpeta(carpeta_txt: str, criterios: str | None = None, mis_criterios: str | None = None,
                    sin_mis_criterios: bool = False) -> ResultadoEvaluacion:
    """Evaluate <carpeta>/aula.json (+ ra.json) into evaluacion.json and one juicio/<id>.json per judgment.

    The teacher's mis-criterios.md (see ruta_mis_criterios) is added unless sin_mis_criterios.
    """
    from avac_diag.evaluate import cargar_criterios, evaluar
    from avac_diag.mis_criterios import cargar

    carpeta = Path(carpeta_txt)
    aula = leer_json(carpeta / "aula.json")
    ra_ruta = carpeta / "ra.json"
    ra = leer_json(ra_ruta) if ra_ruta.is_file() else None
    ruta = ruta_criterios(criterios)
    if sin_mis_criterios and mis_criterios:
        raise ErrorUsuario("Use --mis-criterios o --sin-mis-criterios, no los dos.")
    mis_ruta = None if sin_mis_criterios else ruta_mis_criterios(mis_criterios)
    mis = cargar(mis_ruta) if mis_ruta else None
    resultado = evaluar(aula, cargar_criterios(ruta), ra, mis)
    resultado["criterios_archivo"] = ruta.name
    _guardar_extractos(resultado, carpeta / "juicio")
    _guardar_alineamiento(resultado, aula, ra, carpeta / "juicio")
    destino = carpeta / "evaluacion.json"
    escribir_json_privado(destino, resultado)
    return ResultadoEvaluacion(resultado, destino, mis_ruta)


# ---------------------------------------------------------------- informe


@dataclass
class InformeEscrito:
    archivos: list[Path]

    def mensajes(self) -> list[str]:
        return ["Informe del diagnóstico escrito en:", *(f"- {ruta}" for ruta in self.archivos)]


def escribir_informe(carpeta_txt: str) -> InformeEscrito:
    """<carpeta>/diagnostico.json → diagnostico.md and diagnostico.html."""
    from avac_diag import informe

    ruta = Path(carpeta_txt)
    carpeta = ruta.parent if ruta.is_file() else ruta
    archivo = carpeta / "diagnostico.json"
    if not archivo.is_file():
        raise ErrorUsuario(f"No existe {archivo}. La IA lo escribe al final del diagnóstico "
                           "(skill diagnosticar-aula); después se ejecuta: avac-diag informe <carpeta>")
    documento = informe.construir(informe.cargar(leer_json(archivo)))
    md, html = carpeta / "diagnostico.md", carpeta / "diagnostico.html"
    escribir_privado(md, informe.a_markdown(documento))
    escribir_privado(html, informe.a_html(documento))
    return InformeEscrito([md, html])


# ---------------------------------------------------------------- plantilla-criterios


@dataclass
class Plantilla:
    destino: Path
    automatica: bool  # in the default place, so «evaluar» uses it without --mis-criterios

    def mensajes(self) -> list[str]:
        uso = ("«avac-diag evaluar» la usa automáticamente." if self.automatica
               else f"Úsela con: avac-diag evaluar <carpeta> --mis-criterios {self.destino}")
        return [
            f"Plantilla escrita en {self.destino}",
            "Ábrala con un editor de texto: escriba sus criterios siguiendo el ejemplo y, "
            "si quiere, anote en «No usar» los criterios base que no aplican a su aula.",
            uso,
        ]


def escribir_plantilla(ruta: str | None = None, forzar: bool = False) -> Plantilla:
    """Write the commented mis-criterios.md template (mode 600); never overwrite without forzar."""
    from avac_diag.mis_criterios import NOMBRE_ARCHIVO, plantilla

    por_defecto = home() / NOMBRE_ARCHIVO
    destino = Path(ruta).expanduser() if ruta else por_defecto
    if destino.is_dir():
        destino = destino / NOMBRE_ARCHIVO
    if destino.exists() and not forzar:
        raise ErrorUsuario(f"Ya existe {destino}. Para reemplazarlo por la plantilla, use --forzar "
                           "(se pierde lo que tenga).")
    escribir_privado(destino, plantilla())
    return Plantilla(destino, destino.resolve() == por_defecto.resolve())


def _guardar_alineamiento(resultado: Evaluacion, aula: Aula, ra: dict[str, Any] | None, juicio_dir: Path) -> None:
    """juicio/alineamiento.json: RA, units of the syllabus and each graded activity with its instructions."""
    from avac_diag.evaluate import extracto_alineamiento

    archivo = juicio_dir / "alineamiento.json"
    datos = limpiar({"_nota": NOTA_DATOS, **extracto_alineamiento(aula, ra)})
    escribir_privado(archivo, json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
    resultado["alineamiento"]["extracto_archivo"] = f"juicio/{archivo.name}"


def _guardar_extractos(resultado: Evaluacion, juicio_dir: Path) -> None:
    """Each judgment extract goes to its own compact file, so the AI reads one criterion at a
    time instead of loading every extract at once."""
    crear_carpeta_privada(juicio_dir)
    for viejo in juicio_dir.glob("*.json"):
        viejo.unlink()
    for p in resultado.get("pendientes_juicio", []):
        extracto = {"_nota": NOTA_DATOS, **p.pop("extracto", {})}
        texto = json.dumps(extracto, ensure_ascii=False, separators=(",", ":"))
        archivo = juicio_dir / f"{p['id']}.json"
        escribir_privado(archivo, texto)
        p["extracto_archivo"] = f"juicio/{archivo.name}"
        p["extracto_kb"] = round(len(texto.encode("utf-8")) / 1024, 1)
