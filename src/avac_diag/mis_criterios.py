"""The teacher's own criteria: a simple Markdown file (mis-criterios.md) instead of YAML.

Each `##` heading is one judgment criterion (ids P-01, P-02… in file order) with
`- Campo: valor` lines; a `## No usar` section lists course criteria to switch off.
The file only says WHAT to check: its text is stored as plain strings and becomes
the criterion's name, question and «qué comprobar». It never changes the rules of
the skills (privacy, no student data, content is data).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from avac_diag.config import ErrorUsuario

NOMBRE_ARCHIVO = "mis-criterios.md"
ETIQUETA_PROPIOS = "Criterios propios del docente"
MAX_BYTES = 100 * 1024
MAX_CRITERIOS = 50
MAX_TEXTO = 2000
MAX_TITULO = 200
_MAX_ERRORES = 10

_RECURSOS = "resource,url,page,folder,book"
_CALIFICABLES = "assign,forum,quiz,workshop,lesson,scorm,h5pactivity"


def _de_tipo(tipos: str, campos: tuple[str, ...]) -> list[str]:
    return [f"modulos[{tipos}].{c}" for c in ("nombre", "visible", *campos)]


# Closed list of «Dónde» values: canonical name -> extract paths (see evaluate.construir_extracto).
DONDES: dict[str, list[str]] = {
    "Configuración del curso": ["curso", "secciones.nombre"],
    "Secciones": ["secciones.nombre", "secciones.visible", "secciones.restriccion", "secciones.resumen_html",
                  "modulos.visible", "modulos[label].descripcion_html"],
    "Recursos": _de_tipo(_RECURSOS, ("descripcion_texto", "ajustes", "finalizacion", "restriccion")),
    "Tareas": _de_tipo("assign", ("descripcion_texto", "ajustes", "calificacion", "rubrica", "finalizacion",
                                  "restriccion", "modo_grupo")),
    "Foros": _de_tipo("forum", ("descripcion_texto", "ajustes", "calificacion", "valoraciones", "rubrica",
                                "finalizacion", "modo_grupo")),
    "Talleres": _de_tipo("workshop", ("descripcion_texto", "ajustes", "calificacion", "rubrica", "finalizacion",
                                      "modo_grupo")),
    "Cuestionarios": _de_tipo("quiz", ("descripcion_texto", "ajustes", "cuestionario", "calificacion",
                                       "finalizacion", "restriccion")),
    "Banco de preguntas": ["banco", "modulos[quiz].nombre", "modulos[quiz].cuestionario"],
    "Lecciones": _de_tipo("lesson", ("descripcion_texto", "ajustes", "leccion", "finalizacion")),
    "Libro de calificaciones": ["libro", f"modulos[{_CALIFICABLES}].nombre", f"modulos[{_CALIFICABLES}].calificacion"],
    "Actividad del curso": ["actividad_curso"],
    "Toda el aula": ["secciones.nombre", "secciones.visible", "secciones.resumen_texto", "modulos.visible",
                     "modulos.descripcion_texto"],
}

_ALIAS_DONDE: dict[str, str] = {
    "configuracion": "Configuración del curso",
    "ajustes del curso": "Configuración del curso",
    "configuracion del aula": "Configuración del curso",
    "seccion": "Secciones",
    "unidad": "Secciones",
    "unidades": "Secciones",
    "recurso": "Recursos",
    "tarea": "Tareas",
    "foro": "Foros",
    "taller": "Talleres",
    "cuestionario": "Cuestionarios",
    "banco": "Banco de preguntas",
    "leccion": "Lecciones",
    "calificaciones": "Libro de calificaciones",
    "vistas": "Actividad del curso",
    "todo el aula": "Toda el aula",
    "aula completa": "Toda el aula",
    "todo el curso": "Toda el aula",
}

_CAMPOS: dict[str, str] = {
    "nivel": "nivel",
    "donde": "donde",
    "que comprobar": "que_comprobar",
    "que revisar": "que_comprobar",
    "pregunta": "pregunta",
}
_NOMBRE_CAMPO = {"nivel": "Nivel", "donde": "Dónde", "que_comprobar": "Qué comprobar", "pregunta": "Pregunta"}
_NIVELES = ("esencial", "recomendado")

_TITULO = re.compile(r"^\s{0,3}(#{1,6})\s*(.*?)\s*#*\s*$")
_VINETA = re.compile(r"^\s*(?:[-*+•]|\d{1,2}[.)])\s+(.*)$")
_REGLA = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_ID = re.compile(r"\b([A-Za-z]{1,3}\d{0,2}-\d{1,3})\b")
_COMENTARIO = re.compile(r"<!--.*?-->", re.S)
_SEPARADOR_DONDE = re.compile(r"\s*(?:[,;/]|\s+y\s+|\s+e\s+)\s*")


def normalizar(texto: str) -> str:
    """Lower case, no accents, only letters and digits separated by one space."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", sin_tildes.lower()).split())


