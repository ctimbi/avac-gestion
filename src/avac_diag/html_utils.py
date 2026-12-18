"""HTML and text helpers. Content is always taken from #region-main only."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup, Tag

from avac_diag import moodle_selectores as sel

_SESSKEY = re.compile(r'"sesskey"\s*:\s*"([^"]+)"')
_CONTEXTID = re.compile(r'"contextid"\s*:\s*(\d+)')
# «Documentos Académicos» block: amd.init("<course shortname>", "<signed-in user e-mail>").
_DOCS_ACADEMICOS = re.compile(
    r"block_academicdocs/academicdocs['\"]\]\s*,\s*function\s*\(amd\)\s*\{\s*amd\.init\(\s*"
    r'"((?:[^"\\]|\\.)*)"\s*,\s*"((?:[^"\\]|\\.)*)"'
)

# Form fields that are never copied (tokens, draft areas, form internals).
_CAMPOS_EXCLUIDOS = re.compile(
    r"(sesskey|^_qf__|^mform_|itemid\]?$|draft|filemanager|\[format\]$|^return$|^sr$|^submitbutton|^cancel$"
    r"|password|^selectquestion)",
    re.IGNORECASE,
)
# Hidden fields that are form plumbing, not settings. Every other hidden field is
# kept: Moodle freezes locked settings (e.g. completion once students completed)
# and sends their real value in a hidden input.
_OCULTOS_UTILES = {"availabilityconditionsjson", "modulename", "completionunlocked", "grade"}
_OCULTOS_INTERNOS = {
    "course", "coursemodule", "section", "module", "instance", "add", "update", "return",
    "sr", "beforemod", "showonly", "reportgeneration", "id", "returnto", "returnurl",
    "boundary_repeats", "categoryid", "tags",
}


def sopa(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def sopa_de(nodo: Tag) -> BeautifulSoup:
    """An independent copy of a node, safe to modify."""
    return sopa(str(nodo))


def region_main(html: str) -> Tag | None:
    """Return #region-main, or None. Side blocks are never read."""
    doc = sopa(html)
    return doc.find(id=sel.ID_REGION_PRINCIPAL)


def region_main_obligatoria(html: str, mensaje: str = "La página no tiene #region-main") -> Tag:
    """#region-main, or ValueError(mensaje) when the markup changed."""
    main = region_main(html)
    if main is None:
        raise ValueError(mensaje)
    return main


def atributo(nodo: Tag | None, nombre: str) -> str:
    """Attribute value as text ("" when absent); multi-valued attributes are joined by spaces."""
    if nodo is None:
        return ""
    valor = nodo.get(nombre)
    if valor is None:
        return ""
    return valor if isinstance(valor, str) else " ".join(valor)


def clases(nodo: Tag) -> list[str]:
    """CSS classes of a node ([] when it has none)."""
    valor = nodo.get("class")
    if valor is None:
        return []
    return [valor] if isinstance(valor, str) else list(valor)


def id_de_enlace(nodo: Tag | None) -> int | None:
    """Numeric ?id= of the link's href, or None."""
    q = parse_qs(urlsplit(atributo(nodo, "href")).query)
    return int(q["id"][0]) if q.get("id") and q["id"][0].isdigit() else None


def sesskey(html: str) -> str | None:
    m = _SESSKEY.search(html)
    return m.group(1) if m else None


def docs_academicos(html: str) -> tuple[str, str] | None:
    """(shortname, e-mail) that the «Documentos Académicos» block of the course page sends, or None."""
    m = _DOCS_ACADEMICOS.search(html)
    if not m:
        return None
    nombre_corto, correo = (g.replace("\\/", "/") for g in m.groups())
    return (nombre_corto, correo) if nombre_corto and correo else None


def contexto_id(html: str) -> int | None:
    """Page context id from M.cfg (the module context on modedit.php)."""
    m = _CONTEXTID.search(html)
    return int(m.group(1)) if m else None


def curso_de_formulario(html: str) -> int | None:
    """Course id from the hidden «course» field of a settings form (modedit.php), or None."""
    main = region_main(html)
    campo = main.select_one(sel.SEL_CAMPO_CURSO_FORMULARIO) if main is not None else None
    valor = atributo(campo, "value").strip()
    return int(valor) if valor.isdigit() else None


def es_pagina_login(html: str) -> bool:
    doc = sopa(html)
    body = doc.find("body")
    if body is not None and atributo(body, "id").startswith(sel.PREFIJO_ID_PAGINA_LOGIN):
        return True
    return doc.find("form", id=sel.ID_FORMULARIO_LOGIN) is not None


def mensaje_error(html: str) -> str | None:
    """Moodle error box text, if the page is an error page."""
    doc = sopa(html)
    box = doc.select_one(sel.SEL_CAJA_ERROR)
    if box is None:
        return None
    return texto(box)[:300] or "Error de Moodle"


_BLOQUES = {
    "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
    "tr", "table", "section", "article", "blockquote", "pre", "hr", "dd", "dt",
}
_CELDAS = {"td", "th"}


def texto(nodo: Tag | str | None) -> str:
    """Readable plain text: one line per block element, collapsed spaces."""
    if nodo is None:
        return ""
    nodo = sopa(nodo) if isinstance(nodo, str) else sopa(str(nodo))
    for el in nodo.find_all(True):
        if el.name in _BLOQUES:
            el.insert_after("\n")
        elif el.name in _CELDAS:
            el.insert_after(" | ")
    for el in nodo.find_all(["script", "style"]):
        el.decompose()
    crudo = nodo.get_text("")
    lineas = [re.sub(r"[ \t\u00a0]+", " ", ln).strip(" |") for ln in crudo.splitlines()]
    return "\n".join(ln.strip() for ln in lineas if ln.strip())


