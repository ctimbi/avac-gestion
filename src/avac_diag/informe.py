"""`avac-diag informe`: the teacher's report (Markdown and HTML) from diagnostico.json.

The AI assistant resolves the criteria and writes diagnostico.json; this module turns it
into the same report whatever assistant ran the diagnosis. Both renderers share one
small document model (headings, paragraphs, lists and tables), so the Markdown and the
HTML always say the same thing in the same order.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import urlsplit

from avac_diag.config import ErrorUsuario
from avac_diag.privacy import limpiar
from avac_diag.vocabulario import traducir_evidencia

TITULO = "Diagnóstico del diseño del aula"
ESTADOS = ("no_cumple", "parcial", "no_verificable", "cumple", "no_aplica")  # most severe first
COLUMNAS_RESUMEN = ("cumple", "parcial", "no_cumple", "no_verificable", "no_aplica")
ETIQUETAS = {
    "cumple": ("✅", "Cumple"),
    "parcial": ("🟡", "Parcial"),
    "no_cumple": ("❌", "No cumple"),
    "no_verificable": ("❔", "Por revisar a mano"),
    "no_aplica": ("➖", "No aplica"),
}
ALINEADA = {
    "si": ("cumple", "✅", "Sí"),
    "parcial": ("parcial", "🟡", "Parcial"),
    "no": ("no_cumple", "❌", "No"),
    "no_verificable": ("no_verificable", "❔", "No verificable"),
}
NIVELES = {"esencial": "Esencial", "recomendado": "Recomendado"}
AREA_PROPIOS = "Criterios propios del docente"
PRIVACIDAD = "Este diagnóstico se hizo con la configuración del aula; no se leyeron datos de estudiantes."
MAX_EJEMPLOS = 3
MAX_JUICIO = 300
MAX_CELDA = 420
MAX_HALLAZGOS = 5

Diagnostico = dict[str, Any]
Resultado = dict[str, Any]

# ---------------------------------------------------------------- document model


class Negrita(str):
    """Inline text shown in bold."""


class Salto(str):
    """Line break inside a paragraph or a list item."""


SALTO = Salto("")
Linea = list[str]
"""Inline segments: plain strings, Negrita and Salto."""


@dataclass(frozen=True)
class Insignia:
    """Status badge: emoji + text in Markdown, colored label in HTML."""

    clase: str
    texto: str
    emoji: str = ""


Celda = str | Insignia | Linea


@dataclass
class Encabezado:
    nivel: int
    texto: str


@dataclass
class Parrafo:
    partes: Linea
    clase: str = ""


@dataclass
class Lista:
    items: list[Linea]
    ordenada: bool = False
    casillas: bool = False


@dataclass
class Tabla:
    cabeceras: list[Celda]
    filas: list[list[Celda]]
    clase: str = ""
    con_total: bool = False  # the last row is a total


Bloque = Encabezado | Parrafo | Lista | Tabla


@dataclass
class Documento:
    titulo: str
    bloques: list[Bloque] = field(default_factory=list)


# ---------------------------------------------------------------- input


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _clave(valor: Any) -> str:
    """«No cumple», «no-cumple», «NO_CUMPLE» → «no_cumple»; «Sí» → «si»."""
    return re.sub(r"[\s\-]+", "_", _sin_tildes(str(valor or "")).strip().lower())


def _texto(valor: Any) -> str:
    """Any JSON value as one line of text."""
    if valor is None:
        return ""
    if isinstance(valor, list):
        return "; ".join(t for t in (_texto(v) for v in valor) if t)
    if isinstance(valor, dict):
        return "; ".join(f"{k}: {_texto(v)}" for k, v in valor.items())
    return " ".join(str(valor).split())


def _lineas(valor: Any) -> list[str]:
    """Evidence as a list of non-empty lines."""
    if valor is None:
        return []
    lista = valor if isinstance(valor, list) else [valor]
    return [t for t in (_texto(v) for v in lista) if t]


def cargar(datos: Any) -> Diagnostico:
    """Validate diagnostico.json and normalize it; every text goes through the privacy filter."""
    if not isinstance(datos, dict):
        raise ErrorUsuario("diagnostico.json debe ser un objeto JSON con «curso» y «resultados».")
    problemas = [f"falta «{k}»" for k in ("curso", "resultados") if k not in datos]
    if "curso" in datos and not isinstance(datos["curso"], dict):
        problemas.append("«curso» debe ser un objeto con «nombre»")
    if "resultados" in datos and not isinstance(datos["resultados"], list):
        problemas.append("«resultados» debe ser una lista")
    if not problemas:
        for i, r in enumerate(datos["resultados"], start=1):
            if not isinstance(r, dict):
                problemas.append(f"el resultado {i} no es un objeto")
                continue
            ident = r.get("id") or f"número {i}"
            if not r.get("id"):
                problemas.append(f"al resultado {ident} le falta «id»")
            if _clave(r.get("estado")) not in ETIQUETAS:
                problemas.append(f"el resultado {ident} tiene un estado no válido: «{r.get('estado')}» "
                                 "(use cumple, parcial, no_cumple, no_aplica o no_verificable)")
    if problemas:
        detalle = "\n".join(f"- {p}" for p in problemas[:10])
        raise ErrorUsuario(f"diagnostico.json no tiene el formato esperado:\n{detalle}")
    diag: Diagnostico = limpiar(datos)
    for r in diag["resultados"]:
        r["estado"] = _clave(r.get("estado"))
        r["id"] = _texto(r.get("id"))
        r["evidencia"] = [traducir_evidencia(t) for t in _lineas(r.get("evidencia"))]
    return diag


# ---------------------------------------------------------------- helpers


def _clave_id(ident: str) -> list[tuple[int, int | str]]:
    """Natural order: S1-2 before S1-10."""
    return [(0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", ident) if p]


def _orden(r: Resultado) -> tuple[Any, ...]:
    nivel = {"esencial": 0, "recomendado": 1}.get(_clave(r.get("nivel")), 2)
    return ESTADOS.index(r["estado"]), nivel, _clave_id(r["id"])


def _es_propio(r: Resultado) -> bool:
    return _clave(r.get("origen")) == "propio"


def recortar(texto: str, maximo: int) -> str:
    """Shorten on a word boundary and end with «…»."""
    texto = " ".join(texto.split())
    if len(texto) <= maximo:
        return texto
    corte = texto[:maximo].rsplit(" ", 1)[0].rstrip(",;:.") or texto[:maximo]
    return corte + "…"


def _mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _punto(texto: str) -> str:
    texto = texto.strip()
    return texto if not texto or texto[-1] in ".!?…" else texto + "."


def _lista_y(partes: list[str]) -> str:
    if len(partes) <= 1:
        return "".join(partes)
    return f"{', '.join(partes[:-1])} y {partes[-1]}"


_LUGAR_MODULO = re.compile(r"^«(?P<nombre>.+)» \([^()]*sección [^()]*\)$")
_LUGAR_SECCION = re.compile(r"^Sección \d+(?: «(?P<nombre>.+)»)?$")


def _separadores(texto: str) -> list[int]:
    """Positions of «: » outside «…» quotes."""
    posiciones, dentro = [], 0
    for i, c in enumerate(texto):
        if c == "«":
            dentro += 1
        elif c == "»":
            dentro = max(0, dentro - 1)
        elif c == ":" and not dentro and texto[i + 1:i + 2] == " ":
            posiciones.append(i)
    return posiciones


def _motivo_y_lugar(item: str) -> tuple[str, str] | None:
    """«Sin condición de finalización: «Avisos» (Foro, sección 0)» → («Sin condición…», «Avisos»)."""
    for i in _separadores(item):
        izquierda, derecha = item[:i].strip(), item[i + 2:].strip()
        for lugar, motivo in ((derecha, izquierda), (izquierda, derecha)):
            m = _LUGAR_MODULO.match(lugar) or _LUGAR_SECCION.match(lugar)
            if m and motivo:
                return motivo, f"«{m.group('nombre')}»" if m.group("nombre") else lugar
    return None


def _ejemplos(nombres: list[str]) -> str:
    if len(nombres) <= MAX_EJEMPLOS:
        return _lista_y(nombres)
    return f"{', '.join(nombres[:MAX_EJEMPLOS])} y {len(nombres) - MAX_EJEMPLOS} más"


def evidencia_automatica(lineas: list[str]) -> str:
    """Summary line + the failing elements grouped by reason, with at most three names each."""
    if not lineas:
        return ""
    resumen, items = lineas[0], lineas[1:]
    if items and items[0].startswith(resumen):
        resumen, items = items[0], items[1:]
    grupos: dict[str, list[str]] = {}
    otros: list[str] = []
    for item in items:
        partes = _motivo_y_lugar(item)
        if partes:
            grupos.setdefault(partes[0], []).append(partes[1])
        else:
            otros.append(recortar(item.split(": «")[0] if len(item) > 160 else item, 160))
    frases = [_punto(_mayuscula(resumen))]
    motivos = list(grupos.items())
    for motivo, nombres in motivos[:2]:
        frases.append(_punto(f"{_mayuscula(motivo)}: {_ejemplos(nombres)}"))
    resto = sum(len(n) for _, n in motivos[2:])
    if resto:
        frases.append(f"Otros {resto} elementos por otros motivos.")
    frases += [_punto(_mayuscula(o)) for o in otros]
    return recortar(" ".join(frases), MAX_CELDA)


def evidencia_corta(r: Resultado) -> str:
    """The evidence cell: compact for automatic criteria, capped for judgment ones."""
    lineas: list[str] = r.get("evidencia") or []
    if _clave(r.get("tipo")) == "automatico":
        return evidencia_automatica(lineas)
    return recortar("; ".join(lineas), MAX_JUICIO)


def _primera_linea(r: Resultado) -> str:
    lineas: list[str] = r.get("evidencia") or []
    return recortar(lineas[0], MAX_JUICIO) if lineas else ""


def _insignia(estado: str) -> Insignia:
    emoji, texto = ETIQUETAS[estado]
    return Insignia(estado, texto, emoji)


def _criterio(r: Resultado) -> Linea:
    return [Negrita(r["id"]), " ", _texto(r.get("nombre"))]


def _areas(resultados: list[Resultado]) -> list[tuple[str, list[Resultado]]]:
    """Base criteria grouped by thematic area, in area order."""
    grupos: dict[Any, tuple[str, list[Resultado]]] = {}
    for r in resultados:
        if _es_propio(r):
            continue
        area = r.get("area")
        nombre = _texto(r.get("area_nombre")) or (f"Área {area}" if area not in (None, "") else "Otros criterios")
        grupos.setdefault(area if area not in (None, "") else nombre, (nombre, []))[1].append(r)

    def clave(k: Any) -> tuple[int, Any]:
        return (0, int(k)) if str(k).isdigit() else (1, str(k))

    return [grupos[k] for k in sorted(grupos, key=clave)]


def _grupos(diag: Diagnostico) -> list[tuple[str, list[Resultado]]]:
    """Areas, then the teacher's own criteria."""
    grupos = _areas(diag["resultados"])
    propios = [r for r in diag["resultados"] if _es_propio(r)]
    if propios:
        grupos.append((AREA_PROPIOS, propios))
    return grupos


