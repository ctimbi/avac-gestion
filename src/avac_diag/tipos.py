"""Shapes of the JSON documents the tool reads and writes (aula.json, evaluacion.json).

They document the contracts in docs/DISENO.md and docs/CLI.md for the type checker;
at run time they are plain dicts.
"""

from __future__ import annotations

from typing import Any, Literal, NotRequired, TypedDict

Ajustes = dict[str, Any]
"""Fields of a Moodle settings form, as the browser would submit them."""

Estado = Literal["cumple", "parcial", "no_cumple", "no_aplica", "no_verificable"]

# ---------------------------------------------------------------- course structure (AJAX state)


class CursoEstado(TypedDict):
    id: int | None
    formato: str | None


class SeccionEstado(TypedDict):
    id: int
    numero: int
    nombre: str
    visible: bool
    tiene_resumen: bool
    tiene_restriccion: bool
    componente: str | None
    cmlist: list[int]


class ModuloEstado(TypedDict):
    cmid: int
    tipo: str
    tipo_nombre: NotRequired[str]
    nombre: str
    visible: bool
    seccion_id: int | None
    tiene_restriccion: bool
    sangria: int
    modo_grupo: int | None


class EstadoCurso(TypedDict):
    curso: CursoEstado
    secciones: list[SeccionEstado]
    modulos: dict[int, ModuloEstado]


# ---------------------------------------------------------------- course page (course/view.php)


class ModuloVista(TypedDict):
    tipo: str | None
    nombre: str
    descripcion_html: str
    descripcion_texto: str
    restriccion_texto: str


class SeccionVista(TypedDict):
    nombre: str
    cmlist: list[int]
    resumen_html: str
    resumen_texto: str
    restriccion_texto: str


class VistaCurso(TypedDict):
    secciones: dict[str, SeccionVista]
    modulos: dict[int, ModuloVista]


# ---------------------------------------------------------------- modules


class Restriccion(TypedDict):
    json: str | None
    texto: str


class Finalizacion(TypedDict):
    modo: int
    condiciones: list[str]


class Calificacion(TypedDict, total=False):
    maxima: float | None
    metodo: str
    categoria: str | None
    tipo: str
    escala: str | None
    aprobacion: Any
    maxima_evaluacion: float | None
    categoria_evaluacion: str | None


class Valoraciones(TypedDict):
    agregacion: Any
    tipo: Any
    maxima: float | None
    escala: str | None
    categoria: str | None


class Rubrica(TypedDict, total=False):
    metodo: Literal["rubric", "guide"]
    area: str
    nombre: str | None
    estado: str | None
    opciones: dict[str, bool | str]
    descripcion: str
    criterios: list[dict[str, Any]]


class PreguntaCuestionario(TypedDict):
    tipo: str
    puntos: float | None
    aleatoria: bool
    nombre: str | None
    categoria: NotRequired[str | None]


class RetroGlobal(TypedDict):
    desde: Any
    texto: str


class Cuestionario(TypedDict):
    preguntas: list[PreguntaCuestionario]
    revision: dict[str, list[str]] | None
    retro_global: list[RetroGlobal]


class PaginaLeccion(TypedDict):
    titulo: str
    tipo: str
    saltos: list[str]


class Leccion(TypedDict):
    paginas: list[PaginaLeccion]


class FormularioModulo(TypedDict):
    """course/modedit.php, parsed."""

    ajustes: Ajustes
    etiquetas: dict[str, str]
    descripcion_html: str
    descripcion_texto: str
    finalizacion: Finalizacion | None
    restriccion_json: str | None
    revision: dict[str, list[str]] | None
    retro_global: list[RetroGlobal]


class EdicionCuestionario(TypedDict):
    """mod/quiz/edit.php, parsed."""

    preguntas: list[PreguntaCuestionario]
    calificacion_maxima: float | None


class Modulo(TypedDict):
    cmid: int
    tipo: str
    tipo_nombre: str | None
    nombre: str
    visible: bool
    descripcion_html: str
    descripcion_texto: str
    finalizacion: Finalizacion | None
    restriccion: Restriccion | None
    calificacion: Calificacion | None
    ajustes: Ajustes | None
    rubrica: Rubrica | None
    cuestionario: Cuestionario | None
    detalle_leido: bool
    modo_grupo: NotRequired[int | None]
    valoraciones: NotRequired[Valoraciones | None]
    leccion: NotRequired[Leccion | None]


