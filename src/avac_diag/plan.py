"""Find the course syllabus («plan analítico») in the course and download it.

First source: the «Documentos Académicos» block of the course page, whose web
service (block_academicdocs_get_program) returns the official syllabus PDF.
Otherwise, the course modules:
Only file resources (mod_resource) can be downloaded, through
mod/resource/view.php?id=<cmid>&redirect=1, which redirects to the
pluginfile.php URL of that module's own context. Links (url), folders and pages
with a matching name are reported as candidates, but not downloaded.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

from avac_diag import moodle_selectores as sel
from avac_diag.config import crear_carpeta_privada, escribir_privado
from avac_diag.html_utils import (
    atributo,
    contexto_id,
    curso_de_formulario,
    docs_academicos,
    normalizar,
    region_main,
    sesskey,
)
from avac_diag.privacy import AJAX_PROGRAMA, Guardia, resumen_error
from avac_diag.ra import contiene_titulo_ra, leer_texto
from avac_diag.reader import Lector, PaginaNoDisponible, SesionExpirada
from avac_diag.tipos import Aula, PlanAnalitico, Seccion

NOMBRE_ARCHIVO = "plan_analitico"
MAX_DESCARGAS = 3
MAX_BYTES = 40 * 1024 * 1024
FORMATOS_RA = {".pdf", ".docx", ".txt", ".md"}
# Any other format is saved as .bin and reported as unsupported (formato_no_admitido).
EXTENSION_NO_ADMITIDA = ".bin"
_TIPOS_EXTENSION = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "text/plain": ".txt",
}

# (pattern over the normalized module name, score). The highest score wins.
_PATRONES = (
    (re.compile(r"\b(plan|programa)(es|s)?\s+analitic"), 10),
    (re.compile(r"\bs[iy]l+ab(o|us)\b"), 9),
    (re.compile(r"\b(plan|programa)\s+(de\s+)?(la\s+)?(asignatura|materia|catedra)\b"), 8),
    (re.compile(r"\bplan\s+(docente|de\s+estudios?|de\s+curso|del\s+curso|micro\s*curricular)\b"), 6),
    (re.compile(r"\bplani+fica"), 4),  # «Planificación de actividades» (also with typos)
)
_PUNTAJE_GENERAL = 1  # unmatched files in the General section
# Below this score (e.g. «Planificación de actividades»), a file only counts as the
# syllabus when it has a «Resultados de aprendizaje» heading.
_PUNTAJE_SEGURO = 8


def puntaje_nombre(nombre: str) -> int:
    n = normalizar(nombre)
    return max((p for rx, p in _PATRONES if rx.search(n)), default=0)


def candidatos(secciones: list[Seccion]) -> list[dict[str, Any]]:
    """Modules that may be the syllabus, best first."""
    out: list[dict[str, Any]] = []
    orden = 0
    for s in secciones:
        for m in s.get("modulos", []):
            orden += 1
            if m.get("tipo") not in ("resource", "url", "folder", "page"):
                continue
            puntaje = puntaje_nombre(m.get("nombre", ""))
            if not puntaje and m["tipo"] == "resource" and s.get("numero") == 0:
                puntaje = _PUNTAJE_GENERAL
            if not puntaje:
                continue
            # The General section and visible modules come first on a tie.
            out.append({
                "cmid": m["cmid"], "tipo": m["tipo"], "nombre": m.get("nombre", ""),
                "seccion": s.get("numero"), "visible": bool(m.get("visible", True)),
                "puntaje": puntaje, "_orden": (-puntaje, s.get("numero") != 0, not m.get("visible", True), orden),
            })
    out.sort(key=lambda c: c["_orden"])
    for c in out:
        c.pop("_orden")
    return out


def _extension(url: str, tipo: str) -> str:
    """Extension of the downloaded file, only from the allowlist (FORMATOS_RA); otherwise .bin."""
    nombre = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    sufijo = Path(nombre).suffix.lower()
    if not sufijo:
        sufijo = _TIPOS_EXTENSION.get(tipo.split(";")[0].strip().lower(), "")
    return sufijo if sufijo in FORMATOS_RA else EXTENSION_NO_ADMITIDA


def _enlace_archivo(html: str, guardia: Guardia, ctx: int) -> str | None:
    """pluginfile.php link of the resource inside a Moodle page (embed/popup display).

    Only real link attributes inside #region-main are considered, never text that
    merely looks like a URL.
    """
    main = region_main(html)
    if main is None:
        return None
    for etiqueta, nombre_attr in sel.ENLACES_RECURSO:
        for nodo in main.find_all(etiqueta, attrs={nombre_attr: True}):
            valor = atributo(nodo, nombre_attr).strip()
            if sel.FRAGMENTO_ARCHIVO not in valor:
                continue
            url = urljoin(guardia.instancia + "/", valor)
            try:
                guardia.verificar(url)
                if guardia.contexto_de_archivo(url) == ctx and sel.FRAGMENTO_CONTENIDO_RECURSO in unquote(url):
                    return url
            except Exception:  # noqa: BLE001 - foreign links are simply skipped
                continue
    return None


def descargar_recurso(lector: Lector, cmid: int) -> tuple[bytes, str]:
    """Download the file of resource `cmid`. Returns (bytes, extension)."""
    g = lector.guardia
    ctx = g.contextos_recurso.get(cmid)
    if ctx is None:
        # The module was not detailed (e.g. --limite): its settings page gives the context.
        html = lector.abrir(lector.url(sel.RUTA_AJUSTES_MODULO, update=cmid))
        ctx = contexto_id(html)
        if not ctx:
            raise ValueError("no se encontró el contexto del recurso")
        if curso_de_formulario(html) != g.curso_id:
            raise ValueError("el recurso no pertenece al curso indicado")
        g.contextos_recurso[cmid] = ctx
    resp = lector.abrir(lector.url(sel.RUTA_RECURSO, id=cmid, redirect=1), binario=True)
    if g.contexto_de_archivo(resp.url) is None:
        # Moodle showed a page (embedded or pop-up display): follow its file link.
        enlace = _enlace_archivo(resp.texto or "", g, ctx)
        if not enlace:
            raise ValueError("Moodle no entregó el archivo del recurso")
        resp = lector.abrir(enlace, binario=True)
    if g.contexto_de_archivo(resp.url) != ctx:
        raise ValueError("el archivo no pertenece al recurso indicado")
    contenido = resp.contenido or b""
    if not contenido:
        raise ValueError("el archivo está vacío")
    if len(contenido) > MAX_BYTES:
        raise ValueError("el archivo es demasiado grande")
    return contenido, _extension(resp.url, resp.tipo)


NOMBRE_BLOQUE = "Programa Analítico de la asignatura (bloque Documentos Académicos)"


def descargar_programa_bloque(lector: Lector) -> bytes | None:
    """Syllabus PDF from the «Documentos Académicos» block, or None if the course has no such block."""
    try:
        html = lector.abrir(lector.url(sel.RUTA_CURSO, id=lector.guardia.curso_id))
    except PaginaNoDisponible:
        return None  # without the course page there is no block to look at; the modules are tried next
    datos, clave = docs_academicos(html), sesskey(html)
    if datos is None or clave is None:
        return None
    lector.guardia.docs_academicos = datos
    cuerpo = json.dumps([{"index": 0, "methodname": AJAX_PROGRAMA,
                          "args": {"shortname": datos[0], "email": datos[1]}}])
    texto = lector.abrir(lector.url(sel.RUTA_AJAX, sesskey=clave, info=AJAX_PROGRAMA), "POST", cuerpo)
    try:
        respuesta = json.loads(texto)[0]
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        raise ValueError("respuesta no válida del bloque") from exc
    if not isinstance(respuesta, dict) or respuesta.get("error"):
        detalle = (respuesta.get("exception") or {}).get("message", "") if isinstance(respuesta, dict) else ""
        raise ValueError(f"el bloque respondió con un error{': ' + detalle if detalle else ''}")
    datos_pdf = (respuesta.get("data") or {}).get("pdf") or ""
    if not datos_pdf:
        raise ValueError("el bloque no entregó el programa")
    if len(datos_pdf) > MAX_BYTES * 4 // 3 + 4:
        raise ValueError("el archivo es demasiado grande")
    try:
        contenido = base64.b64decode(datos_pdf, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("el bloque entregó un archivo no válido") from exc
    if not contenido.startswith(b"%PDF"):
        raise ValueError("el bloque no entregó un PDF")
    return contenido


@dataclass
class _PlanElegido:
    candidato: dict[str, Any]
    contenido: bytes
    ext: str
    tiene_ra: bool


def buscar_plan(lector: Lector, aula: Aula, carpeta: Path) -> PlanAnalitico:
    """Find, download and save the syllabus as carpeta/plan_analitico.<ext>.

    Returns the `plan_analitico` entry of aula.json (no personal data: module name,
    cmid, section, file name in the output folder).
    """
    lista = candidatos(aula.get("secciones", []))
    info: PlanAnalitico = {
        "estado": "no_encontrado", "archivo": None, "modulo": None, "contiene_titulo_ra": None,
        "candidatos": [{"cmid": c["cmid"], "tipo": c["tipo"], "nombre": c["nombre"], "seccion": c["seccion"],
                        "puntaje": c["puntaje"]} for c in lista],
        "avisos": [],
    }
    crear_carpeta_privada(carpeta)
    for viejo in carpeta.glob(f"{NOMBRE_ARCHIVO}.*"):
        viejo.unlink()
    elegido = _plan_del_bloque(lector, info["avisos"]) or _elegir_plan(lector, lista, info["avisos"])
    if elegido is None:
        if any(c["tipo"] != "resource" and c["puntaje"] >= _PUNTAJE_SEGURO for c in lista):
            info["estado"] = "no_descargable"
        return info
    return _guardar_plan(carpeta, elegido, info)


def _plan_del_bloque(lector: Lector, avisos: list[str]) -> _PlanElegido | None:
    """The block's syllabus, if it has a «Resultados de aprendizaje» heading."""
    try:
        contenido = descargar_programa_bloque(lector)
    except SesionExpirada:
        raise
    except Exception as exc:  # noqa: BLE001 - reported, never fatal: the modules are tried next
        avisos.append(f"Bloque Documentos Académicos: no se pudo descargar el programa ({resumen_error(exc)})")
        return None
    if contenido is None:
        return None
    if not _tiene_titulo_ra(contenido, ".pdf"):
        avisos.append("Bloque Documentos Académicos: el programa no tiene «Resultados de aprendizaje»")
        return None
    lector.registro("Plan analítico descargado del bloque «Documentos Académicos».")
    candidato = {"cmid": None, "tipo": "bloque", "nombre": NOMBRE_BLOQUE, "seccion": None, "puntaje": 10}
    return _PlanElegido(candidato, contenido, ".pdf", True)