def _cuenta(resultados: list[Resultado]) -> dict[str, int]:
    return {e: sum(1 for r in resultados if r["estado"] == e) for e in ESTADOS}


# ---------------------------------------------------------------- sections


def _cabecera(diag: Diagnostico) -> list[Bloque]:
    curso = diag.get("curso") or {}
    partes: Linea = [Negrita("Curso: "), _texto(curso.get("nombre")) or "sin nombre"]
    partes += [SALTO, Negrita("Fecha: "), _texto(diag.get("fecha")) or date.today().isoformat()]
    instancia = _texto(curso.get("instancia") or diag.get("instancia"))
    if instancia:
        url = urlsplit(instancia if "//" in instancia else f"https://{instancia}")
        partes += [SALTO, Negrita("Instancia: "), f"{url.hostname or ''}{url.path.rstrip('/')}"]
    return [Parrafo(partes, "meta")]


_FRASES = {
    "cumple": ("cumple", "cumplen"),
    "parcial": ("cumple parcialmente", "cumplen parcialmente"),
    "no_cumple": ("no cumple", "no cumplen"),
    "no_verificable": ("por revisar a mano", "por revisar a mano"),
    "no_aplica": ("no aplica", "no aplican"),
}


def _frase_conteo(resultados: list[Resultado]) -> str:
    cuenta = _cuenta(resultados)
    partes = [f"{cuenta[e]} {_FRASES[e][cuenta[e] != 1]}" for e in COLUMNAS_RESUMEN if cuenta[e]]
    return _lista_y(partes)


