"""Pure parsers: Moodle 4.5 HTML/JSON -> plain dicts.

Every HTML parser starts from #region-main (see html_utils.region_main) and never
reads side blocks. None of these functions touch the network.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from typing import Any

from bs4 import Tag

from avac_diag import moodle_selectores as sel
from avac_diag.html_utils import (
    atributo,
    campos_formulario,
    clases,
    entero,
    html_interior,
    id_de_enlace,
    numero,
    region_main,
    region_main_obligatoria,
    sopa_de,
    texto,
)
from avac_diag.tipos import (
    ActividadCurso,
    Ajustes,
    Calificacion,
    CategoriaBanco,
    CategoriaLibro,
    EdicionCuestionario,
    EstadoCurso,
    Finalizacion,
    FinalizacionCurso,
    FormularioModulo,
    ItemLibro,
    Leccion,
    Libro,
    ModuloEstado,
    ModuloVista,
    PaginaLeccion,
    PreguntaCuestionario,
    RetroGlobal,
    Rubrica,
    SeccionEstado,
    SeccionVista,
    Valoraciones,
    VistaCurso,
)

# ---------------------------------------------------------------- AJAX state


def _datos_ajax(respuesta: object) -> Any:
    """The `data` of the first call in a lib/ajax/service.php response."""
    if isinstance(respuesta, str):
        respuesta = json.loads(respuesta)
    if not isinstance(respuesta, list):
        return respuesta
    if not respuesta:
        raise ValueError("Respuesta AJAX vacía")
    primera = respuesta[0]
    if primera.get("error"):
        exc = primera.get("exception") or {}
        raise ValueError(exc.get("message") or "Error del servicio AJAX")
    return primera.get("data")


def _numero_seccion(s: dict[str, Any]) -> int:
    return int(s.get("number", s.get("section", 0)))


def _seccion_estado(s: dict[str, Any]) -> SeccionEstado:
    return {
        "id": int(s["id"]),
        "numero": _numero_seccion(s),
        "nombre": s.get("title") or s.get("rawtitle") or "",
        "visible": bool(s.get("visible", True)),
        "tiene_resumen": bool(s.get("hassummary", False)),
        "tiene_restriccion": bool(s.get("hasrestrictions", False)),
        "componente": s.get("component"),
        "cmlist": [int(x) for x in s.get("cmlist") or []],
    }


def _modulo_estado(c: dict[str, Any]) -> ModuloEstado:
    return {
        "cmid": int(c["id"]),
        # Moodle 4.5: "module" is the plugin name (forum); "modname" is the display name (Foro).
        "tipo": c.get("module") or c.get("plugin", "").removeprefix("mod_") or c.get("modname") or "",
        "tipo_nombre": c.get("modname") or "",
        "nombre": c.get("name") or "",
        "visible": bool(c.get("visible", True)),
        "seccion_id": int(c["sectionid"]) if c.get("sectionid") is not None else None,
        "tiene_restriccion": bool(c.get("hascmrestrictions", False)),
        "sangria": c.get("indent", 0),
        "modo_grupo": c.get("groupmode"),
    }


def parsear_estado(respuesta: object) -> EstadoCurso:
    """Parse the lib/ajax/service.php response for core_courseformat_get_state.

    Returns {"curso": {...}, "secciones": [...], "modulos": {cmid: {...}}}.
    """
    datos = _datos_ajax(respuesta)
    estado = json.loads(datos) if isinstance(datos, str) else datos
    curso = estado.get("course") or {}
    secciones = [_seccion_estado(s) for s in sorted(estado.get("section") or [], key=_numero_seccion)]
    modulos = {m["cmid"]: m for m in (_modulo_estado(c) for c in estado.get("cm") or [])}
    return {"curso": {"id": curso.get("id"), "formato": curso.get("format")},
            "secciones": secciones, "modulos": modulos}


# ---------------------------------------------------------------- course page


def _primero(nodo: Tag, selectores: Sequence[str], filtro: Callable[[Tag], bool] | None = None) -> Tag | None:
    """First match by selector priority (not by document order)."""
    for s in selectores:
        for cand in nodo.select(s):
            if filtro is None or filtro(cand):
                return cand
    return None


def _cmid_de_nodo(nodo: Tag) -> int | None:
    for attr in ("data-id", "id"):
        m = re.search(r"(\d+)$", atributo(nodo, attr))
        if m:
            return int(m.group(1))
    return None


def texto_disponibilidad(nodo: Tag | None) -> str:
    """Restriction text without the «Mostrar más / Mostrar menos» toggle and excerpt."""
    if nodo is None:
        return ""
    copia = sopa_de(nodo)
    completo = copia.select(sel.SEL_DISPONIBILIDAD_COMPLETA)
    if completo:
        partes = [texto(x) for x in completo if not x.find_parent("button") and x.name != "span"]
        if partes:
            return _sin_duplicados("\n".join(partes))
    for el in copia.select(sel.SEL_DISPONIBILIDAD_RESUMIDA):
        el.decompose()
    return _sin_duplicados(texto(copia))


def _sin_duplicados(txt: str) -> str:
    vistas: list[str] = []
    for linea in txt.split("\n"):
        linea = linea.strip()
        if linea and linea not in vistas and linea not in sel.TEXTOS_ALTERNAR:
            vistas.append(linea)
    return "\n".join(vistas)


def _dentro_de_texto(nodo: Tag) -> bool:
    return any(set(clases(padre)) & set(sel.CLASES_CONTENEDOR_TEXTO) for padre in nodo.parents)


def _es_seccion(nodo: Tag) -> bool:
    return atributo(nodo, "data-for") == sel.ATRIBUTO_SECCION or (
        nodo.name == "li" and sel.CLASE_SECCION in clases(nodo))


def _seccion_padre(nodo: Tag) -> Tag | None:
    return next((padre for padre in nodo.parents if _es_seccion(padre)), None)


def _dentro_de_modulo(nodo: Tag) -> bool:
    return bool(nodo.find_parent(attrs={"data-for": sel.ATRIBUTO_MODULO})
                or nodo.find_parent("li", class_=sel.CLASE_MODULO))


def _propio_de_seccion(nodo: Tag, sec: Tag) -> bool:
    """The node belongs to this section itself, not to one of its modules or subsections."""
    return not _dentro_de_modulo(nodo) and _seccion_padre(nodo) is sec


def _datos_modulo_vista(li: Tag) -> ModuloVista:
    desc = _primero(li, sel.SEL_DESCRIPCION_MODULO)
    disp = _primero(li, sel.SEL_DISPONIBILIDAD_MODULO)
    tipo = next((c[len(sel.PREFIJO_CLASE_TIPO_MODULO):] for c in clases(li)
                 if c.startswith(sel.PREFIJO_CLASE_TIPO_MODULO)), None)
    item = li.select_one(sel.SEL_NOMBRE_ACTIVIDAD)
    nombre = (atributo(item, sel.ATRIBUTO_NOMBRE_ACTIVIDAD) if item is not None
              else texto(li.select_one(sel.SEL_NOMBRE_INSTANCIA)).split("\n")[0])
    return {
        "tipo": tipo,
        "nombre": nombre,
        "descripcion_html": html_interior(desc),
        "descripcion_texto": texto(desc),
        "restriccion_texto": texto_disponibilidad(disp),
    }


def _modulos_de_vista(main: Tag) -> dict[int, ModuloVista]:
    modulos: dict[int, ModuloVista] = {}
    for li in main.select(sel.SEL_MODULO):
        if _dentro_de_texto(li):
            continue
        cmid = _cmid_de_nodo(li)
        if cmid is not None and cmid not in modulos:
            modulos[cmid] = _datos_modulo_vista(li)
    return modulos


def _cmlist_de_seccion(sec: Tag) -> list[int]:
    cmlist: list[int] = []
    for li in sec.select(sel.SEL_MODULO):
        if _seccion_padre(li) is sec and not _dentro_de_texto(li):
            cmid = _cmid_de_nodo(li)
            if cmid is not None and cmid not in cmlist:
                cmlist.append(cmid)
    return cmlist


def _datos_seccion_vista(sec: Tag) -> SeccionVista:
    def propio(c: Tag) -> bool:
        return _propio_de_seccion(c, sec)

    resumen = _primero(sec, sel.SEL_RESUMEN_SECCION, propio)
    disp = _primero(sec, sel.SEL_DISPONIBILIDAD_SECCION, propio)
    titulo = sec.select_one(sel.SEL_TITULO_SECCION)
    return {
        "nombre": texto(titulo).split("\n")[0] if titulo is not None else "",
        "cmlist": _cmlist_de_seccion(sec),
        "resumen_html": html_interior(resumen),
        "resumen_texto": texto(resumen),
        "restriccion_texto": texto_disponibilidad(disp),
    }


def _claves_seccion(sec: Tag) -> tuple[str | None, str | None]:
    """(section id, section number) from the section node, when present."""
    sid = atributo(sec, "data-id") or None
    num: str | None = atributo(sec, "data-number") or atributo(sec, "data-sectionid") or None
    if not num:
        m = re.match(r"section-(\d+)$", atributo(sec, "id"))
        num = m.group(1) if m else None
    return sid, num


def _secciones_de_vista(nodos: list[Tag]) -> dict[str, SeccionVista]:
    secciones: dict[str, SeccionVista] = {}
    for sec in nodos:
        if sec.find_parent(attrs={"data-for": sel.ATRIBUTO_MODULO}):
            continue
        datos = _datos_seccion_vista(sec)
        sid, num = _claves_seccion(sec)
        if sid and sid.isdigit():
            secciones[f"id:{sid}"] = datos
        if num and num.isdigit():
            secciones.setdefault(f"num:{num}", datos)
    return secciones


def parsear_vista_curso(html: str) -> VistaCurso:
    """course/view.php: section summaries and restriction text, module descriptions.

    Returns {"secciones": {key: {...}}, "modulos": {cmid: {...}}} where key is
    "id:<sectionid>" and "num:<number>" (both, when available). Raises ValueError
    when the page has no #region-main or no sections (the markup changed).
    """
    main = region_main_obligatoria(html, "La página del curso no tiene #region-main")
    nodos = [s for s in main.select(sel.SEL_SECCION) if not _dentro_de_texto(s)]
    if not nodos:
        raise ValueError("No se encontraron las secciones en la página del curso")
    modulos = _modulos_de_vista(main)
    return {"secciones": _secciones_de_vista(nodos), "modulos": modulos}


# ---------------------------------------------------------------- module settings

_REVISION = re.compile(
    r"^(attempt|correctness|maxmarks|marks|specificfeedback|generalfeedback|rightanswer|overallfeedback)"
    r"(during|immediately|open|closed)$"
)
_COMPLETION_IGNORAR = {"completion", "completionunlocked", "completiongradeitemnumber"}
_NOMBRE_CONDICION = {"usegrade": "grade"}


def _formulario_principal(main: Tag) -> Tag | None:
    forms = main.find_all("form")
    if not forms:
        return None
    return max(forms, key=lambda f: len(f.find_all(["input", "select", "textarea"])))


def parsear_modedit(html: str) -> FormularioModulo:
    """course/modedit.php?update=<cmid>: settings of one activity or resource."""
    valores, etiquetas = parsear_formulario(html, "No se encontró el formulario de ajustes")
    descripcion_html = str(valores.pop("introeditor[text]", "") or "")
    ajustes = dict(valores)
    return {
        "ajustes": ajustes,
        "etiquetas": etiquetas,
        "descripcion_html": descripcion_html.strip(),
        "descripcion_texto": texto(descripcion_html) if descripcion_html else "",
        "finalizacion": finalizacion_desde_ajustes(ajustes),
        "restriccion_json": restriccion_desde_ajustes(ajustes),
        "revision": revision_cuestionario(ajustes),
        "retro_global": retro_global(ajustes),
    }


def _nombre_condicion(clave: str) -> str:
    sufijo = clave[len("completion"):]
    return _NOMBRE_CONDICION.get(sufijo, sufijo)


def _condiciones_finalizacion(a: Ajustes) -> list[str]:
    condiciones: list[str] = []
    for clave, valor in a.items():
        if not clave.startswith("completion") or clave in _COMPLETION_IGNORAR:
            continue
        if clave.startswith("completionexpected") or "[" in clave:
            continue
        if clave.endswith("enabled"):
            if str(valor) == "1":
                base = clave[: -len("enabled")]
                cantidad = a.get(base)
                nombre = _nombre_condicion(base)
                condiciones.append(f"{nombre}:{cantidad}" if cantidad not in (None, "") else nombre)
            continue
        if f"{clave}enabled" in a:
            continue  # value handled with its "enabled" checkbox
        if str(valor) not in ("", "0", "None"):
            nombre = _nombre_condicion(clave)
            condiciones.append(nombre if str(valor) == "1" else f"{nombre}:{valor}")
    return condiciones


def finalizacion_desde_ajustes(a: Ajustes) -> Finalizacion | None:
    """Completion mode and conditions from the module settings form.

    Moodle 4.5 sends `completion` as a radio (0 none, 1 manual, 2 automatic) or,
    when completion is locked, as a hidden input. If it is missing, the mode is
    derived: 2 when any condition is on, otherwise 0.
    """
    condiciones = _condiciones_finalizacion(a)
    if "completion" in a and a.get("completion") not in (None, ""):
        modo = entero(a.get("completion")) or 0
    elif condiciones:
        modo = 2
    elif any(k.startswith("completion") for k in a):
        modo = 0
    else:
        return None
    if modo != 2:
        condiciones = []  # Moodle ignores the conditions unless completion is automatic
    return {"modo": modo, "condiciones": condiciones}


def restriccion_desde_ajustes(a: Ajustes) -> str | None:
    crudo = a.get("availabilityconditionsjson")
    if not crudo:
        return None
    try:
        datos = json.loads(crudo)
    except ValueError:
        return str(crudo)
    if not datos.get("c"):
        return None
    return json.dumps(datos, ensure_ascii=False)


def revision_cuestionario(a: Ajustes) -> dict[str, list[str]] | None:
    revision: dict[str, list[str]] = {}
    for clave, valor in a.items():
        m = _REVISION.match(clave)
        if m and str(valor) not in ("0", "", "None"):
            revision.setdefault(m.group(1), []).append(m.group(2))
    return revision or None


def retro_global(a: Ajustes) -> list[RetroGlobal]:
    mensajes: list[RetroGlobal] = []
    i = 0
    while f"feedbacktext[{i}][text]" in a:
        txt = texto(str(a.get(f"feedbacktext[{i}][text]") or ""))
        limite = a.get(f"feedbackboundaries[{i}]")
        if txt:
            mensajes.append({"desde": limite if limite not in (None, "") else None, "texto": txt})
        i += 1
    return mensajes


def _calificacion_especial(tipo: str, a: Ajustes, etiquetas: dict[str, str]) -> Calificacion | None:
    """Workshop, SCORM and quiz keep their grade outside the standard modgrade fields."""
    if tipo == "workshop":
        maxima = numero(a.get("grade"))
        if not maxima:
            return None
        return {"maxima": maxima, "metodo": str(a.get("strategy") or "simple"),
                "categoria": etiquetas.get("gradecategory"),
                "maxima_evaluacion": numero(a.get("gradinggrade")),
                "categoria_evaluacion": etiquetas.get("gradinggradecategory"),
                "aprobacion": a.get("submissiongradepass")}
    if tipo == "scorm":
        maxima = numero(a.get("maxgrade"))
        return {"maxima": maxima, "metodo": "simple", "categoria": etiquetas.get("gradecat")} if maxima else None
    maxima = numero(a.get("grade"))  # quiz
    return {"maxima": maxima, "metodo": "simple", "categoria": etiquetas.get("gradecat"),
            "aprobacion": a.get("gradepass")}


def calificacion_desde_ajustes(tipo: str, a: Ajustes, etiquetas: dict[str, str]) -> Calificacion | None:
    """Grade settings: max grade, method (simple|rubric|guide|...) and category.

    Forum ratings (assessed/scale) are not the forum grade; see valoraciones_foro.
    """
    if tipo in ("workshop", "scorm", "quiz"):
        return _calificacion_especial(tipo, a, etiquetas)
    if tipo == "forum":
        grupo, area, cat, aprob = "grade_forum", "forum", "gradecat_forum", "gradepass_forum"
    else:
        grupo, area, cat, aprob = "grade", "submissions", "gradecat", "gradepass"
    modo = a.get(f"{grupo}[modgrade_type]")
    if modo in (None, "", "none"):
        return None
    return {
        "maxima": numero(a.get(f"{grupo}[modgrade_point]")) if modo == "point" else None,
        "metodo": a.get(f"advancedgradingmethod_{area}") or "simple",
        "categoria": etiquetas.get(cat),
        "tipo": modo,
        "escala": etiquetas.get(f"{grupo}[modgrade_scale]") if modo == "scale" else None,
        "aprobacion": a.get(aprob),
    }


def valoraciones_foro(a: Ajustes, etiquetas: dict[str, str]) -> Valoraciones | None:
    """Forum ratings (assessed/scale), separate from whole-forum grading."""
    if str(a.get("assessed", "0")) in ("0", "", "None"):
        return None
    modo = a.get("scale[modgrade_type]")
    return {
        "agregacion": etiquetas.get("assessed") or a.get("assessed"),
        "tipo": modo,
        "maxima": numero(a.get("scale[modgrade_point]")) if modo == "point" else None,
        "escala": etiquetas.get("scale[modgrade_scale]") if modo == "scale" else None,
        "categoria": etiquetas.get("gradecat"),
    }


def areas_calificacion_avanzada(tipo: str, ajustes: Ajustes) -> list[tuple[str, str]]:
    """(component, area) pairs whose advanced grading method is rubric or guide."""
    out = []
    for clave, valor in ajustes.items():
        if clave.startswith("advancedgradingmethod_") and valor in ("rubric", "guide"):
            out.append((f"mod_{tipo}", clave[len("advancedgradingmethod_"):]))
    return out


# ---------------------------------------------------------------- rubrics and guides


def _opciones_definicion(main: Tag) -> dict[str, bool | str]:
    opciones: dict[str, bool | str] = {}
    for op in main.select(sel.SEL_OPCIONES_DEFINICION):
        clave = next((c for c in clases(op) if c != "option"), None)
        if not clave:
            continue
        caja = op.find("input", attrs={"type": "checkbox"})
        if caja is not None:
            opciones[clave] = caja.has_attr("checked")
        else:
            valor = op.select_one(sel.SEL_VALOR_OPCION)
            opciones[clave] = texto(valor) if valor is not None else texto(op)
    return opciones


def _cabecera_definicion(main: Tag) -> Rubrica:
    """Name, status and options of a rubric or marking guide."""
    titulo = main.select_one(sel.SEL_NOMBRE_DEFINICION)
    estado_n = (titulo if titulo is not None else main).select_one(sel.SEL_ESTADO_DEFINICION)
    nombre = None
    if titulo is not None:
        copia = sopa_de(titulo)
        for st in copia.select(sel.SEL_ESTADO_DEFINICION):
            st.decompose()
        nombre = texto(copia) or None
    return {"nombre": nombre, "estado": (texto(estado_n) or None) if estado_n is not None else None,
            "opciones": _opciones_definicion(main)}


def _criterios_rubrica(rub: Tag) -> list[dict[str, Any]]:
    criterios = []
    for tr in rub.select(sel.SEL_CRITERIO):
        niveles = []
        for td in tr.select(sel.SEL_NIVEL_RUBRICA):
            puntos = td.select_one(sel.SEL_PUNTOS_NIVEL)
            niveles.append({"definicion": texto(td.select_one(sel.SEL_DEFINICION_NIVEL)),
                            "puntos": numero(texto(puntos)) if puntos is not None else None})
        criterios.append({"descripcion": texto(tr.select_one(sel.SEL_DESCRIPCION_CRITERIO_RUBRICA)),
                          "niveles": niveles})
    return criterios


def _criterios_guia(guia: Tag) -> list[dict[str, Any]]:
    return [{
        "nombre": texto(tr.select_one(sel.SEL_NOMBRE_CRITERIO_GUIA)),
        "descripcion": texto(tr.select_one(sel.SEL_DESCRIPCION_CRITERIO_GUIA)),
        "descripcion_evaluadores": texto(tr.select_one(sel.SEL_DESCRIPCION_EVALUADORES_GUIA)),
        "maxima": numero(texto(tr.select_one(sel.SEL_MAXIMO_CRITERIO_GUIA))),
    } for tr in guia.select(sel.SEL_CRITERIO)]


def parsear_definicion_calificacion(html: str) -> Rubrica | None:
    """grade/grading/manage.php: rubric or marking guide definition, status and options."""
    main = region_main(html)
    if main is None:
        return None
    rub = main.select_one(sel.SEL_RUBRICA)
    if rub is not None:
        return {"metodo": "rubric", **_cabecera_definicion(main),
                "descripcion": texto(main.select_one(sel.SEL_DESCRIPCION_RUBRICA)),
                "criterios": _criterios_rubrica(rub)}
    guia = main.select_one(sel.SEL_GUIA)
    if guia is not None:
        return {"metodo": "guide", **_cabecera_definicion(main),
                "descripcion": texto(main.select_one(sel.SEL_DESCRIPCION_GUIA)),
                "criterios": _criterios_guia(guia)}
    return None


# ---------------------------------------------------------------- quiz and lesson

_ALEATORIA = re.compile(r"^\((?P<cat>[^()]+)\)")


def _pregunta(li: Tag) -> PreguntaCuestionario:
    cl = clases(li)
    tipo = next((c[len(sel.PREFIJO_CLASE_TIPO_PREGUNTA):] for c in cl
                 if c.startswith(sel.PREFIJO_CLASE_TIPO_PREGUNTA)), None)
    aleatoria = tipo == "random" or "random" in cl
    if tipo is None and aleatoria:
        tipo = "random"
    marca = li.select_one(sel.SEL_PUNTOS_PREGUNTA)
    nombre = texto(li.select_one(sel.SEL_NOMBRE_PREGUNTA)) or None
    pregunta: PreguntaCuestionario = {"tipo": tipo or "desconocido",
                                      "puntos": numero(texto(marca)) if marca is not None else None,
                                      "aleatoria": aleatoria, "nombre": nombre}
    if aleatoria and nombre:
        m = _ALEATORIA.match(nombre)
        pregunta["categoria"] = m.group("cat").strip() if m else None
    return pregunta


def parsear_edicion_cuestionario(html: str) -> EdicionCuestionario:
    """mod/quiz/edit.php?cmid=: question types, marks, random slots and maximum grade."""
    main = region_main_obligatoria(html)
    maxgrade = main.select_one(sel.SEL_CALIFICACION_MAXIMA_CUESTIONARIO)
    return {"preguntas": [_pregunta(li) for li in main.select(sel.SEL_PREGUNTA_CUESTIONARIO)],
            "calificacion_maxima": numero(atributo(maxgrade, "value") or None) if maxgrade is not None else None}


def parsear_edicion_leccion(html: str) -> Leccion:
    """mod/lesson/edit.php?id=: page titles, types and jumps (collapsed view)."""
    main = region_main_obligatoria(html)
    paginas: list[PaginaLeccion] = []
    tabla = main.select_one(sel.SEL_TABLA_LECCION)
    if tabla is not None:
        for tr in tabla.select("tbody tr"):
            celdas = tr.find_all("td")
            if len(celdas) < 2:
                continue
            saltos = [s for s in texto(celdas[2]).split("\n") if s] if len(celdas) > 2 else []
            paginas.append({"titulo": texto(celdas[0]), "tipo": texto(celdas[1]), "saltos": saltos})
    return {"paginas": paginas}


# ---------------------------------------------------------------- course-level pages


def parsear_formulario(html: str,
                       sin_formulario: str = "No se encontró el formulario") -> tuple[Ajustes, dict[str, str]]:
    """Generic settings form inside #region-main (course/edit.php, modedit.php, category.php...)."""
    main = region_main_obligatoria(html)
    form = _formulario_principal(main)
    if form is None:
        raise ValueError(sin_formulario)
    return campos_formulario(form)


