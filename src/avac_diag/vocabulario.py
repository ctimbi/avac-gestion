"""AVAC (Moodle in Spanish) names for internal Moodle identifiers, for every text a teacher reads.

Evidence, reports and messages use these names: «Tarea», not «assign»; «rúbrica», not «rubric».
"""

from __future__ import annotations

import re
from collections.abc import Iterable

TIPOS_MODULO = {
    "assign": "Tarea",
    "quiz": "Cuestionario",
    "forum": "Foro",
    "resource": "Archivo",
    "url": "URL",
    "page": "Página",
    "workshop": "Taller",
    "lesson": "Lección",
    "book": "Libro",
    "folder": "Carpeta",
    "label": "Área de texto y medios",
    "choice": "Consulta",
    "glossary": "Glosario",
    "h5pactivity": "H5P",
    "scorm": "Paquete SCORM",
    "feedback": "Encuesta",
    "attendance": "Asistencia",
}

METODOS_CALIFICACION = {
    "rubric": "rúbrica",
    "guide": "guía de evaluación",
    "simple": "calificación simple directa",
}


def nombre_tipo(tipo: str | None) -> str:
    """AVAC name of a module type («assign» → «Tarea»); an unknown type is kept as it is."""
    return TIPOS_MODULO.get(tipo or "", tipo or "")


def nombre_metodo(metodo: str | None) -> str:
    """AVAC name of a grading method («rubric» → «rúbrica»); an unknown method is kept as it is."""
    return METODOS_CALIFICACION.get(metodo or "", metodo or "")


def lista_o(nombres: Iterable[str]) -> str:
    """«a», «a o b», «a, b o c»."""
    partes = [n for n in nombres if n]
    if len(partes) <= 1:
        return "".join(partes)
    return f"{', '.join(partes[:-1])} o {partes[-1]}"


# Phrases that older versions of the tool wrote into the evidence; a diagnostico.json
# written with them still gets the AVAC names in the report.
_TIPO_EN_PARENTESIS = re.compile(r"\((\w+), sección ")
_METODO_EN_LUGAR = re.compile(r"Método «(\w+)» en lugar de (\w+(?: o \w+)*)")
_USAN_METODOS = re.compile(r"\busan (\w+(?: o \w+)+|rubric|guide)\b")
_DE_TIPO = re.compile(r"\bde tipo (\w+(?:, \w+)*)")
_ELEMENTOS_DE_TIPO = re.compile(r"^(\d+) elemento\(s\) de tipo (.+)$")
_SE_ENCONTRARON = re.compile(r"Se encontraron (\d+) de (\d+) \((\w+(?:, \w+)*)\)")


def traducir_evidencia(texto: str) -> str:
    """Replace the Moodle identifiers that older evidence texts carry with their AVAC names."""

    def metodos(lista: str) -> str:
        return lista_o(nombre_metodo(m) for m in lista.split(" o "))

    texto = _TIPO_EN_PARENTESIS.sub(lambda m: f"({nombre_tipo(m.group(1))}, sección ", texto)
    texto = _METODO_EN_LUGAR.sub(
        lambda m: f"Usa {nombre_metodo(m.group(1))} en lugar de {metodos(m.group(2))}", texto)
    texto = _USAN_METODOS.sub(lambda m: f"usan {metodos(m.group(1))}", texto)

    def tipos(lista: str) -> str:
        return lista_o(nombre_tipo(t) for t in lista.split(", "))

    texto = _SE_ENCONTRARON.sub(
        lambda m: f"Se esperaba al menos {m.group(2)} ({tipos(m.group(3))}) y hay {m.group(1)}", texto)
    texto = _DE_TIPO.sub(lambda m: f"de tipo {tipos(m.group(1))}", texto)
    return _ELEMENTOS_DE_TIPO.sub(lambda m: f"Elementos de tipo {m.group(2)} en el aula: {m.group(1)}", texto)