def _resumen(diag: Diagnostico) -> list[Bloque]:
    filas: list[list[Celda]] = []
    for nombre, resultados in _grupos(diag):
        cuenta = _cuenta(resultados)
        filas.append([nombre, *[str(cuenta[e]) for e in COLUMNAS_RESUMEN], str(len(resultados))])
    total = _cuenta(diag["resultados"])
    fila_total: list[Celda] = [[Negrita("Total")]]
    fila_total += [[Negrita(str(total[e]))] for e in COLUMNAS_RESUMEN]
    fila_total.append([Negrita(str(len(diag["resultados"])))])
    filas.append(fila_total)
    bloques: list[Bloque] = [
        Encabezado(2, "Resumen"),
        Tabla(["Área", *[_insignia(e) for e in COLUMNAS_RESUMEN], "Total"], filas, "resumen", con_total=True),
    ]
    niveles: Linea = []
    for clave, etiqueta in (("esencial", "Esenciales"), ("recomendado", "Recomendados")):
        del_nivel = [r for r in diag["resultados"] if _clave(r.get("nivel")) == clave]
        if del_nivel:
            if niveles:
                niveles.append(SALTO)
            niveles += [Negrita(f"{etiqueta} ({len(del_nivel)}): "), _punto(_frase_conteo(del_nivel))]
    if niveles:
        bloques.append(Parrafo(niveles))
    propios = [r for r in diag["resultados"] if _es_propio(r)]
    if propios:
        n = len(propios)
        bloques.append(Parrafo([f"Se incluye{'n' if n != 1 else ''} {n} criterio{'s' if n != 1 else ''} "
                                f"propio{'s' if n != 1 else ''} del docente."]))
    desactivados = [d for d in diag.get("desactivados") or [] if isinstance(d, dict) and d.get("id")]
    if desactivados:
        lista = ", ".join(f"{_texto(d['id'])} ({_texto(d.get('nombre'))})" if d.get("nombre")
                          else _texto(d["id"]) for d in desactivados)
        bloques.append(Parrafo([f"No se usaron por decisión del docente: {lista}."]))
    return bloques