def parsear_finalizacion_curso(html: str) -> FinalizacionCurso:
    """course/completion.php: which course completion criteria are enabled."""
    valores, _ = parsear_formulario(html)
    activas = sorted(k for k, v in valores.items()
                     if k.startswith("criteria_") and str(v) not in ("0", "", "None") and not isinstance(v, list))
    listas = {k: v for k, v in valores.items() if k.startswith("criteria_") and isinstance(v, list) and v}
    agregacion = valores.get("overall_aggregation")
    return {"criterios_activos": activas, "listas": listas, "agregacion": agregacion}


def _nivel(tr: Tag) -> int | None:
    for el in [tr, *tr.find_all("td", limit=1)]:
        for c in clases(el):
            if re.fullmatch(r"level\d+", c):
                return int(c[5:])
    return None


def _cmid_de_enlace(nodo: Tag | None) -> int | None:
    return id_de_enlace(nodo.select_one(sel.SEL_ENLACE_MODULO) if nodo is not None else None)


class _ArbolLibro:
    """Builds the gradebook categories while walking the setup table rows in order."""

    def __init__(self) -> None:
        self.categorias: list[CategoriaLibro] = []
        self._por_id: dict[str, CategoriaLibro] = {}
        self._pila: list[tuple[int, CategoriaLibro]] = []

    def _subir_hasta(self, nivel: int) -> None:
        while self._pila and self._pila[-1][0] >= nivel:
            self._pila.pop()

    def agregar_categoria(self, cat: CategoriaLibro, id_categoria: str) -> None:
        self.categorias.append(cat)
        if id_categoria:
            self._por_id[id_categoria] = cat
        self._subir_hasta(cat["nivel"])
        self._pila.append((cat["nivel"], cat))

    def agregar_item(self, item: ItemLibro, nivel: int, id_padre: str) -> None:
        padre = self._por_id.get(id_padre)
        if padre is None:
            self._subir_hasta(nivel)
            padre = self._pila[-1][1] if self._pila else (self.categorias[0] if self.categorias else None)
        if padre is not None:
            padre["items"].append(item)


