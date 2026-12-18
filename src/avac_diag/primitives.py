"""Verification primitives for automatic criteria.

Each primitive receives aula.json (dict) plus its YAML params and returns a
`Medicion`: how many elements apply, how many comply, and the evidence.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from avac_diag.html_utils import normalizar
from avac_diag.tipos import Aula, Modulo, Seccion
from avac_diag.vocabulario import lista_o, nombre_metodo, nombre_tipo

# Module types that never carry completion/description requirements by default.
_NO_CONTENIDO = {"label", "subsection", "qbank"}
_POR_DEFECTO = ("por defecto", "default", "superior", "top")


@dataclass
class Medicion:
    aplicables: int
    cumplen: float
    evidencia: list[str] = field(default_factory=list)
    resumen: str | None = None
    # True when the data the primitive needs could not be read (the page failed or
    # its markup changed): the criterion is «no_verificable», not «no_aplica».
    sin_datos: bool = False

    @property
    def ratio(self) -> float | None:
        if self.aplicables <= 0:
            return None
        return self.cumplen / self.aplicables


Primitiva = Callable[..., Medicion]
PRIMITIVAS: dict[str, Primitiva] = {}


def primitiva(fn: Primitiva) -> Primitiva:
    PRIMITIVAS[fn.__name__] = fn
    return fn


# ---------------------------------------------------------------- helpers


def _contiene(texto: str, palabras: Iterable[str], todas: bool) -> bool:
    t = normalizar(texto)
    claves = [normalizar(p) for p in palabras if p]
    if not claves:
        return True
    return all(k in t for k in claves) if todas else any(k in t for k in claves)


def todos_los_modulos(aula: Aula) -> Iterator[tuple[Seccion, Modulo]]:
    """Every (section, module) pair, in course order."""
    for s in aula.get("secciones") or []:
        for m in s.get("modulos") or []:
            yield s, m


def es_calificable(m: Modulo) -> bool:
    """The module has a grade whose maximum is not 0."""
    cal = m.get("calificacion")
    if not cal:
        return False
    return not (cal.get("maxima") is not None and cal.get("maxima") == 0)


def _secciones(aula: Aula, excluir_general: bool, incluir_ocultas: bool = False) -> Iterator[Seccion]:
    for s in aula.get("secciones") or []:
        if s.get("delegada"):
            continue
        if excluir_general and s.get("numero") == 0:
            continue
        if not incluir_ocultas and not s.get("visible", True):
            continue
        yield s


def _modulos(aula: Aula, tipos: list[str] | None, incluir_ocultos: bool = False,
             excluir: Collection[str] = _NO_CONTENIDO) -> Iterator[tuple[Seccion, Modulo]]:
    for s, m in todos_los_modulos(aula):
        if tipos:
            if m.get("tipo") not in tipos:
                continue
        elif m.get("tipo") in excluir:
            continue
        if not incluir_ocultos and (not m.get("visible", True) or not s.get("visible", True)):
            continue
        yield s, m


def _modo_finalizacion(m: Modulo) -> int:
    fin = m.get("finalizacion")
    return fin.get("modo", 0) if fin else 0


def _nombre_seccion(s: Seccion) -> str:
    nombre = s.get("nombre") or ""
    return f"Sección {s.get('numero')}" + (f" «{nombre}»" if nombre else "")


def _nombre_modulo(s: Seccion, m: Modulo) -> str:
    return f"«{m.get('nombre')}» ({nombre_tipo(m.get('tipo'))}, sección {s.get('numero')})"


def _medir_modulos(aula: Aula, tipos: list[str] | None, prueba: Callable[[Modulo], bool], etiqueta_fallo: str,
                   sin_dato: Callable[[Modulo], bool] | None = None, incluir_ocultos: bool = False,
                   que: str = "elementos") -> Medicion:
    aplicables = cumplen = 0
    evidencia: list[str] = []
    sin_leer: list[str] = []
    for s, m in _modulos(aula, tipos, incluir_ocultos):
        if sin_dato is not None and sin_dato(m):
            sin_leer.append(_nombre_modulo(s, m))
            continue
        aplicables += 1
        if prueba(m):
            cumplen += 1
        else:
            evidencia.append(f"{etiqueta_fallo}: {_nombre_modulo(s, m)}")
    if sin_leer:
        evidencia.append(f"No se pudieron leer los ajustes de {len(sin_leer)} {que}: " + "; ".join(sin_leer[:10]))
    return Medicion(aplicables, cumplen, evidencia, f"{cumplen} de {aplicables} {que} cumplen",
                    sin_datos=aplicables == 0 and bool(sin_leer))


def _medir_resumenes(aula: Aula, fallo: Callable[[Seccion], str | None], resumen: str,
                     excluir_general: bool, incluir_ocultas: bool) -> Medicion:
    """Sections whose summary passes the check; `fallo` returns the failure text, or None."""
    aplicables = cumplen = sin_leer = 0
    evidencia: list[str] = []
    for s in _secciones(aula, excluir_general, incluir_ocultas):
        if s.get("resumen_texto") is None:  # the course page could not be read
            sin_leer += 1
            continue
        aplicables += 1
        motivo = fallo(s)
        if motivo is None:
            cumplen += 1
        else:
            evidencia.append(f"{_nombre_seccion(s)}: {motivo}")
    if sin_leer:
        evidencia.append(f"No se pudo leer el resumen de {sin_leer} sección(es) (página del curso)")
    return Medicion(aplicables, cumplen, evidencia, f"{cumplen} de {aplicables} {resumen}",
                    sin_datos=aplicables == 0 and sin_leer > 0)


def _medir_minimo(n: int, minimo: Any, evidencia_fallo: list[str], resumen: str) -> Medicion:
    """One applicable element; ratio = found / minimum (capped at 1)."""
    minimo = max(1, int(minimo))
    return Medicion(1, min(n / minimo, 1.0), [] if n >= minimo else evidencia_fallo, resumen)


def _no_verificable(motivo: str) -> Medicion:
    return Medicion(0, 0, [motivo], None, sin_datos=True)


# ---------------------------------------------------------------- primitives


@primitiva
def secciones_con_resumen(aula: Aula, min_caracteres: int = 1, excluir_general: bool = True,
                          incluir_ocultas: bool = False) -> Medicion:
    def fallo(s: Seccion) -> str | None:
        largo = len((s.get("resumen_texto") or "").strip())
        return None if largo >= max(1, min_caracteres) else f"resumen de {largo} caracteres (mínimo {min_caracteres})"

    return _medir_resumenes(aula, fallo, "secciones con resumen", excluir_general, incluir_ocultas)


@primitiva
def resumen_contiene(aula: Aula, palabras: list[str], excluir_general: bool = True, todas: bool = False,
                     incluir_ocultas: bool = False) -> Medicion:
    lista = " / ".join(palabras)

    def fallo(s: Seccion) -> str | None:
        return None if _contiene(s.get("resumen_texto") or "", palabras, todas) else f"el resumen no menciona {lista}"

    return _medir_resumenes(aula, fallo, f"secciones mencionan {lista}", excluir_general, incluir_ocultas)


@primitiva
def modulos_con_finalizacion(aula: Aula, tipos: list[str] | None = None, incluir_ocultos: bool = False) -> Medicion:
    return _medir_modulos(
        aula, tipos,
        prueba=lambda m: _modo_finalizacion(m) > 0,
        etiqueta_fallo="Sin condición de finalización",
        sin_dato=lambda m: m.get("finalizacion") is None,
        incluir_ocultos=incluir_ocultos,
    )


@primitiva
def modulos_con_descripcion(aula: Aula, tipos: list[str] | None = None, min_caracteres: int = 1,
                            incluir_ocultos: bool = False) -> Medicion:
    return _medir_modulos(
        aula, tipos,
        prueba=lambda m: len((m.get("descripcion_texto") or "").strip()) >= max(1, min_caracteres),
        etiqueta_fallo=f"Descripción ausente o menor de {min_caracteres} caracteres",
        incluir_ocultos=incluir_ocultos,
    )


@primitiva
def descripcion_contiene(aula: Aula, palabras: list[str], tipos: list[str] | None = None, todas: bool = False,
                         incluir_ocultos: bool = False) -> Medicion:
    return _medir_modulos(
        aula, tipos,
        prueba=lambda m: _contiene(m.get("descripcion_texto") or "", palabras, todas),
        etiqueta_fallo=f"La descripción no incluye {' / '.join(palabras)}",
        incluir_ocultos=incluir_ocultos,
    )


@primitiva
def calificables_con_metodo(aula: Aula, metodos: list[str], tipos: list[str] | None = None,
                            incluir_ocultos: bool = False) -> Medicion:
    aplicables = cumplen = 0
    evidencia = []
    esperados = lista_o(nombre_metodo(x) for x in metodos)
    for s, m in _modulos(aula, tipos, incluir_ocultos):
        cal = m.get("calificacion")
        if cal is None or not es_calificable(m):
            continue
        aplicables += 1
        if cal.get("metodo") in metodos:
            cumplen += 1
        else:
            actual = nombre_metodo(cal.get("metodo")) or "otro método"
            evidencia.append(f"Usa {actual} en lugar de {esperados}: {_nombre_modulo(s, m)}")
    if aplicables == 0:
        evidencia.append("No hay actividades calificables"
                         + (f" de tipo {lista_o(nombre_tipo(t) for t in tipos)}" if tipos else ""))
    return Medicion(aplicables, cumplen, evidencia,
                    f"{cumplen} de {aplicables} actividades calificables usan {esperados}")


@primitiva
def existe_modulo(aula: Aula, tipos: list[str], minimo: int = 1, incluir_ocultos: bool = False) -> Medicion:
    n = len(list(_modulos(aula, tipos, incluir_ocultos)))
    lista = lista_o(nombre_tipo(t) for t in tipos)
    return _medir_minimo(n, minimo, [f"Se esperaba al menos {max(1, int(minimo))} ({lista}) y hay {n}"],
                         f"Elementos de tipo {lista} en el aula: {n}")


@primitiva
def modulos_con_restriccion(aula: Aula, tipos: list[str] | None = None, incluir_ocultos: bool = False) -> Medicion:
    def tiene(m: Modulo) -> bool:
        r = m.get("restriccion")
        return bool(r and (r.get("json") or r.get("texto")))

    return _medir_modulos(aula, tipos, prueba=tiene, etiqueta_fallo="Sin restricción de acceso",
                          incluir_ocultos=incluir_ocultos)


@primitiva
def cuestionarios_con_retroalimentacion(aula: Aula, incluir_ocultos: bool = False) -> Medicion:
    def tiene(m: Modulo) -> bool:
        cu = m.get("cuestionario")
        retro = (cu.get("retro_global") if cu else None) or []
        return any((x.get("texto") or "").strip() for x in retro)

    return _medir_modulos(aula, ["quiz"], prueba=tiene, etiqueta_fallo="Sin retroalimentación global",
                          sin_dato=lambda m: m.get("cuestionario") is None,
                          incluir_ocultos=incluir_ocultos, que="cuestionarios")


@primitiva
def banco_con_categorias(aula: Aula, minimo: int = 2, excluir_por_defecto: bool = True) -> Medicion:
    banco = aula.get("banco")
    if not banco or banco.get("categorias") is None:
        return _no_verificable("No se pudo leer el banco de preguntas")
    # Categories shared from the course category or the system do not count.
    del_curso = [c for c in banco["categorias"] if c.get("contexto") in (None, "curso")]
    propias = []
    for c in del_curso:
        if excluir_por_defecto and normalizar(c.get("nombre")).startswith(_POR_DEFECTO):
            continue
        preguntas = c.get("preguntas")
        if preguntas is not None and preguntas <= 0:
            continue
        propias.append(c)
    n = len(propias)
    fallo = [
        f"{n} categoría(s) propia(s) con preguntas; se esperan al menos {max(1, int(minimo))}",
        "Categorías del curso: " + "; ".join(f"{c.get('nombre')} ({c.get('preguntas')})" for c in del_curso),
    ]
    return _medir_minimo(n, minimo, fallo, f"{n} categoría(s) propia(s) con preguntas")


@primitiva
def libro_con_categorias(aula: Aula, minimo: int = 2) -> Medicion:
    libro = aula.get("libro")
    if not libro or libro.get("categorias") is None:
        return _no_verificable("No se pudo leer la configuración del libro de calificaciones")
    cats = [c for c in libro["categorias"] if not c.get("raiz")]
    n = len(cats)
    return _medir_minimo(n, minimo, [f"{n} categoría(s) en el libro; se esperan al menos {max(1, int(minimo))}"],
                         f"{n} categoría(s): " + ", ".join(c.get("nombre") or "?" for c in cats))


@primitiva
def curso_finalizacion_habilitada(aula: Aula) -> Medicion:
    curso = aula.get("curso")
    valor = curso.get("finalizacion_habilitada") if curso else None
    if valor is None:
        return _no_verificable("No se pudieron leer los ajustes del curso")
    return Medicion(1, 1 if valor else 0, [] if valor else ["«Habilitar seguimiento de finalización» = No"],
                    "Seguimiento de finalización " + ("habilitado" if valor else "deshabilitado"))


@primitiva
def secciones_visibles_con_contenido(aula: Aula, excluir_general: bool = True) -> Medicion:
    aplicables = cumplen = 0
    evidencia = []
    for s in _secciones(aula, excluir_general):
        aplicables += 1
        visibles = [m for m in s.get("modulos") or [] if m.get("visible", True)]
        if visibles:
            cumplen += 1
        else:
            evidencia.append(f"{_nombre_seccion(s)}: visible y sin elementos visibles")
    return Medicion(aplicables, cumplen, evidencia, f"{cumplen} de {aplicables} secciones visibles con contenido")