def _donde(r: Resultado | None) -> str:
    return _texto(r.get("donde")) if r else ""


def _prioritarios(resultados: list[Resultado]) -> list[Resultado]:
    """Essential criteria not met (then partly met), taking one per area in turn so the list covers the course."""
    candidatos = sorted((r for r in resultados
                         if _clave(r.get("nivel")) == "esencial" and r["estado"] in ("no_cumple", "parcial")),
                        key=_orden)
    turno: dict[tuple[str, str], int] = {}
    claves = []
    for r in candidatos:
        area = AREA_PROPIOS if _es_propio(r) else _texto(r.get("area"))
        turno[(r["estado"], area)] = turno.get((r["estado"], area), -1) + 1
        orden_area = (2, 0) if _es_propio(r) else ((0, int(area)) if area.isdigit() else (1, 0))
        claves.append((ESTADOS.index(r["estado"]), turno[(r["estado"], area)], orden_area, _clave_id(r["id"])))
    orden = sorted(range(len(candidatos)), key=lambda i: claves[i])
    return [candidatos[i] for i in orden[:MAX_HALLAZGOS]]


def _hallazgos(diag: Diagnostico) -> list[Bloque]:
    por_id = {r["id"]: r for r in diag["resultados"]}
    items: list[Linea] = []
    for h in diag.get("hallazgos") or []:
        texto = _texto(h.get("texto")) if isinstance(h, dict) else _texto(h)
        if not texto:
            continue
        ids = [_texto(i) for i in (h.get("criterios") or [] if isinstance(h, dict) else []) if _texto(i)]
        item: Linea = [_punto(texto)]
        if ids:
            item.append(f" ({', '.join(ids)})")
        dondes = list(dict.fromkeys(d for d in (_donde(por_id.get(i)) for i in ids) if d))
        if dondes:
            item += [SALTO, Negrita("Dónde se corrige: "), _punto("; ".join(dondes))]
        items.append(item)
    bloques: list[Bloque] = [Encabezado(2, "Hallazgos prioritarios")]
    if items:
        return [*bloques, Lista(items, ordenada=True)]
    pendientes = _prioritarios(diag["resultados"])
    if not pendientes:
        return [*bloques, Parrafo(["No hay criterios esenciales sin cumplir."])]
    for r in pendientes:
        evidencia = evidencia_corta(r) if _clave(r.get("tipo")) == "automatico" else _primera_linea(r)
        item = [Negrita(f"{r['id']} · {_texto(r.get('nombre'))}"), f" ({ETIQUETAS[r['estado']][1].lower()})"]
        if evidencia:
            item.append(f": {_punto(evidencia)}")
        if _donde(r):
            item += [SALTO, Negrita("Dónde se corrige: "), _punto(_donde(r))]
        items.append(item)
    return [*bloques, Parrafo(["Criterios esenciales que no se cumplen o se cumplen solo en parte:"]),
            Lista(items, ordenada=True)]