def _nombre_fila_libro(celda: Tag | None) -> str:
    titulo = celda.select_one(sel.SEL_TITULO_FILA) if celda is not None else None
    nodo = titulo if titulo is not None else celda
    return texto(nodo).split("\n")[0].strip() if nodo is not None else ""


def _categoria_libro(tr: Tag, nombre: str, peso: float | None, maxima: float | None, nivel: int) -> CategoriaLibro:
    celda_estado = tr.select_one(sel.SEL_COLUMNA_ESTADO)
    estado = [" ".join(x.split()) for x in celda_estado.stripped_strings] if celda_estado is not None else []
    return {"nombre": nombre, "peso": peso, "maxima": maxima,
            "agregacion": estado[0] if estado else None,
            "opciones": estado[1:], "nivel": nivel, "items": [],
            "raiz": sel.CLASE_CATEGORIA_CURSO in clases(tr)}


def _leer_fila_libro(tr: Tag, arbol: _ArbolLibro) -> None:
    cl = set(clases(tr))
    if sel.CLASE_FILA_ESPACIO in cl or not ((sel.CLASES_FILA_CATEGORIA | {sel.CLASE_FILA_ITEM}) & cl):
        return
    if sel.CLASES_FILA_TOTAL & cl:
        return  # category totals: their values are on the category row
    nivel = _nivel(tr) or 1
    celda = tr.select_one(sel.SEL_COLUMNA_NOMBRE)
    nombre = _nombre_fila_libro(celda)
    peso_input = tr.select_one(sel.SEL_PESO)
    peso = (numero(atributo(peso_input, "value") or None) if peso_input is not None
            else numero(texto(tr.select_one(sel.SEL_COLUMNA_PESO))))
    grademax = atributo(tr, "data-grademax")
    maxima = numero(grademax) if grademax else numero(texto(tr.select_one(sel.SEL_COLUMNA_RANGO)))
    if sel.CLASES_FILA_CATEGORIA & cl and sel.CLASE_FILA_ITEM not in cl:
        arbol.agregar_categoria(_categoria_libro(tr, nombre, peso, maxima, nivel), atributo(tr, "data-category"))
    else:
        item: ItemLibro = {"nombre": nombre, "cmid": _cmid_de_enlace(celda), "peso": peso, "maxima": maxima}
        arbol.agregar_item(item, nivel, atributo(tr, "data-parent-category"))


