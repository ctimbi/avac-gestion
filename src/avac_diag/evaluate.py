"""Generic criteria engine: criterios.yaml + aula.json (+ ra.json) -> evaluacion.json."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import yaml

from avac_diag.config import ErrorUsuario
from avac_diag.mis_criterios import MisCriterios
from avac_diag.primitives import PRIMITIVAS, Medicion, es_calificable, todos_los_modulos
from avac_diag.privacy import limpiar
from avac_diag.tipos import (
    Aula,
    BaseCriterio,
    Desactivado,
    Estado,
    Evaluacion,
    PendienteJuicio,
    ResultadoCriterio,
    Resumen,
)

ESTADOS: tuple[Estado, ...] = ("cumple", "parcial", "no_cumple", "no_aplica", "no_verificable")
_IDENT_MODULO = ("cmid", "tipo", "nombre")
_IDENT_SECCION = ("numero", "nombre")

Criterio = dict[str, Any]
"""One entry of `criterios` in criterios.yaml."""
Criterios = dict[str, Any]
"""The whole criterios.yaml document."""


def cargar_criterios(ruta: Path) -> Criterios:
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ErrorUsuario(f"El archivo de criterios no es YAML válido: {exc}") from exc
    if isinstance(datos, list):
        datos = {"criterios": datos}
    if not isinstance(datos, dict) or not isinstance(datos.get("criterios"), list):
        raise ErrorUsuario("El archivo de criterios debe tener una lista «criterios».")
    return datos


def estado_desde_ratio(ratio: float | None, umbral_cumple: float = 1.0, umbral_parcial: float = 0.5) -> Estado:
    if ratio is None:
        return "no_aplica"
    if ratio >= umbral_cumple - 1e-9:
        return "cumple"
    if ratio >= umbral_parcial - 1e-9:
        return "parcial"
    return "no_cumple"


def estado_desde_medicion(med: Medicion, umbral_cumple: float = 1.0, umbral_parcial: float = 0.5) -> Estado:
    """Like estado_desde_ratio, but a measurement without readable data is «no_verificable»."""
    if med.ratio is None and med.sin_datos:
        return "no_verificable"
    return estado_desde_ratio(med.ratio, umbral_cumple, umbral_parcial)


def _nombre_area(areas: dict[Any, Any], numero: Any) -> str | None:
    if not areas or numero is None:
        return None
    return areas.get(numero) or areas.get(str(numero)) or (
        areas.get(int(numero)) if str(numero).isdigit() else None)


def _areas(criterios: Criterios) -> dict[Any, Any]:
    """Thematic area names; «sesiones» is the former name of «areas» and is still accepted."""
    return criterios.get("areas") or criterios.get("sesiones") or {}


def _base(c: Criterio, areas: dict[Any, Any]) -> BaseCriterio:
    area = c.get("area", c.get("sesion"))
    return {
        "id": c.get("id"),
        "nombre": c.get("nombre"),
        "origen": c.get("origen") or "base",
        "area": area,
        "area_nombre": c.get("area_nombre") or _nombre_area(areas, area),
        "nivel": c.get("nivel"),
        "tipo": c.get("tipo"),
        "donde": c.get("donde"),
        "que_comprobar": c.get("que_comprobar"),
    }


def _umbral(c: Criterio, clave: str, defecto: float) -> float:
    """Threshold from `verificacion`, else from the criterion itself, else the default."""
    ver: dict[str, Any] = c.get("verificacion") or {}
    valor: Any = ver[clave] if clave in ver else c.get(clave, defecto)
    return float(valor)


def _evaluar_automatico(c: Criterio, base: BaseCriterio, aula: Aula, avisos: list[str]) -> ResultadoCriterio:
    ver: dict[str, Any] = c.get("verificacion") or {}
    nombre = ver.get("primitiva")
    fn = PRIMITIVAS.get(nombre) if isinstance(nombre, str) else None
    if fn is None:
        avisos.append(f"{c.get('id')}: primitiva desconocida «{nombre}»")
        return {**base, "estado": "no_aplica", "evidencia": [f"Primitiva desconocida: {nombre}"]}
    try:
        med = fn(aula, **dict(ver.get("params") or {}))
    except TypeError as exc:
        avisos.append(f"{c.get('id')}: parámetros no válidos para {nombre}: {exc}")
        return {**base, "estado": "no_aplica", "evidencia": [f"Parámetros no válidos: {exc}"]}
    return {
        **base,
        "estado": estado_desde_medicion(med, _umbral(c, "umbral_cumple", 1.0), _umbral(c, "umbral_parcial", 0.5)),
        "ratio": round(med.ratio, 3) if med.ratio is not None else None,
        "evidencia": ([med.resumen] if med.resumen else []) + med.evidencia,
    }


# ---------------------------------------------------------------- extracts


def _obtener(d: Any, ruta: list[str]) -> Any:
    actual = d
    for parte in ruta:
        if not isinstance(actual, dict):
            return None
        actual = actual.get(parte)
    return actual


def _vacio(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


CampoModulo = tuple[list[str], set[str] | None]
"""(field path inside a module, module types it applies to, or None for every type)."""


def _clasificar_rutas(rutas: list[str], aula: Aula, ra: dict[str, Any] | None,
                      extracto: dict[str, Any]) -> tuple[list[list[str]], list[CampoModulo]]:
    """Fill the root-level paths of the extract; return the section and module field paths."""
    campos_sec: list[list[str]] = []
    campos_mod: list[CampoModulo] = []
    for ruta in rutas:
        partes = str(ruta).split(".")
        raiz, resto = partes[0], partes[1:]
        tipos = None
        m_filtro = re.fullmatch(r"modulos\[([\w,\s]+)\]", raiz)
        if m_filtro:
            raiz = "modulos"
            tipos = {t.strip() for t in m_filtro.group(1).split(",") if t.strip()}
        if raiz == "secciones":
            campos_sec.append(resto or ["*"])
        elif raiz == "modulos":
            campos_mod.append((resto or ["*"], tipos))
        elif raiz == "ra":
            extracto["ra"] = copy.deepcopy((ra or {}).get("ra") if not resto else _obtener(ra or {}, resto))
        else:
            extracto[str(ruta)] = copy.deepcopy(_obtener(aula, partes))
    return campos_sec, campos_mod


def _filas_secciones(aula: Aula, campos: list[list[str]]) -> list[dict[str, Any]]:
    filas = []
    solo_ident = all(c[0] in _IDENT_SECCION for c in campos if c != ["*"]) and ["*"] not in campos
    for s in aula.get("secciones") or []:
        if s.get("delegada"):
            continue
        fila: dict[str, Any] = {k: s.get(k) for k in _IDENT_SECCION}
        for campo in campos:
            if campo == ["*"]:
                fila.update({k: copy.deepcopy(v) for k, v in s.items() if k != "modulos"})
            else:
                fila[".".join(campo)] = copy.deepcopy(_obtener(s, campo))
        pedidos = [k for k in fila if k not in _IDENT_SECCION]
        if solo_ident or any(not _vacio(fila[k]) for k in pedidos):
            filas.append(fila)
    return filas


def _filas_modulos(aula: Aula, campos: list[CampoModulo]) -> list[dict[str, Any]]:
    filas = []
    solo_ident = all(c[0] in _IDENT_MODULO for c, _ in campos)
    for s, m in todos_los_modulos(aula):
        fila: dict[str, Any] = {k: m.get(k) for k in _IDENT_MODULO}
        fila["seccion"] = s.get("numero")
        coincide = False
        for campo, tipos in campos:
            if tipos and m.get("tipo") not in tipos:
                continue
            coincide = True
            if campo == ["*"]:
                fila.update(copy.deepcopy(m))
            elif campo[0] not in _IDENT_MODULO:
                fila[".".join(campo)] = copy.deepcopy(_obtener(m, campo))
        pedidos = [k for k in fila if k not in (*_IDENT_MODULO, "seccion")]
        if (solo_ident and coincide) or any(not _vacio(fila[k]) for k in pedidos):
            filas.append(fila)
    return filas


def construir_extracto(rutas: list[str], aula: Aula, ra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build the extract for a judgment criterion from paths such as
    "curso", "secciones.resumen_texto" or "modulos.descripcion_texto".
    A module path may filter by type: "modulos[forum,workshop].ajustes".

    Section and module entries keep their identifiers. Entries whose requested
    fields are all empty are dropped (unless only identifiers were requested).
    """
    extracto: dict[str, Any] = {}
    campos_sec, campos_mod = _clasificar_rutas(rutas or [], aula, ra, extracto)
    if campos_sec:
        extracto["secciones"] = _filas_secciones(aula, campos_sec)
    if campos_mod:
        extracto["modulos"] = _filas_modulos(aula, campos_mod)
    return recortar(extracto)