def _tabla_resultados(resultados: list[Resultado]) -> Tabla:
    filas: list[list[Celda]] = [
        [_criterio(r), NIVELES.get(_clave(r.get("nivel")), _texto(r.get("nivel"))), _insignia(r["estado"]),
         evidencia_corta(r)]
        for r in sorted(resultados, key=_orden)
    ]
    return Tabla(["Criterio", "Nivel", "Estado", "Evidencia"], filas, "resultados")


def _resultados(diag: Diagnostico) -> list[Bloque]:
    bloques: list[Bloque] = [Encabezado(2, "Resultados por área")]
    for nombre, resultados in _grupos(diag):
        bloques += [Encabezado(3, nombre), _tabla_resultados(resultados)]
    bloques.append(Parrafo(["Cada criterio muestra hasta tres ejemplos; la lista completa de elementos está en "
                            "diagnostico.json."], "aclaracion"))
    return bloques


def _fuente_ra(fuente: str) -> str:
    clave = _clave(fuente)
    if not fuente or clave.startswith("sin_ra"):
        return "no se encontraron resultados de aprendizaje"
    for prefijo, texto in (("aula:", "documento publicado en el aula"),
                           ("archivo del docente:", "archivo entregado por el docente")):
        if fuente.lower().startswith(prefijo):
            nombre = fuente[len(prefijo):].strip()
            return f"{texto} «{nombre}»" if nombre else texto
    return fuente


def _alineada(valor: Any) -> Celda:
    clave = _clave(valor)
    if valor is True:
        clave = "si"
    elif valor is False:
        clave = "no"
    if clave in ALINEADA:
        clase, emoji, texto = ALINEADA[clave]
        return Insignia(clase, texto, emoji)
    return _texto(valor)