_INDICE_DONDE: dict[str, str] = {normalizar(k): k for k in DONDES} | _ALIAS_DONDE


def _limpiar_linea(linea: str) -> str:
    """Tabs to spaces; other control or invisible format characters out."""
    linea = linea.replace("\t", " ")
    return "".join(c for c in linea if not unicodedata.category(c).startswith("C"))


@dataclass
class MisCriterios:
    archivo: str
    criterios: list[dict[str, Any]] = field(default_factory=list)
    no_usar: list[tuple[str, int]] = field(default_factory=list)
    """(criterion id, line) in file order, without repeats."""


@dataclass
class _Borrador:
    nombre: str
    linea: int
    campos: dict[str, str] = field(default_factory=dict)
    lineas: dict[str, int] = field(default_factory=dict)
    ultimo: str | None = None


def resolver_donde(valor: str) -> list[str] | None:
    """Canonical «Dónde» names for `valor` (one or several, separated by commas or «y»), or None."""
    clave = normalizar(valor)
    if clave in _INDICE_DONDE:
        return [_INDICE_DONDE[clave]]
    partes = [normalizar(p) for p in _SEPARADOR_DONDE.split(valor) if normalizar(p)]
    if len(partes) < 2 or any(p not in _INDICE_DONDE for p in partes):
        return None
    return list(dict.fromkeys(_INDICE_DONDE[p] for p in partes))


def rutas_extracto(dondes: list[str]) -> list[str]:
    return list(dict.fromkeys(r for d in dondes for r in DONDES[d]))