def parsear_libro(html: str) -> Libro:
    """grade/edit/tree/index.php: categories (aggregation, max, weight) and items. No grades."""
    main = region_main_obligatoria(html)
    tabla = main.select_one(sel.SEL_TABLA_LIBRO)
    if tabla is None:
        raise ValueError("No se encontró la tabla del libro de calificaciones")
    arbol = _ArbolLibro()
    for tr in tabla.select("tr"):
        _leer_fila_libro(tr, arbol)
    categorias = arbol.categorias
    if not categorias:
        # Every gradebook has at least the course category: the markup changed.
        raise ValueError("No se encontraron categorías en la tabla del libro de calificaciones")
    if not any(c["raiz"] for c in categorias):
        categorias[0]["raiz"] = True
    return {"categorias": categorias}


_CUENTA = re.compile(r"^(?P<nombre>.+?)\s*\((?P<n>\d+)\)\s*$")
_CONTEXTOS = (
    ("curso", ("curso", "course")),
    ("categoria", ("categoría", "categoria", "category")),
    ("sistema", ("sistema", "system")),
    ("modulo", ("actividad", "módulo", "modulo", "cuestionario", "quiz", "activity", "module")),
)


def _contexto(encabezado: str) -> str:
    bajo = encabezado.lower()
    for clave, prefijos in _CONTEXTOS:
        if any(bajo.startswith(p) for p in prefijos):
            return clave
    return "otro"