def _alineamiento(diag: Diagnostico) -> list[Bloque]:
    bloques: list[Bloque] = [Encabezado(2, "Alineamiento con los resultados de aprendizaje")]
    ali = diag.get("alineamiento")
    if not isinstance(ali, dict) or not ali:
        return [*bloques, Parrafo(["El diagnóstico no incluye el alineamiento con los resultados de aprendizaje."])]
    bloques.append(Parrafo([Negrita("Fuente: "), _punto(_mayuscula(_fuente_ra(_texto(ali.get("fuente_ra")))))]))
    ras = [x for x in ali.get("ra") or [] if x]
    if ras:
        items: list[Linea] = []
        for x in ras:
            if isinstance(x, dict):
                items.append([Negrita(_texto(x.get("id"))), " ", _texto(x.get("texto"))])
            else:
                items.append([_texto(x)])
        bloques += [Encabezado(3, "Resultados de aprendizaje"), Lista(items)]
    else:
        bloques.append(Parrafo(["Sin RA: el alineamiento no se pudo verificar."]))
    matriz = [m for m in ali.get("matriz") or [] if isinstance(m, dict)]
    if matriz:
        filas: list[list[Celda]] = [[[Negrita(_texto(m.get("ra")))], _texto(m.get("actividades")) or "sin actividades",
                                     recortar(_texto(m.get("peso")), MAX_CELDA)] for m in matriz]
        bloques += [Encabezado(3, "Resultados de aprendizaje y actividades que los evalúan"),
                    Tabla(["RA", "Actividades", "Peso en el libro"], filas, "matriz")]
    actividades = [a for a in ali.get("actividades") or [] if isinstance(a, dict)]
    if actividades:
        filas = [[_texto(a.get("actividad")), _texto(a.get("unidad")), _texto(a.get("ra")),
                  _alineada(a.get("alineada")), recortar(_texto(a.get("motivo")), MAX_JUICIO)] for a in actividades]
        bloques += [Encabezado(3, "Cada actividad calificable frente a su unidad"),
                    Tabla(["Actividad", "Unidad", "RA", "¿Alineada?", "Por qué"], filas, "actividades")]
    problemas = [t for t in (_texto(p) for p in ali.get("problemas") or []) if t]
    bloques.append(Encabezado(3, "Problemas encontrados"))
    bloques.append(Lista([[_punto(p)] for p in problemas]) if problemas
                   else Parrafo(["No se registraron problemas de alineamiento."]))
    return bloques


def _revisar_a_mano(diag: Diagnostico) -> list[Bloque]:
    bloques: list[Bloque] = [Encabezado(2, "Para revisar a mano")]
    pendientes = [r for _, grupo in _grupos(diag) for r in sorted(grupo, key=_orden) if r["estado"] == "no_verificable"]
    if pendientes:
        bloques.append(Parrafo(["Estos criterios no se pudieron comprobar automáticamente. Revíselos en el AVAC:"]))
        items: list[Linea] = []
        for r in pendientes:
            item: Linea = [Negrita(f"{r['id']} · {_texto(r.get('nombre'))}")]
            if _donde(r):
                item.append(f" — Dónde: {_punto(_donde(r))}")
            if _texto(r.get("que_comprobar")):
                item.append(f" Qué mirar: {_punto(_texto(r.get('que_comprobar')))}")
            if _primera_linea(r):
                item += [SALTO, f"Por qué no se pudo comprobar: {_punto(_primera_linea(r))}"]
            items.append(item)
        bloques.append(Lista(items, casillas=True))
    else:
        bloques.append(Parrafo(["Todos los criterios se pudieron comprobar."]))
    avisos = [t for t in (_texto(a) for a in diag.get("avisos") or []) if t]
    if avisos:
        bloques += [Encabezado(3, "Avisos"), Lista([[_punto(a)] for a in avisos])]
    return bloques