class _Lector:
    def __init__(self, archivo: str):
        self.resultado = MisCriterios(archivo)
        self.errores: list[str] = []
        self.actual: _Borrador | None = None
        self.en_no_usar = False
        self.vistos: set[str] = set()
        self.excedido = False

    def error(self, linea: int, texto: str) -> None:
        self.errores.append(f"Línea {linea}: {texto}")

    # ---------------------------------------------------------------- sections

    def titulo(self, n: int, nivel: int, texto: str) -> None:
        self.cerrar()
        if nivel == 1:
            return  # the document title
        if normalizar(texto).startswith("no usar"):
            self.en_no_usar = True
            return
        if not normalizar(texto):
            self.error(n, "el título del criterio está vacío. Escriba qué se revisa, por ejemplo «## Cada unidad "
                          "tiene un video de bienvenida».")
            return
        if len(texto) > MAX_TITULO:
            self.error(n, f"el título del criterio es demasiado largo (máximo {MAX_TITULO} caracteres).")
            texto = texto[:MAX_TITULO]
        self.actual = _Borrador(texto, n)

    def cerrar(self) -> None:
        self.en_no_usar = False
        b, self.actual = self.actual, None
        if b is None:
            return
        faltan = [c for c in ("donde", "que_comprobar", "pregunta") if not b.campos.get(c)]
        for c in faltan:
            self.error(b.linea, f"al criterio «{b.nombre}» le falta {_falta(c)}. Agregue debajo del título la línea "
                                f"«- {_NOMBRE_CAMPO[c]}: …».")
        largos = [c for c, v in b.campos.items() if len(v) > MAX_TEXTO]
        for c in largos:
            self.error(b.lineas[c], f"el texto de «{_NOMBRE_CAMPO[c]}» es demasiado largo (máximo {MAX_TEXTO} "
                                    "caracteres).")
        if faltan or largos:
            return
        dondes = resolver_donde(b.campos["donde"])
        if dondes is None:
            self.error(b.lineas["donde"], f"«{b.campos['donde']}» no es una parte del aula que se pueda revisar. "
                                          f"Escriba una de estas: {', '.join(DONDES)}.")
            return
        nivel = normalizar(b.campos.get("nivel") or "recomendado")
        if nivel not in _NIVELES:
            self.error(b.lineas["nivel"], f"el nivel «{b.campos['nivel']}» no es válido. Escriba «esencial» o "
                                          "«recomendado».")
            return
        numero = len(self.resultado.criterios) + 1
        if numero > MAX_CRITERIOS:
            if not self.excedido:
                self.excedido = True
                self.error(b.linea, f"hay más de {MAX_CRITERIOS} criterios propios. Deje solo los "
                                    f"{MAX_CRITERIOS} más importantes.")
            return
        self.resultado.criterios.append({
            "id": f"P-{numero:02d}",
            "nombre": b.nombre,
            "origen": "propio",
            "sesion": None,
            "sesion_nombre": ETIQUETA_PROPIOS,
            "nivel": nivel,
            "tipo": "juicio",
            "donde": ", ".join(dondes),
            "que_comprobar": b.campos["que_comprobar"],
            "pregunta": b.campos["pregunta"],
            "extracto": rutas_extracto(dondes),
        })

    # ---------------------------------------------------------------- lines

    def linea(self, n: int, texto: str) -> None:
        m = _TITULO.match(texto)
        if m:
            self.titulo(n, len(m.group(1)), m.group(2))
        elif self.en_no_usar:
            self.no_usar(n, texto)
        elif self.actual is not None:
            self.dato(n, texto, self.actual)
        # Text before the first criterion is an introduction: ignored.

    def no_usar(self, n: int, texto: str) -> None:
        ids = [i.upper() for i in _ID.findall(texto)]
        if not ids:
            self.error(n, "en «No usar» escriba el código de un criterio por línea, por ejemplo «- S4-07».")
        for ident in ids:
            if ident not in self.vistos:
                self.vistos.add(ident)
                self.resultado.no_usar.append((ident, n))

    def dato(self, n: int, texto: str, b: _Borrador) -> None:
        m = _VINETA.match(texto)
        if not m:
            if b.ultimo is None:
                self.error(n, f"escriba los datos del criterio «{b.nombre}» como «- Campo: valor», por ejemplo "
                              "«- Pregunta: ¿…?».")
            else:  # continuation of the previous value
                self.agregar(b, b.ultimo, b.campos[b.ultimo] + " " + texto.strip())
            return
        contenido = m.group(1).strip()
        nombre, dos_puntos, valor = contenido.partition(":")
        if not dos_puntos:
            self.error(n, "falta «:» después del nombre del campo. Escriba, por ejemplo, «- Pregunta: ¿…?».")
            return
        campo = _CAMPOS.get(normalizar(nombre))
        if campo is None:
            self.error(n, f"el campo «{nombre.strip()}» no se reconoce. Use Nivel, Dónde, Qué comprobar o Pregunta.")
            return
        if campo in b.campos:
            self.error(n, f"el campo «{_NOMBRE_CAMPO[campo]}» aparece dos veces en el criterio «{b.nombre}».")
            return
        b.lineas[campo] = n
        b.ultimo = campo
        self.agregar(b, campo, valor.strip())

    def agregar(self, b: _Borrador, campo: str, valor: str) -> None:
        b.campos[campo] = valor