class Seccion(TypedDict):
    id: int
    numero: int
    nombre: str
    visible: bool
    delegada: bool
    # None: unknown (the course page could not be read), not «empty».
    resumen_html: str | None
    resumen_texto: str | None
    restriccion: Restriccion | None
    modulos: list[Modulo]


# ---------------------------------------------------------------- course-level pages


class FinalizacionCurso(TypedDict):
    criterios_activos: list[str]
    listas: dict[str, Any]
    agregacion: Any


class Curso(TypedDict):
    id: int
    nombre: str | None
    formato: str | None
    finalizacion_habilitada: bool | None
    ajustes: Ajustes | None
    nombre_corto: NotRequired[Any]
    finalizacion_curso: NotRequired[FinalizacionCurso | None]


class ItemLibro(TypedDict):
    nombre: str
    cmid: int | None
    peso: float | None
    maxima: float | None


class CategoriaLibro(TypedDict):
    nombre: str
    peso: float | None
    maxima: float | None
    agregacion: str | None
    opciones: list[str]
    nivel: int
    items: list[ItemLibro]
    raiz: bool


class Libro(TypedDict):
    categorias: list[CategoriaLibro]


class CategoriaBanco(TypedDict):
    nombre: str
    preguntas: int
    contexto: str | None
    id: Any


class Banco(TypedDict):
    categorias: list[CategoriaBanco]


class ActividadCurso(TypedDict):
    cmid: int | None
    nombre: str
    vistas: int | None
    ultimo_acceso_relativo: str | None


# ---------------------------------------------------------------- syllabus («plan analítico»)

EstadoPlan = Literal["descargado", "sin_ra", "formato_no_admitido", "no_descargable", "no_encontrado"]


class CandidatoPlan(TypedDict):
    cmid: int
    tipo: str
    nombre: str
    seccion: int | None
    puntaje: int


class ModuloPlan(TypedDict):
    cmid: int | None  # None for the «Documentos Académicos» block
    nombre: str
    seccion: int | None
    tipo: str


class PlanAnalitico(TypedDict):
    estado: EstadoPlan
    archivo: str | None
    modulo: ModuloPlan | None
    contiene_titulo_ra: bool | None
    candidatos: list[CandidatoPlan]
    avisos: list[str]


# ---------------------------------------------------------------- aula.json

class Aula(TypedDict):
    _nota: str
    version: int
    leido: str
    instancia: str
    curso: Curso
    secciones: list[Seccion]
    libro: Libro | None
    banco: Banco | None
    actividad_curso: list[ActividadCurso] | None
    avisos: list[str]
    plan_analitico: NotRequired[PlanAnalitico]

# ---------------------------------------------------------------- evaluacion.json


class BaseCriterio(TypedDict):
    id: Any
    nombre: Any
    origen: str  # "base" (criterios.yaml) or "propio" (the teacher's mis-criterios.md)
    area: Any  # thematic area number (key of «areas» in criterios.yaml); None for the teacher's own
    area_nombre: str | None
    nivel: Any
    tipo: Any
    donde: Any
    que_comprobar: Any


class ResultadoCriterio(BaseCriterio):
    estado: Estado
    ratio: NotRequired[float | None]
    evidencia: list[str]


class PendienteJuicio(BaseCriterio):
    pregunta: Any
    extracto: NotRequired[dict[str, Any]]
    extracto_archivo: NotRequired[str]
    extracto_kb: NotRequired[float]


class Resumen(TypedDict):
    cumple: int
    parcial: int
    no_cumple: int
    no_aplica: int
    no_verificable: int
    esenciales_pendientes: list[Any]
    pendientes_juicio: int


class Desactivado(TypedDict):
    id: Any
    nombre: Any


class CriteriosPropios(TypedDict):
    archivo: str
    cantidad: int


class Evaluacion(TypedDict):
    version: int
    curso: dict[str, Any]
    instancia: Any
    aula_leida: Any
    criterios_version: Any
    criterios_archivo: NotRequired[str]
    resumen: Resumen
    resultados: list[ResultadoCriterio]
    pendientes_juicio: list[PendienteJuicio]
    alineamiento: dict[str, Any]
    reglas_redaccion: list[Any]
    avisos_lectura: list[str]
    avisos: list[str]
    criterios_propios: CriteriosPropios | None
    desactivados: list[Desactivado]