# An AI reads every extract in one session: each one must fit, next to the others,
# in its context. Long assignment instructions (5-10 KB each) repeat across many
# extracts, so the longest texts are shortened until the extract fits the budget.
PRESUPUESTO_EXTRACTO = 12_000  # characters of JSON (about 3,000 tokens)
_LIMITES_TEXTO = (4000, 2500, 1500, 800, 400)


def _tamano(datos: Any) -> int:
    return len(json.dumps(datos, ensure_ascii=False, separators=(",", ":")))


def _acortar(datos: Any, limite: int) -> Any:
    if isinstance(datos, str) and len(datos) > limite:
        return (f"{datos[:limite]} … [recortado: {len(datos) - limite} caracteres más; "
                "el texto completo está en aula.json]")
    if isinstance(datos, dict):
        return {k: _acortar(v, limite) for k, v in datos.items()}
    if isinstance(datos, list):
        return [_acortar(v, limite) for v in datos]
    return datos


def recortar(extracto: dict[str, Any], presupuesto: int = PRESUPUESTO_EXTRACTO) -> dict[str, Any]:
    """Shorten the longest texts of an extract until it fits the budget; mark it with `_recortado`."""
    if _tamano(extracto) <= presupuesto:
        return extracto
    for limite in _LIMITES_TEXTO:
        corto = _acortar(extracto, limite)
        if _tamano(corto) <= presupuesto:
            break
    return {"_recortado": f"Textos largos recortados a {limite} caracteres.", **corto}