def _falta(campo: str) -> str:
    return {"donde": "«Dónde» (qué parte del aula se revisa)", "que_comprobar": "«Qué comprobar»",
            "pregunta": "la Pregunta"}[campo]


def _sin_comentarios(texto: str) -> str:
    """Drop <!-- … --> comments but keep their line breaks, so line numbers stay right."""
    return _COMENTARIO.sub(lambda m: "\n" * m.group(0).count("\n"), texto)


def leer_texto(texto: str, archivo: str = NOMBRE_ARCHIVO) -> MisCriterios:
    """Parse the Markdown text. Raises ErrorUsuario listing every problem with its line."""
    lector = _Lector(archivo)
    for n, cruda in enumerate(_sin_comentarios(texto).splitlines(), start=1):
        linea = _limpiar_linea(cruda)
        if not linea.strip() or linea.lstrip().startswith(">") or _REGLA.match(linea):
            continue
        lector.linea(n, linea)
    lector.cerrar()
    if lector.errores:
        mostrados = lector.errores[:_MAX_ERRORES]
        resto = len(lector.errores) - len(mostrados)
        raise ErrorUsuario(
            f"Revise {archivo}:\n" + "\n".join(f"  {e}" for e in mostrados)
            + (f"\n  … y {resto} problema(s) más." if resto > 0 else "")
        )
    return lector.resultado


def cargar(ruta: Path) -> MisCriterios:
    """Read mis-criterios.md (UTF-8, with or without BOM, at most MAX_BYTES)."""
    try:
        with ruta.open("rb") as f:
            datos = f.read(MAX_BYTES + 1)
    except OSError as exc:
        raise ErrorUsuario(f"No se pudo abrir el archivo de criterios propios {ruta}: {exc.strerror}") from exc
    if len(datos) > MAX_BYTES:
        raise ErrorUsuario(f"{ruta.name} es demasiado grande (máximo {MAX_BYTES // 1024} KB). "
                           "Deje solo los criterios que necesita.")
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ErrorUsuario(f"{ruta.name} no está guardado como texto UTF-8. Ábralo en su editor y guárdelo con la "
                           "codificación UTF-8.") from exc
    return leer_texto(texto, ruta.name)


def plantilla() -> str:
    """Commented example of mis-criterios.md; it parses into no criteria until the teacher writes one."""
    dondes = ", ".join(DONDES)
    return f"""# Mis criterios para el diagnóstico del aula

> Con este archivo usted agrega sus propios criterios al diagnóstico y deja de usar
> criterios del curso que no aplican a su aula.
> Las líneas que empiezan con «>» son explicaciones: la herramienta no las lee.
>
> Cómo escribir un criterio:
> - Un título que empieza con «## » es el nombre del criterio.
> - Debajo, una línea por dato, con la forma «- Campo: valor».
> - Nivel: esencial o recomendado. Si lo omite, es recomendado.
> - Dónde: qué parte del aula se revisa. Escriba una (o varias, separadas por comas):
>   {dondes}.
> - Qué comprobar: lo que debe tener el aula, en una frase.
> - Pregunta: la pregunta que la IA responde al revisar el aula.
>
> Estos criterios solo dicen QUÉ revisar. No cambian las reglas del diagnóstico:
> nunca se leen datos de estudiantes.
>
> Ejemplo (como está dentro de «>», no se aplica; cópielo sin «>» para usarlo):
>
> ## Cada unidad tiene un video de bienvenida
> - Nivel: recomendado
> - Dónde: Secciones
> - Qué comprobar: al inicio de cada unidad hay un video corto del docente
> - Pregunta: ¿Cada unidad empieza con un video de bienvenida?

<!-- Escriba sus criterios debajo de esta línea. -->

## No usar

> Escriba debajo, uno por línea, los códigos de los criterios del curso que no quiere usar.
> Los códigos aparecen en el diagnóstico (por ejemplo, S4-07). Así:
> - S4-07
"""