def _categorias_de_filtro(filtro: Tag, vistos: set[tuple[str | None, str]]) -> list[CategoriaBanco]:
    """Categories of the category filter <select>, grouped by its disabled context headings."""
    filas: list[CategoriaBanco] = []
    contexto: str | None = None
    for op in filtro.find_all(["option", "optgroup"]):
        if op.name == "optgroup":
            contexto = _contexto(atributo(op, "label"))
            continue
        etiqueta = texto(op).replace(" ", " ").strip()
        if op.has_attr("disabled") or sel.CLASE_ENCABEZADO_SUGERENCIAS in clases(op):
            contexto = _contexto(etiqueta)
            continue
        if etiqueta.lower().startswith(sel.PREFIJOS_CATEGORIA_SUPERIOR):
            continue
        m = _CUENTA.match(etiqueta)
        nombre = (m.group("nombre") if m else etiqueta).strip()
        if not nombre or (contexto, nombre) in vistos:
            continue
        vistos.add((contexto, nombre))
        filas.append({"nombre": nombre, "preguntas": int(m.group("n")) if m else 0,
                      "contexto": contexto, "id": op.get("value")})
    return filas


def _categorias_de_lista(nodos: list[Tag], vistos: set[tuple[str | None, str]]) -> list[CategoriaBanco]:
    """Categories of the category management list (no context headings)."""
    filas: list[CategoriaBanco] = []
    for nodo in nodos:
        nombre_n = nodo.select_one(sel.SEL_NOMBRE_CATEGORIA)
        cuenta = nodo.select_one(sel.SEL_CUENTA_PREGUNTAS)
        if nombre_n is None or cuenta is None:
            continue
        nombre = texto(nombre_n).split("\n")[0].strip()
        n = entero(atributo(cuenta, "data-questioncount") or texto(cuenta))
        if nombre and n is not None and (None, nombre) not in vistos:
            vistos.add((None, nombre))
            filas.append({"nombre": nombre, "preguntas": n, "contexto": None, "id": nodo.get("data-categoryid")})
    return filas