# ---------------------------------------------------------------- alignment


def actividades_calificables(aula: Aula) -> list[dict[str, Any]]:
    out = []
    for s, m in todos_los_modulos(aula):
        cal = m.get("calificacion")
        if cal is None or not es_calificable(m):
            continue
        out.append({"cmid": m.get("cmid"), "nombre": m.get("nombre"), "tipo": m.get("tipo"),
                    "seccion": s.get("numero"), "maxima": cal.get("maxima"),
                    "metodo": cal.get("metodo"), "categoria": cal.get("categoria"),
                    "visible": m.get("visible", True)})
    return out


def extracto_alineamiento(aula: Aula, ra: dict[str, Any] | None) -> dict[str, Any]:
    """What the AI needs to check each graded activity against the syllabus, in one compact file."""
    nombres = {s.get("numero"): s.get("nombre") for s in aula.get("secciones") or []}
    descripciones = {m.get("cmid"): m.get("descripcion_texto") for _, m in todos_los_modulos(aula)}
    actividades = [{**a, "seccion_nombre": nombres.get(a["seccion"]),
                    "consigna": descripciones.get(a["cmid"]) or ""} for a in actividades_calificables(aula)]
    return recortar({
        "ra": (ra or {}).get("ra") or [],
        "unidades": (ra or {}).get("unidades") or [],
        "actividades": actividades,
    }, presupuesto=PRESUPUESTO_EXTRACTO * 2)


def _lista_ra(ra: dict[str, Any] | None) -> list[str]:
    if not ra:
        return []
    return [f"{x.get('id')} {x.get('texto')}".strip() for x in ra.get("ra") or []]


