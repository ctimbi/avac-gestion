"""Read an AVAC course (read-only) and build aula.json.

`Lector.abrir` is the only function that opens URLs. It checks every request,
and every redirect, against the allowlist in privacy.Guardia.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, TypeVar, overload
from urllib.parse import urlencode, urljoin

from avac_diag import moodle_selectores as sel
from avac_diag import parsers
from avac_diag.html_utils import contexto_id, curso_de_formulario, es_pagina_login, mensaje_error, sesskey
from avac_diag.privacy import AJAX_METODO, NOTA_DATOS, Guardia, RutaNoPermitida, limpiar, resumen_error
from avac_diag.tipos import (
    ActividadCurso,
    Aula,
    CategoriaBanco,
    Cuestionario,
    Curso,
    EstadoCurso,
    FormularioModulo,
    Libro,
    Modulo,
    ModuloEstado,
    ModuloVista,
    Rubrica,
    Seccion,
    SeccionEstado,
    VistaCurso,
)

if TYPE_CHECKING:
    from playwright.sync_api import APIResponse

T = TypeVar("T")

MAX_REDIRECCIONES = 3
MAX_BYTES_RESPUESTA = 50 * 1024 * 1024
SIN_DETALLE = {"subsection", "qbank"}


class SesionExpirada(Exception):
    """The saved session no longer works; the user must sign in again."""


class PaginaNoDisponible(Exception):
    """A page could not be read (HTTP error or Moodle error page)."""


@dataclass
class Respuesta:
    estado: int
    texto: str
    ubicacion: str | None = None
    contenido: bytes | None = None  # raw body (file downloads)
    tipo: str = ""  # content-type
    url: str = ""  # final URL, after redirects (set by Lector.abrir)


class Transporte(Protocol):
    def get(self, url: str) -> Respuesta: ...
    def post(self, url: str, cuerpo: str) -> Respuesta: ...


def _es_texto(tipo: str) -> bool:
    tipo = tipo.lower()
    return not tipo or tipo.startswith("text/") or "json" in tipo or "xml" in tipo or "javascript" in tipo


class TransportePlaywright:
    """Headless HTTP client with the saved storageState (no redirects followed)."""

    def __init__(self, ruta_sesion: Path, tiempo_espera_ms: int = 60000):
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._rq = self._pw.request.new_context(
            storage_state=str(ruta_sesion), max_redirects=0, timeout=tiempo_espera_ms,
        )

    def _resp(self, r: APIResponse) -> Respuesta:
        # Playwright has already received the body; the declared size still avoids
        # copying and decoding it when it is too large.
        largo = r.headers.get("content-length", "")
        if largo.isdigit() and int(largo) > MAX_BYTES_RESPUESTA:
            raise PaginaNoDisponible("La respuesta es demasiado grande")
        cuerpo = r.body()
        if len(cuerpo) > MAX_BYTES_RESPUESTA:
            raise PaginaNoDisponible("La respuesta es demasiado grande")
        tipo = r.headers.get("content-type", "")
        texto = cuerpo.decode("utf-8", errors="replace") if _es_texto(tipo) else ""
        return Respuesta(r.status, texto, r.headers.get("location"), cuerpo, tipo)

    def get(self, url: str) -> Respuesta:
        return self._resp(self._rq.get(url, max_redirects=0))

    def post(self, url: str, cuerpo: str) -> Respuesta:
        return self._resp(self._rq.post(
            url, data=cuerpo, max_redirects=0,
            headers={"content-type": "application/json", "accept": "application/json"},
        ))

    def cerrar(self) -> None:
        try:
            self._rq.dispose()
        finally:
            self._pw.stop()


class Lector:
    def __init__(self, guardia: Guardia, transporte: Transporte, pausa: float = 0.6,
                 registro: Callable[[str], None] | None = None):
        self.guardia = guardia
        self.transporte = transporte
        self.pausa = pausa
        self.registro = registro or (lambda m: print(m, file=sys.stderr))
        self._primera = True

    def url(self, ruta: str, **params: object) -> str:
        consulta = f"?{urlencode(params)}" if params else ""
        return f"{self.guardia.instancia}/{ruta}{consulta}"

    @overload
    def abrir(self, url: str, metodo: str = "GET", cuerpo: str | None = None,
              binario: Literal[False] = False) -> str: ...

    @overload
    def abrir(self, url: str, metodo: str = "GET", cuerpo: str | None = None, *,
              binario: Literal[True]) -> Respuesta: ...

    def abrir(self, url: str, metodo: str = "GET", cuerpo: str | None = None,
              binario: bool = False) -> str | Respuesta:
        """Open one allowed URL and return its body. Raises RutaNoPermitida otherwise.

        With binario=True (file downloads) it returns the Respuesta, with the raw
        bytes in `contenido` and the final URL in `url`.
        """
        self.guardia.verificar(url, metodo, cuerpo)
        if not self._primera and self.pausa > 0:
            time.sleep(self.pausa)
        self._primera = False

        resp = self.transporte.post(url, cuerpo or "") if metodo == "POST" else self.transporte.get(url)
        saltos = 0
        while 300 <= resp.estado < 400:
            destino = urljoin(url, resp.ubicacion or "")
            if sel.FRAGMENTO_LOGIN in destino:
                raise SesionExpirada("La sesión expiró")
            saltos += 1
            if saltos > MAX_REDIRECCIONES:
                raise PaginaNoDisponible("Demasiadas redirecciones")
            self.guardia.verificar(destino, "GET")
            url = destino
            resp = self.transporte.get(url)
        if resp.estado >= 400:
            raise PaginaNoDisponible(f"HTTP {resp.estado}")
        if binario:
            if _es_texto(resp.tipo) and resp.texto and es_pagina_login(resp.texto):
                raise SesionExpirada("La sesión expiró")
            resp.url = url
            if resp.contenido is None:
                resp.contenido = resp.texto.encode("utf-8")
            return resp
        if metodo == "GET":
            if es_pagina_login(resp.texto):
                raise SesionExpirada("La sesión expiró")
            error = mensaje_error(resp.texto)
            if error:
                raise PaginaNoDisponible(error)
        return resp.texto

    def estado_curso(self, clave: str) -> EstadoCurso:
        cuerpo = json.dumps([{"index": 0, "methodname": AJAX_METODO,
                              "args": {"courseid": self.guardia.curso_id}}])
        url = self.url(sel.RUTA_AJAX, sesskey=clave, info=AJAX_METODO)
        return parsers.parsear_estado(self.abrir(url, "POST", cuerpo))




class Intentar(Protocol):
    """Runs one page read; a failure becomes a warning and the result is None."""

    def __call__(self, descripcion: str, fn: Callable[[], T], /) -> T | None: ...


class _Intentos:
    """Intentar that collects every page failure in `avisos` (an expired session still stops)."""

    def __init__(self, avisos: list[str]) -> None:
        self.avisos = avisos

    def __call__(self, descripcion: str, fn: Callable[[], T], /) -> T | None:
        try:
            return fn()
        except SesionExpirada:
            raise
        except RutaNoPermitida as exc:
            self.avisos.append(f"{descripcion}: bloqueada por la lista de páginas permitidas ({resumen_error(exc)})")
        except Exception as exc:  # noqa: BLE001 - every page failure is reported, never fatal
            self.avisos.append(f"{descripcion}: {type(exc).__name__}: {resumen_error(exc)}")
        return None


def _ahora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def leer_aula(lector: Lector, limite: int | None = None) -> Aula:
    """Read the whole course. Each failing page becomes an entry in `avisos`."""
    g = lector.guardia
    avisos: list[str] = []
    intentar = _Intentos(avisos)

    lector.registro("Leyendo la página del curso…")
    html_vista = lector.abrir(lector.url(sel.RUTA_CURSO, id=g.curso_id))
    vista = intentar("Página del curso (course/view.php)", lambda: parsers.parsear_vista_curso(html_vista))
    estado = _leer_estructura(lector, html_vista, vista, intentar, avisos)
    g.cmids = set(estado["modulos"])
    g.recursos = {c for c, m in estado["modulos"].items() if m.get("tipo") == "resource"}

    curso = _leer_curso(lector, estado, intentar)
    secciones = _construir_secciones(estado, vista, avisos)
    _leer_modulos(lector, estado, vista, secciones, limite, intentar, avisos)
    libro, banco, actividad = _leer_paginas_del_curso(lector, intentar)
    aula: Aula = {
        "_nota": NOTA_DATOS,
        "version": 1,
        "leido": _ahora(),
        "instancia": g.instancia,
        "curso": curso,
        "secciones": secciones,
        "libro": libro,
        "banco": {"categorias": banco} if banco is not None else None,
        "actividad_curso": actividad,
        "avisos": avisos,
    }
    return limpiar(aula)


def _leer_estructura(lector: Lector, html_vista: str, vista: VistaCurso | None, intentar: Intentar,
                     avisos: list[str]) -> EstadoCurso:
    """Sections and modules from the AJAX service; the course page is the fallback."""
    clave = sesskey(html_vista)
    estado = None
    if clave:
        lector.registro("Leyendo la estructura del curso (servicio AJAX)…")
        estado = intentar("Estructura del curso (core_courseformat_get_state)", lambda: lector.estado_curso(clave))
    else:
        avisos.append("No se encontró la clave de sesión en la página del curso; se usa solo la página del curso.")
    if estado is None:
        if vista is None:
            raise PaginaNoDisponible("No se pudo leer la estructura del curso (página ni servicio AJAX)")
        estado = _estado_desde_vista(vista)
    return estado


def _leer_curso(lector: Lector, estado: EstadoCurso, intentar: Intentar) -> Curso:
    g = lector.guardia
    lector.registro("Leyendo los ajustes del curso…")
    curso: Curso = {"id": g.curso_id, "nombre": None, "formato": estado["curso"].get("formato"),
                    "finalizacion_habilitada": None, "ajustes": None}
    url_ajustes = lector.url(sel.RUTA_AJUSTES_CURSO, id=g.curso_id)
    ajustes = intentar("Ajustes del curso (course/edit.php)",
                       lambda: parsers.parsear_formulario(lector.abrir(url_ajustes))[0])
    if ajustes is not None:
        curso["ajustes"] = ajustes
        curso["nombre"] = ajustes.get("fullname")
        curso["nombre_corto"] = ajustes.get("shortname")
        curso["formato"] = ajustes.get("format") or curso["formato"]
        curso["finalizacion_habilitada"] = str(ajustes.get("enablecompletion")) == "1"
    if curso["finalizacion_habilitada"]:
        curso["finalizacion_curso"] = intentar(
            "Finalización del curso (course/completion.php)",
            lambda: parsers.parsear_finalizacion_curso(
                lector.abrir(lector.url(sel.RUTA_FINALIZACION_CURSO, id=g.curso_id))),
        )
    return curso


def _seccion(s: SeccionEstado, vista: VistaCurso | None, avisos: list[str]) -> Seccion:
    secciones_vista = vista["secciones"] if vista is not None else {}
    datos = secciones_vista.get(f"id:{s['id']}") or secciones_vista.get(f"num:{s['numero']}")
    texto_restr = datos["restriccion_texto"] if datos else ""
    if vista is not None and s.get("tiene_resumen") and not (datos and datos["resumen_texto"]):
        avisos.append(f"Sección {s['numero']}: tiene resumen, pero no se pudo leer en la página del curso.")
    return {
        "id": s["id"],
        "numero": s["numero"],
        "nombre": s["nombre"] or (datos["nombre"] if datos else "") or "",
        "visible": s["visible"],
        "delegada": bool(s.get("componente")),
        # None: unknown (the course page could not be read), not «empty».
        "resumen_html": (datos["resumen_html"] if datos else "") if vista is not None else None,
        "resumen_texto": (datos["resumen_texto"] if datos else "") if vista is not None else None,
        "restriccion": ({"json": None, "texto": texto_restr} if (texto_restr or s.get("tiene_restriccion")) else None),
        "modulos": [],
    }


def _construir_secciones(estado: EstadoCurso, vista: VistaCurso | None, avisos: list[str]) -> list[Seccion]:
    return [_seccion(s, vista, avisos) for s in estado["secciones"]]


def _modulo_inicial(cmid: int, base: ModuloEstado, mv: ModuloVista | None) -> Modulo:
    """A module as the course structure and the course page show it (before its settings)."""
    texto_restr = mv["restriccion_texto"] if mv else ""
    modulo: Modulo = {
        "cmid": cmid, "tipo": base["tipo"], "tipo_nombre": base.get("tipo_nombre") or None,
        "nombre": base["nombre"], "visible": base["visible"],
        "descripcion_html": mv["descripcion_html"] if mv else "",
        "descripcion_texto": mv["descripcion_texto"] if mv else "",
        "finalizacion": None,
        "restriccion": ({"json": None, "texto": texto_restr}
                        if (texto_restr or base.get("tiene_restriccion")) else None),
        "calificacion": None, "ajustes": None, "rubrica": None, "cuestionario": None,
        "detalle_leido": False,
    }
    if base.get("modo_grupo") is not None:
        modulo["modo_grupo"] = base["modo_grupo"]
    return modulo


def _leer_modulos(lector: Lector, estado: EstadoCurso, vista: VistaCurso | None, secciones: list[Seccion],
                  limite: int | None, intentar: Intentar, avisos: list[str]) -> None:
    """Place every module in its section and read its settings (up to `limite` modules)."""
    orden_cmids = [cmid for s in estado["secciones"] for cmid in s["cmlist"]]
    modulos_vista = vista["modulos"] if vista is not None else {}
    por_seccion_id = {s["id"]: s for s in secciones}
    total = len(orden_cmids)
    detallados = 0
    for i, cmid in enumerate(orden_cmids, 1):
        base = estado["modulos"].get(cmid)
        if base is None:
            continue
        modulo = _modulo_inicial(cmid, base, modulos_vista.get(cmid))
        seccion = por_seccion_id.get(base["seccion_id"]) if base["seccion_id"] is not None else None
        if seccion is None:
            seccion = secciones[0] if secciones else None
        if seccion is not None:
            seccion["modulos"].append(modulo)
        if base["tipo"] in SIN_DETALLE or (limite is not None and detallados >= limite):
            continue
        detallados += 1
        lector.registro(f"  [{i}/{total}] {base['tipo']}: {base['nombre'][:60]}")
        _detallar_modulo(lector, modulo, intentar)
    if limite is not None and detallados < total:
        avisos.append(f"Se detallaron {detallados} de {total} módulos (--limite {limite}).")


def _leer_paginas_del_curso(lector: Lector, intentar: Intentar
                            ) -> tuple[Libro | None, list[CategoriaBanco] | None, list[ActividadCurso] | None]:
    """Gradebook setup, question bank and aggregated course activity."""
    g = lector.guardia
    lector.registro("Leyendo el libro de calificaciones (configuración)…")
    libro = intentar("Configuración del libro (grade/edit/tree/index.php)",
                     lambda: parsers.parsear_libro(lector.abrir(lector.url(sel.RUTA_LIBRO, id=g.curso_id))))
    lector.registro("Leyendo el banco de preguntas…")
    banco = intentar("Banco de preguntas (question/edit.php)", lambda: _leer_banco(lector))
    lector.registro("Leyendo Actividad del curso (cifras agregadas)…")
    actividad = intentar(
        "Actividad del curso (report/outline/index.php)",
        lambda: parsers.parsear_actividad_curso(lector.abrir(lector.url(sel.RUTA_ACTIVIDAD_CURSO, id=g.curso_id))))
    return libro, banco, actividad


# ---------------------------------------------------------------- one module


def _detallar_modulo(lector: Lector, modulo: Modulo, intentar: Intentar) -> None:
    nombre = f"«{modulo['nombre']}» (cmid {modulo['cmid']})"
    leido = _leer_ajustes_modulo(lector, modulo, intentar, nombre)
    if leido is None:
        return
    datos, ctx = leido
    tipo = _aplicar_ajustes(modulo, datos)
    _leer_calificacion_avanzada(lector, modulo, tipo, ctx, nombre, intentar)
    if tipo == "quiz":
        modulo["cuestionario"] = _leer_cuestionario(lector, modulo, datos, nombre, intentar)
    elif tipo == "lesson":
        modulo["leccion"] = intentar(
            f"Páginas de {nombre}",
            lambda: parsers.parsear_edicion_leccion(
                lector.abrir(lector.url(sel.RUTA_EDICION_LECCION, id=modulo["cmid"]))))


def _leer_ajustes_modulo(lector: Lector, modulo: Modulo, intentar: Intentar,
                         nombre: str) -> tuple[FormularioModulo, int | None] | None:
    """Parsed modedit.php and the module context id; registers the context in the guard."""
    cmid, tipo = modulo["cmid"], modulo["tipo"]
    g = lector.guardia
    html = intentar(f"Ajustes de {nombre}", lambda: lector.abrir(lector.url(sel.RUTA_AJUSTES_MODULO, update=cmid)))
    if html is None:
        return None
    datos = intentar(f"Ajustes de {nombre} (lectura del formulario)", lambda: parsers.parsear_modedit(html))
    if datos is None:
        return None
    ctx = contexto_id(html)
    if ctx:
        g.contextos.add(ctx)
        # Files are downloaded only from resources whose form says they belong to this course.
        if tipo == "resource" and cmid in g.recursos and curso_de_formulario(html) == g.curso_id:
            g.contextos_recurso[cmid] = ctx
    return datos, ctx


def _aplicar_ajustes(modulo: Modulo, datos: FormularioModulo) -> str:
    """Copy the parsed settings into the module; return its (possibly corrected) type."""
    a, etiquetas = datos["ajustes"], datos["etiquetas"]
    if a.get("modulename"):
        modulo["tipo"] = str(a["modulename"])
    tipo = modulo["tipo"]
    modulo["ajustes"] = a
    modulo["detalle_leido"] = True
    if datos["descripcion_html"]:
        modulo["descripcion_html"] = datos["descripcion_html"]
        modulo["descripcion_texto"] = datos["descripcion_texto"]
    modulo["finalizacion"] = datos["finalizacion"]
    if datos["restriccion_json"]:
        texto_restr = modulo["restriccion"]["texto"] if modulo["restriccion"] else ""
        modulo["restriccion"] = {"json": datos["restriccion_json"], "texto": texto_restr}
    elif modulo["restriccion"] and not modulo["restriccion"].get("texto"):
        modulo["restriccion"] = None
    modulo["calificacion"] = parsers.calificacion_desde_ajustes(tipo, a, etiquetas)
    if tipo == "forum":
        modulo["valoraciones"] = parsers.valoraciones_foro(a, etiquetas)
    return tipo


def _leer_calificacion_avanzada(lector: Lector, modulo: Modulo, tipo: str, ctx: int | None, nombre: str,
                                intentar: Intentar) -> None:
    """Rubric or marking guide of each advanced grading area (needs the module context)."""
    areas = parsers.areas_calificacion_avanzada(tipo, modulo["ajustes"] or {})
    if areas and not ctx:
        lector.registro(f"    sin contexto para la calificación avanzada de {nombre}")
        return
    for componente, area in areas:
        url = lector.url(sel.RUTA_CALIFICACION_AVANZADA, contextid=ctx, component=componente, area=area)
        definicion = intentar(f"Calificación avanzada de {nombre} ({area})", partial(_leer_definicion, lector, url))
        if definicion is not None and modulo["rubrica"] is None:
            modulo["rubrica"] = {**definicion, "area": area}


def _leer_definicion(lector: Lector, url: str) -> Rubrica | None:
    return parsers.parsear_definicion_calificacion(lector.abrir(url))


def _leer_cuestionario(lector: Lector, modulo: Modulo, datos: FormularioModulo, nombre: str,
                       intentar: Intentar) -> Cuestionario:
    """Questions of a quiz; its maximum grade replaces the one of the settings form."""
    edicion = intentar(
        f"Preguntas de {nombre}",
        lambda: parsers.parsear_edicion_cuestionario(
            lector.abrir(lector.url(sel.RUTA_EDICION_CUESTIONARIO, cmid=modulo["cmid"]))))
    maxima = edicion["calificacion_maxima"] if edicion else None
    if maxima is not None and modulo["calificacion"] is not None:
        modulo["calificacion"]["maxima"] = maxima
    return {
        "preguntas": edicion["preguntas"] if edicion else [],
        "revision": datos["revision"],
        "retro_global": datos["retro_global"],
    }


# ---------------------------------------------------------------- course-level helpers


def _leer_banco(lector: Lector) -> list[CategoriaBanco]:
    """Categories from question/edit.php, or from the category page when it shows none."""
    g = lector.guardia
    try:
        categorias = parsers.parsear_banco(lector.abrir(lector.url(sel.RUTA_BANCO, courseid=g.curso_id)))
    except (ValueError, PaginaNoDisponible):
        categorias = None
    if categorias:
        return categorias
    try:
        return parsers.parsear_banco(lector.abrir(lector.url(sel.RUTA_CATEGORIAS_BANCO, courseid=g.curso_id)))
    except (ValueError, PaginaNoDisponible):
        if categorias is not None:
            return categorias  # the first page was read and the bank is empty
        raise


def _estado_desde_vista(vista: VistaCurso) -> EstadoCurso:
    """Fallback structure when the AJAX service fails: use course/view.php only."""
    secciones: list[SeccionEstado] = []
    modulos: dict[int, ModuloEstado] = {}
    for clave, s in vista["secciones"].items():
        if not clave.startswith("num:"):
            continue
        numero = int(clave[4:])
        sid = -1 - numero
        secciones.append({"id": sid, "numero": numero, "nombre": s.get("nombre", ""), "visible": True,
                          "tiene_resumen": bool(s.get("resumen_texto")), "tiene_restriccion": False,
                          "componente": None, "cmlist": s.get("cmlist", [])})
        for cmid in s.get("cmlist", []):
            mv = vista["modulos"].get(cmid)
            modulos[cmid] = {"cmid": cmid, "tipo": (mv["tipo"] if mv else None) or "",
                             "nombre": (mv["nombre"] if mv else None) or "",
                             "visible": True, "seccion_id": sid, "tiene_restriccion": False,
                             "sangria": 0, "modo_grupo": None}
    secciones.sort(key=lambda s: s["numero"])
    return {"curso": {"id": None, "formato": None}, "secciones": secciones, "modulos": modulos}


def marcar_fecha_inicio_sin_definir(aula: Aula, ahora: datetime | None = None) -> None:
    """When a course has no start date, Moodle's settings form shows the current time.
    A start date within 10 minutes of the reading is therefore reported as undefined."""
    ajustes = (aula.get("curso") or {}).get("ajustes") or {}
    valor = ajustes.get("startdate")
    if not isinstance(valor, str):
        return
    try:
        fecha = datetime.strptime(valor, "%Y-%m-%d %H:%M")
    except ValueError:
        return
    ahora = ahora or datetime.now()
    if abs(ahora - fecha) <= timedelta(minutes=10):
        ajustes["startdate"] = "sin definir (el formulario muestra la fecha y hora actuales)"