def _elegir_plan(lector: Lector, lista: list[dict[str, Any]], avisos: list[str]) -> _PlanElegido | None:
    """Download up to MAX_DESCARGAS file candidates; prefer the first with a «Resultados de aprendizaje» heading."""
    elegido = None
    intentos = 0
    for c in lista:
        if c["tipo"] != "resource" or c["cmid"] not in lector.guardia.recursos:
            continue
        if intentos >= MAX_DESCARGAS:
            break
        intentos += 1
        lector.registro(f"Descargando el posible plan analítico: «{c['nombre'][:60]}»…")
        try:
            contenido, ext = descargar_recurso(lector, c["cmid"])
        except SesionExpirada:
            raise
        except Exception as exc:  # noqa: BLE001 - reported, never fatal
            avisos.append(f"«{c['nombre']}» (cmid {c['cmid']}): no se pudo descargar ({resumen_error(exc)})")
            continue
        tiene_ra = _tiene_titulo_ra(contenido, ext)
        if c["puntaje"] < _PUNTAJE_SEGURO and not tiene_ra:
            avisos.append(f"«{c['nombre']}» (cmid {c['cmid']}): se revisó, pero no tiene "
                          "«Resultados de aprendizaje»" + ("" if ext in FORMATOS_RA else f" (formato {ext})"))
            continue
        if elegido is None or (tiene_ra and not elegido.tiene_ra):
            elegido = _PlanElegido(c, contenido, ext, tiene_ra)
        if tiene_ra:
            break
    return elegido


