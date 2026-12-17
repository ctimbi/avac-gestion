"""Moodle 4.5 markup knowledge: page paths, CSS selectors and class names.

When Moodle changes its markup, this is the module to update. The URL allowlist
(privacy.py) keeps its own literal paths on purpose: the security boundary stays
explicit and reviewable in one place.
"""

from __future__ import annotations

# ---------------------------------------------------------------- page paths (relative to the instance)

RUTA_CURSO = "course/view.php"
RUTA_AJUSTES_CURSO = "course/edit.php"
RUTA_FINALIZACION_CURSO = "course/completion.php"
RUTA_AJUSTES_MODULO = "course/modedit.php"
RUTA_CALIFICACION_AVANZADA = "grade/grading/manage.php"
RUTA_EDICION_CUESTIONARIO = "mod/quiz/edit.php"
RUTA_EDICION_LECCION = "mod/lesson/edit.php"
RUTA_LIBRO = "grade/edit/tree/index.php"
RUTA_BANCO = "question/edit.php"
RUTA_CATEGORIAS_BANCO = "question/bank/managecategories/category.php"
RUTA_ACTIVIDAD_CURSO = "report/outline/index.php"
RUTA_RECURSO = "mod/resource/view.php"
RUTA_AJAX = "lib/ajax/service.php"
RUTA_INICIO_SESION = "login/index.php"

# URL fragments.
FRAGMENTO_LOGIN = "/login/"
FRAGMENTO_ARCHIVO = "pluginfile.php"
FRAGMENTO_CONTENIDO_RECURSO = "/mod_resource/content/"

# Path segments that never belong to the instance root.
SEGMENTOS_MOODLE = (
    "/course/", "/login/", "/my/", "/mod/", "/grade/", "/question/", "/user/",
    "/admin/", "/lib/", "/report/", "/enrol/", "/message/", "/blocks/",
)

# ---------------------------------------------------------------- page frame

ID_REGION_PRINCIPAL = "region-main"
PREFIJO_ID_PAGINA_LOGIN = "page-login"
ID_FORMULARIO_LOGIN = "login"
SEL_CAJA_ERROR = ".errorbox, #notice.errorbox, .box.errorbox"
SEL_CAMPO_CURSO_FORMULARIO = 'form input[name="course"]'
# Checked in the browser during «login»: the session is ready when this is absent.
SEL_FORMULARIO_LOGIN_JS = "form#login, #login, body#page-login-index"
# Institutional sign-in button on the login page (Microsoft SSO through auth/oidc).
SEL_BOTON_SSO = 'a[href*="auth/oidc/"]'

# ---------------------------------------------------------------- course page (course/view.php)

SEL_SECCION = '[data-for="section"], li.section'
SEL_MODULO = '[data-for="cmitem"], li.activity'
ATRIBUTO_SECCION = "section"  # data-for value of a section
ATRIBUTO_MODULO = "cmitem"  # data-for value of a module
CLASE_SECCION = "section"
CLASE_MODULO = "activity"
PREFIJO_CLASE_TIPO_MODULO = "modtype_"
SEL_NOMBRE_ACTIVIDAD = "[data-activityname]"
ATRIBUTO_NOMBRE_ACTIVIDAD = "data-activityname"
SEL_NOMBRE_INSTANCIA = ".instancename"
SEL_DESCRIPCION_MODULO = (".activity-altcontent", ".contentafterlink", ".activity-description", ".description")
SEL_DISPONIBILIDAD_MODULO = (".activity-availability .availabilityinfo", ".availabilityinfo")
SEL_RESUMEN_SECCION = (".summarytext", ".section-summary", ".summary")
SEL_DISPONIBILIDAD_SECCION = (
    ".section_availability .availabilityinfo", ".section_availability", ".availabilityinfo",
)
SEL_TITULO_SECCION = ".sectionname, [data-for=section_title]"
# Containers of text written by the teacher (summaries, descriptions). Course
# structure found inside them (e.g. a pasted «li.activity») is content, not structure.
CLASES_CONTENEDOR_TEXTO = (
    "no-overflow", "summarytext", "section-summary", "summary", "activity-description", "contentafterlink",
)
# Restriction text: full text, and the toggle/excerpt that duplicate it.
SEL_DISPONIBILIDAD_COMPLETA = ".expanded-content"
SEL_DISPONIBILIDAD_RESUMIDA = "button, .collapsed-content, .availability-excerpt"
TEXTOS_ALTERNAR = ("Mostrar más", "Mostrar menos")