def construir(diag: Diagnostico) -> Documento:
    """The report as a document, from a diagnostico.json already checked by `cargar`."""
    doc = Documento(TITULO)
    doc.bloques += [Encabezado(1, TITULO), *_cabecera(diag), *_resumen(diag), *_hallazgos(diag),
                    *_resultados(diag), *_alineamiento(diag), *_revisar_a_mano(diag),
                    Encabezado(2, "Privacidad"), Parrafo([PRIVACIDAD])]
    return doc


# ---------------------------------------------------------------- Markdown


def _md_texto(texto: str, celda: bool = False) -> str:
    texto = re.sub(r"\s+", " ", texto).replace("<", "&lt;")
    return texto.replace("|", "\\|") if celda else texto


def _md_linea(partes: Linea, celda: bool = False, sangria: str = "") -> str:
    salida = []
    for p in partes:
        if isinstance(p, Salto):
            salida.append("<br>" if celda else f"  \n{sangria}")
        elif isinstance(p, Negrita):
            texto = _md_texto(p, celda)
            espacio = texto[len(texto.rstrip()):]
            salida.append(f"**{texto.rstrip()}**{espacio}" if texto.strip() else texto)
        else:
            salida.append(_md_texto(p, celda))
    return "".join(salida)


def _md_celda(celda: Celda) -> str:
    if isinstance(celda, Insignia):
        return f"{celda.emoji} {celda.texto}".strip()
    if isinstance(celda, str):
        return _md_texto(celda, celda=True)
    return _md_linea(celda, celda=True)


def a_markdown(doc: Documento) -> str:
    partes: list[str] = []
    for b in doc.bloques:
        if isinstance(b, Encabezado):
            partes.append(f"{'#' * b.nivel} {_md_texto(b.texto)}")
        elif isinstance(b, Parrafo):
            partes.append(_md_linea(b.partes))
        elif isinstance(b, Lista):
            lineas = []
            for i, item in enumerate(b.items, start=1):
                marca = f"{i}." if b.ordenada else ("- [ ]" if b.casillas else "-")
                lineas.append(f"{marca} {_md_linea(item, sangria=' ' * (len(marca) + 1))}")
            partes.append("\n".join(lineas))
        else:
            filas = [
                "| " + " | ".join(_md_celda(c) for c in b.cabeceras) + " |",
                "|" + "|".join("---" for _ in b.cabeceras) + "|",
                *("| " + " | ".join(_md_celda(c) for c in fila) + " |" for fila in b.filas),
            ]
            partes.append("\n".join(filas))
    return "\n\n".join(partes) + "\n"


# ---------------------------------------------------------------- HTML