def html_interior(nodo: Tag | None) -> str:
    if nodo is None:
        return ""
    return nodo.decode_contents().strip()


def campos_formulario(form: Tag) -> tuple[dict[str, object], dict[str, str]]:
    """Read a Moodle form as the browser would submit it.

    Returns (values, labels) where labels maps select names to the text of the
    selected option. Checkboxes are "1"/"0". Hidden tokens are excluded.
    """
    valores: dict[str, object] = {}
    etiquetas: dict[str, str] = {}
    controles = form.find_all(["input", "select", "textarea"])
    visibles = {atributo(el, "name") for el in controles if atributo(el, "name") and not _es_oculto(el)}
    for el in controles:
        nombre = atributo(el, "name")
        if not nombre or _CAMPOS_EXCLUIDOS.search(nombre):
            continue
        if el.name == "input":
            _leer_input(el, nombre, valores, visibles)
        elif el.name == "textarea":
            valores[nombre] = el.get_text()
        else:
            _leer_select(el, nombre, valores, etiquetas)
    return compactar_fechas(valores), etiquetas


def _tipo_input(el: Tag) -> str:
    return (atributo(el, "type") or "text").lower()


def _es_oculto(el: Tag) -> bool:
    return el.name == "input" and _tipo_input(el) == "hidden"


def _leer_input(el: Tag, nombre: str, valores: dict[str, object], visibles: set[str]) -> None:
    tipo = _tipo_input(el)
    if tipo in ("submit", "button", "image", "reset", "file", "password"):
        return
    if tipo == "hidden":
        valor = atributo(el, "value")
        # Keep frozen settings (hidden copy of a visible control), completion
        # fields and a few real settings; drop plumbing and draft-area ids.
        util = nombre in _OCULTOS_UTILES or nombre.startswith("completion") or nombre in visibles
        if util and nombre not in _OCULTOS_INTERNOS and not valor.startswith("_qf__"):
            valores[nombre] = valor
    elif tipo == "checkbox":
        marcado = el.has_attr("checked")
        if marcado or nombre not in valores:
            valores[nombre] = (atributo(el, "value") or "1") if marcado else "0"
    elif tipo == "radio":
        if el.has_attr("checked"):
            valores[nombre] = atributo(el, "value")
        else:
            valores.setdefault(nombre, None)
    else:
        valores[nombre] = atributo(el, "value")


def _valor_opcion(opcion: Tag) -> str:
    return atributo(opcion, "value") if opcion.has_attr("value") else texto(opcion)


def _leer_select(el: Tag, nombre: str, valores: dict[str, object], etiquetas: dict[str, str]) -> None:
    opciones = el.find_all("option")
    elegidas = [o for o in opciones if o.has_attr("selected")]
    if el.has_attr("multiple"):
        valores[nombre] = [_valor_opcion(o) for o in elegidas]
        return
    if not elegidas and opciones:
        elegidas = [opciones[0]]
    if elegidas:
        valores[nombre] = _valor_opcion(elegidas[0])
        etiquetas[nombre] = texto(elegidas[0])
    else:
        valores[nombre] = None


_PARTES_FECHA = ("year", "month", "day", "hour", "minute")


def compactar_fechas(valores: dict[str, object]) -> dict[str, object]:
    """Join Moodle date selectors (x[day], x[month], x[year], x[hour], x[minute],
    x[enabled]) into one value: "2026-12-17 10:18", or "desactivada"."""
    grupos: dict[str, dict[str, object]] = {}
    for clave, valor in valores.items():
        m = re.fullmatch(r"(.+)\[(year|month|day|hour|minute|enabled)\]", clave)
        if m:
            grupos.setdefault(m.group(1), {})[m.group(2)] = valor
    salida: dict[str, object] = {}
    hechos: set[str] = set()
    for clave, valor in valores.items():
        m = re.fullmatch(r"(.+)\[(year|month|day|hour|minute|enabled)\]", clave)
        partes = grupos.get(m.group(1)) if m else None
        if m is None or not partes or not {"year", "month", "day"} <= set(partes):
            salida[clave] = valor
            continue
        base = m.group(1)
        if base in hechos:
            continue
        hechos.add(base)
        salida[base] = _fecha(partes)
    return salida


def _fecha(partes: dict[str, object]) -> str | None:
    """"2026-12-17 10:18", "desactivada", or None when a part is not a number."""
    if str(partes.get("enabled", "1")) == "0":
        return "desactivada"
    try:
        fecha = f"{_int(partes['year']):04d}-{_int(partes['month']):02d}-{_int(partes['day']):02d}"
        if "hour" in partes:
            fecha += f" {_int(partes['hour']):02d}:{_int(partes.get('minute') or 0):02d}"
    except (TypeError, ValueError):
        return None
    return fecha


def _int(valor: object) -> int:
    """int() of a form value; TypeError/ValueError when it is not a number."""
    if isinstance(valor, (int, str)):
        return int(valor)
    raise TypeError(f"no es un número: {valor!r}")


def numero(valor: object) -> float | None:
    """Parse '10', '10,00' or '10.5' into a float."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(valor).replace(" ", ""))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", "."))
    except ValueError:
        return None


def entero(valor: object) -> int | None:
    n = numero(valor)
    return int(n) if n is not None else None


# ---------------------------------------------------------------- plain text


def sin_acentos(s: str | None) -> str:
    """Text without diacritics (NFKD, combining marks removed)."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c))


def normalizar(s: str | None) -> str:
    """Lowercase, without diacritics, with collapsed whitespace (for comparisons)."""
    return " ".join(sin_acentos(s).lower().split())