def parsear_banco(html: str) -> list[CategoriaBanco]:
    """Question bank categories with counts and context (curso, categoria, sistema, modulo).

    Raises ValueError when the page has neither the category filter nor a category list.

    Moodle 4.5 lists them in the category filter (select[data-field-name=category]),
    grouped by disabled «Curso: …» / «Categoría: …» headings. «Superior para …»
    entries are the invisible top categories and are skipped.
    """
    main = region_main_obligatoria(html)
    filtros = main.select(sel.SEL_FILTRO_CATEGORIAS)
    nodos = main.select(sel.SEL_NODO_CATEGORIA)
    if not filtros and not nodos:
        raise ValueError("No se encontró la lista de categorías del banco de preguntas")
    vistos: set[tuple[str | None, str]] = set()
    filas: list[CategoriaBanco] = []
    for filtro in filtros:
        filas += _categorias_de_filtro(filtro, vistos)
        if filas:
            return filas
    return filas + _categorias_de_lista(nodos, vistos)


def _fila_actividad(tr: Tag) -> ActividadCurso | None:
    enlace = tr.select_one(sel.SEL_ENLACE_MODULO)
    celdas = tr.find_all("td")
    if enlace is None or len(celdas) < 2:
        return None
    vistas_txt = texto(celdas[1])
    ultimo = texto(celdas[-1]) if len(celdas) >= 3 else ""
    m = re.search(r"\(([^()]*)\)\s*$", ultimo)
    relativo = m.group(1).strip() if m else (ultimo if ultimo and not re.search(r"\d{4}", ultimo) else None)
    return {"cmid": id_de_enlace(enlace), "nombre": texto(enlace),
            "vistas": entero(vistas_txt) if re.search(r"\d", vistas_txt) else 0,
            "ultimo_acceso_relativo": relativo or None}


def parsear_actividad_curso(html: str) -> list[ActividadCurso]:
    """report/outline/index.php: aggregated views per activity. No names of people."""
    main = region_main_obligatoria(html)
    filas: list[ActividadCurso] = []
    vistos: set[int] = set()
    for tr in main.select("table tr"):
        fila = _fila_actividad(tr)
        if fila is None or (fila["cmid"] is not None and fila["cmid"] in vistos):
            continue
        filas.append(fila)
        if fila["cmid"] is not None:
            vistos.add(fila["cmid"])
    return filas