# ---------------------------------------------------------------- rubrics and marking guides

SEL_OPCIONES_DEFINICION = ".options .option"
SEL_VALOR_OPCION = ".value"
SEL_NOMBRE_DEFINICION = ".definition-name"
SEL_ESTADO_DEFINICION = ".status"
SEL_RUBRICA = ".gradingform_rubric"
SEL_DESCRIPCION_RUBRICA = ".gradingform_rubric-description"
SEL_CRITERIO = "tr.criterion"
SEL_NIVEL_RUBRICA = "td.level"
SEL_DEFINICION_NIVEL = ".definition"
SEL_PUNTOS_NIVEL = ".scorevalue, .score"
SEL_DESCRIPCION_CRITERIO_RUBRICA = "td.description"
SEL_GUIA = ".gradingform_guide"
SEL_DESCRIPCION_GUIA = ".gradingform_guide-description"
SEL_NOMBRE_CRITERIO_GUIA = ".criterionshortname, .shortname"
SEL_DESCRIPCION_CRITERIO_GUIA = ".criteriondescription"
SEL_DESCRIPCION_EVALUADORES_GUIA = ".criteriondescriptionmarkers"
SEL_MAXIMO_CRITERIO_GUIA = ".criteriondescriptionscore, .maxscore"

# ---------------------------------------------------------------- quiz and lesson editing

SEL_PREGUNTA_CUESTIONARIO = "li.slot"
PREFIJO_CLASE_TIPO_PREGUNTA = "qtype_"
SEL_PUNTOS_PREGUNTA = ".instancemaxmark"
SEL_NOMBRE_PREGUNTA = ".questionname"
SEL_CALIFICACION_MAXIMA_CUESTIONARIO = "input[name=maxgrade], #inputmaxgrade"
SEL_TABLA_LECCION = "table.generaltable, table.edit-pages, table"

# ---------------------------------------------------------------- gradebook setup (grade/edit/tree/index.php)

SEL_TABLA_LIBRO = "#grade_edit_tree_table, table.setup-grades, table"
CLASES_FILA_CATEGORIA = frozenset({"category", "coursecategory"})
CLASE_FILA_ITEM = "item"
CLASE_CATEGORIA_CURSO = "coursecategory"
CLASES_FILA_TOTAL = frozenset({"categoryitem", "courseitem"})
CLASE_FILA_ESPACIO = "spacer"
SEL_COLUMNA_NOMBRE = ".column-name"
SEL_TITULO_FILA = ".rowtitle"
SEL_PESO = "input[name^=weight_]"
SEL_COLUMNA_PESO = ".column-weight"
SEL_COLUMNA_RANGO = ".column-range"
SEL_COLUMNA_ESTADO = ".column-status"
SEL_ENLACE_MODULO = 'a[href*="/mod/"][href*="view.php"]'

# ---------------------------------------------------------------- question bank

SEL_FILTRO_CATEGORIAS = 'select[data-field-name="category"], select[name=category], select[name=cat]'
SEL_NODO_CATEGORIA = "[data-categoryid], li.list_item, .category-item"
SEL_NOMBRE_CATEGORIA = "a, .categoryname, .rowtitle"
SEL_CUENTA_PREGUNTAS = ".questioncount, [data-questioncount], .badge"
CLASE_ENCABEZADO_SUGERENCIAS = "suggestions-heading"
PREFIJOS_CATEGORIA_SUPERIOR = ("superior para", "top for", "superior")

# ---------------------------------------------------------------- resource page (embedded or pop-up file)

# Elements a Moodle resource page uses to show or link its file (embed, pop-up, open).
ENLACES_RECURSO = (("a", "href"), ("object", "data"), ("embed", "src"), ("iframe", "src"))