def _guardar_plan(carpeta: Path, elegido: _PlanElegido, info: PlanAnalitico) -> PlanAnalitico:
    c, ext, tiene_ra = elegido.candidato, elegido.ext, elegido.tiene_ra
    destino = carpeta / f"{NOMBRE_ARCHIVO}{ext}"
    escribir_privado(destino, elegido.contenido)
    info.update({
        "estado": "descargado" if tiene_ra else "sin_ra",
        "archivo": destino.name,
        "modulo": {"cmid": c["cmid"], "nombre": c["nombre"], "seccion": c["seccion"], "tipo": c["tipo"]},
        "contiene_titulo_ra": tiene_ra if ext in FORMATOS_RA else None,
    })
    if ext not in FORMATOS_RA:
        info["estado"] = "formato_no_admitido"
    return info


def describir_plan(plan: PlanAnalitico | None) -> list[str]:
    """Lines that tell the user what `leer` did with the syllabus."""
    if plan is None:
        return []
    modulo = plan.get("modulo")
    nombre = modulo["nombre"] if modulo else None
    estado = plan.get("estado")
    if estado == "descargado":
        lineas = [f"Plan analítico: «{nombre}» guardado como {plan['archivo']}."]
    elif estado == "sin_ra":
        lineas = [f"Plan analítico: se guardó «{nombre}» como {plan['archivo']}, "
                  "pero no tiene un título «Resultados de aprendizaje»."]
    elif estado == "formato_no_admitido":
        lineas = [f"Plan analítico: «{nombre}» está en un formato que no se puede leer ({plan['archivo']})."]
    elif estado == "no_descargable":
        lineas = ["Plan analítico: hay un enlace, carpeta o página con ese nombre, pero no un archivo descargable."]
    else:
        lineas = ["Plan analítico: no se encontró en el aula."]
    return lineas + [f"  {aviso}" for aviso in plan.get("avisos") or []]


def _tiene_titulo_ra(contenido: bytes, ext: str) -> bool:
    if ext not in FORMATOS_RA:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / f"plan{ext}"
        ruta.write_bytes(contenido)
        try:
            return contiene_titulo_ra(leer_texto(ruta))
        except Exception:  # noqa: BLE001 - unreadable file: treated as «no RA»
            return False