_CSS = """
@page { size: A4; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; color: #1f2933;
       font-size: 10pt; line-height: 1.45; margin: 0 auto; max-width: 980px; padding: 24px; }
h1 { font-size: 20pt; color: #0b3c6f; margin: 0 0 6px; padding-bottom: 6px; border-bottom: 3px solid #0b3c6f; }
h2 { font-size: 14pt; color: #0b3c6f; margin: 26px 0 8px; padding-bottom: 3px; border-bottom: 1px solid #c9d6e3;
     break-after: avoid; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #24425f; margin: 18px 0 6px; break-after: avoid; page-break-after: avoid; }
p { margin: 6px 0; }
p.meta { color: #3e4c59; margin-bottom: 14px; }
p.aclaracion { color: #52606d; font-size: 9pt; font-style: italic; }
table { width: 100%; border-collapse: collapse; margin: 6px 0 10px; font-size: 9pt; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th { background: #e8eef5; color: #1f3b57; text-align: left; font-weight: 600; }
th, td { border: 1px solid #d3dce6; padding: 5px 7px; vertical-align: top; }
tbody tr:nth-child(even) td { background: #f7f9fb; }
table.resumen td:not(:first-child), table.resumen th:not(:first-child) { text-align: center; width: 10%; }
table.resumen tr.total td { background: #e8eef5; }
table.resultados td:nth-child(1) { width: 24%; }
table.resultados td:nth-child(2) { width: 11%; }
table.resultados td:nth-child(3) { width: 13%; }
table.matriz td:nth-child(1) { width: 8%; }
table.actividades td:nth-child(3) { width: 8%; }
table.actividades td:nth-child(4) { width: 12%; }
.insignia { display: inline-block; padding: 1px 7px; border-radius: 9px; font-size: 8.5pt; font-weight: 600;
            white-space: nowrap; border: 1px solid transparent; }
.e-cumple { background: #e3f4e8; color: #1d6b35; border-color: #b9e2c5; }
.e-parcial { background: #fff3d1; color: #7a5200; border-color: #f2d98c; }
.e-no_cumple { background: #fde4e4; color: #a12020; border-color: #f3b9b9; }
.e-no_verificable { background: #e5edfb; color: #1f4e9c; border-color: #bccff2; }
.e-no_aplica { background: #eef0f2; color: #52606d; border-color: #d5d9de; }
ol, ul { margin: 6px 0 10px; padding-left: 22px; }
li { margin: 4px 0; break-inside: avoid; page-break-inside: avoid; }
ul.casillas { list-style: none; padding-left: 4px; }
ul.casillas li { padding-left: 22px; text-indent: -22px; }
.casilla { display: inline-block; width: 11px; height: 11px; border: 1.5px solid #52606d; border-radius: 2px;
           margin-right: 9px; vertical-align: -1px; text-indent: 0; }
@media print { body { padding: 0; max-width: none; } }
"""


def _html_linea(partes: Linea) -> str:
    salida = []
    for p in partes:
        if isinstance(p, Salto):
            salida.append("<br>")
        elif isinstance(p, Negrita):
            salida.append(f"<strong>{html.escape(p)}</strong>")
        else:
            salida.append(html.escape(p))
    return "".join(salida)


def _html_celda(celda: Celda) -> str:
    if isinstance(celda, Insignia):
        return f'<span class="insignia e-{html.escape(celda.clase)}">{html.escape(celda.texto)}</span>'
    if isinstance(celda, str):
        return html.escape(celda)
    return _html_linea(celda)


def _html_bloque(b: Bloque) -> str:
    if isinstance(b, Encabezado):
        return f"<h{b.nivel}>{html.escape(b.texto)}</h{b.nivel}>"
    if isinstance(b, Parrafo):
        clase = f' class="{b.clase}"' if b.clase else ""
        return f"<p{clase}>{_html_linea(b.partes)}</p>"
    if isinstance(b, Lista):
        etiqueta = "ol" if b.ordenada else "ul"
        clase = ' class="casillas"' if b.casillas else ""
        casilla = '<span class="casilla"></span>' if b.casillas else ""
        items = "".join(f"<li>{casilla}{_html_linea(i)}</li>" for i in b.items)
        return f"<{etiqueta}{clase}>{items}</{etiqueta}>"
    cabecera = "".join(f"<th>{_html_celda(c)}</th>" for c in b.cabeceras)
    filas = []
    for n, fila in enumerate(b.filas, start=1):
        clase = ' class="total"' if b.con_total and n == len(b.filas) else ""
        filas.append(f"<tr{clase}>" + "".join(f"<td>{_html_celda(c)}</td>" for c in fila) + "</tr>")
    return f'<table class="{b.clase}"><thead><tr>{cabecera}</tr></thead><tbody>{"".join(filas)}</tbody></table>'


def a_html(doc: Documento) -> str:
    """Self-contained HTML (inline CSS, no scripts, fonts or external files), printable on A4."""
    cuerpo = "\n".join(_html_bloque(b) for b in doc.bloques)
    return (
        "<!DOCTYPE html>\n<html lang=\"es\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{html.escape(doc.titulo)}</title>\n<style>{_CSS}</style>\n</head>\n<body>\n{cuerpo}\n</body>\n</html>\n"
    )