def _alineamiento(aula: Aula, criterios: Criterios, ra: dict[str, Any] | None) -> dict[str, Any]:
    return {
        **{k: v for k, v in (criterios.get("alineamiento") or {}).items()
           if k not in ("ra", "actividades_calificables")},
        "ra": _lista_ra(ra),
        "ra_fuente": (ra or {}).get("fuente"),
        "ra_texto": ra.get("texto") if ra and not ra.get("ra") else None,
        # Units table of the syllabus: contents, learning outcome and achievement indicator of each unit.
        "unidades": (ra or {}).get("unidades") or [],
        "actividades_calificables": actividades_calificables(aula),
    }


# ---------------------------------------------------------------- engine


def _resumen(resultados: list[ResultadoCriterio], pendientes: list[PendienteJuicio]) -> Resumen:
    cuenta = {e: sum(1 for r in resultados if r["estado"] == e) for e in ESTADOS}
    return {
        "cumple": cuenta["cumple"],
        "parcial": cuenta["parcial"],
        "no_cumple": cuenta["no_cumple"],
        "no_aplica": cuenta["no_aplica"],
        "no_verificable": cuenta["no_verificable"],
        "esenciales_pendientes": [r["id"] for r in resultados
                                  if r.get("nivel") == "esencial" and r["estado"] in ("no_cumple", "parcial")],
        "pendientes_juicio": len(pendientes),
    }


def _desactivar(todos: list[Criterio], mis: MisCriterios | None,
                avisos: list[str]) -> tuple[set[str], list[Desactivado]]:
    """Ids listed under «No usar» that exist; unknown ids become warnings."""
    if mis is None:
        return set(), []
    nombres = {str(c.get("id")): c.get("nombre") for c in todos}
    ids: set[str] = set()
    desactivados: list[Desactivado] = []
    for ident, linea in mis.no_usar:
        if ident in nombres:
            ids.add(ident)
            desactivados.append({"id": ident, "nombre": nombres[ident]})
        else:
            avisos.append(f"{mis.archivo}, línea {linea}: el criterio «{ident}» de «No usar» no existe; se ignoró.")
    return ids, desactivados


def evaluar(aula: Aula, criterios: Criterios, ra: dict[str, Any] | None = None,
            mis: MisCriterios | None = None) -> Evaluacion:
    """Apply the criteria; `mis` adds the teacher's own judgment criteria and switches off «No usar» ones."""
    areas = _areas(criterios)
    resultados: list[ResultadoCriterio] = []
    pendientes: list[PendienteJuicio] = []
    avisos: list[str] = []
    todos: list[Criterio] = list(criterios["criterios"]) + (mis.criterios if mis else [])
    ids_desactivados, desactivados = _desactivar(todos, mis, avisos)
    for c in todos:
        if str(c.get("id")) in ids_desactivados:
            continue
        tipo = c.get("tipo")
        if tipo == "automatico":
            resultados.append(_evaluar_automatico(c, _base(c, areas), aula, avisos))
        elif tipo == "juicio":
            pendientes.append({**_base(c, areas), "pregunta": c.get("pregunta"),
                               "extracto": construir_extracto(c.get("extracto") or [], aula, ra)})
        else:
            avisos.append(f"{c.get('id')}: tipo desconocido «{tipo}»")

    curso = aula.get("curso") or {}
    salida: Evaluacion = {
        "version": 1,
        "curso": {"id": curso.get("id"), "nombre": curso.get("nombre")},
        "instancia": aula.get("instancia"),
        "aula_leida": aula.get("leido"),
        "criterios_version": criterios.get("version"),
        "resumen": _resumen(resultados, pendientes),
        "resultados": resultados,
        "pendientes_juicio": pendientes,
        "alineamiento": _alineamiento(aula, criterios, ra),
        "reglas_redaccion": criterios.get("reglas_redaccion") or [],
        "avisos_lectura": aula.get("avisos") or [],
        "avisos": avisos,
        "criterios_propios": {"archivo": mis.archivo, "cantidad": len(mis.criterios)} if mis else None,
        "desactivados": desactivados,
    }
    return limpiar(salida)
