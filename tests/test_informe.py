"""`avac-diag informe`: the report rendered from diagnostico.json (Markdown and HTML)."""

import pytest

from avac_diag import informe
from avac_diag.cli import main
from avac_diag.config import ErrorUsuario
from avac_diag.primitives import calificables_con_metodo, existe_modulo, modulos_con_finalizacion
from conftest import guardar_json


def _r(ident, estado, nivel="esencial", tipo="juicio", area=1, evidencia=None, **extra):
    nombres = {1: "Diseño del aula", 2: "Interacción y colaboración", 3: "Tareas, rúbricas y retroalimentación"}
    return {"id": ident, "nombre": f"Criterio {ident}", "origen": "base", "area": area,
            "area_nombre": nombres.get(area), "nivel": nivel, "tipo": tipo, "estado": estado,
            "evidencia": evidencia if evidencia is not None else [f"Evidencia de {ident}"],
            "donde": f"Lugar de {ident}", "que_comprobar": f"Qué mirar en {ident}", **extra}


def _diagnostico(**cambios):
    datos = {
        "version": 1,
        "curso": {"id": 7, "nombre": "Aula de prueba", "instancia": "https://avac.example.edu/demo"},
        "fecha": "2026-12-17",
        "resultados": [
            _r("S1-10", "cumple"),
            _r("S1-02", "no_cumple", tipo="automatico", evidencia=[
                "0 de 5 elementos cumplen",
                *(f"Sin condición de finalización: «Elemento {i}» (Foro, sección {i})" for i in range(1, 6)),
            ]),
            _r("S1-03", "parcial", nivel="recomendado"),
            _r("S1-04", "parcial"),
            _r("S1-05", "no_verificable", evidencia=["No se pudo leer la página del curso", "otra línea"]),
            _r("S2-01", "no_aplica", area=2),
            _r("S2-02", "no_cumple", area=2),
            _r("S3-01", "no_cumple", area=3, nivel="recomendado"),
            {**_r("P-01", "no_cumple", area=None), "origen": "propio",
             "area_nombre": "Criterios propios del docente"},
        ],
        "desactivados": [{"id": "S4-07", "nombre": "Lección ramificada"}],
        "alineamiento": {
            "fuente_ra": "aula: Programa Analítico de la asignatura",
            "ra": [{"id": "RA1", "texto": "Analiza casos."}],
            "matriz": [{"ra": "RA1", "actividades": ["Tarea 1", "Foro 2"], "peso": "20 %"}],
            "actividades": [{"actividad": "Tarea 1", "unidad": "Unidad 1", "ra": "RA1", "alineada": "si",
                             "motivo": "Pide analizar un caso."},
                            {"actividad": "Foro 2", "unidad": "Unidad 2", "ra": "RA1", "alineada": "parcial",
                             "motivo": "No pide evidencia del logro."}],
            "problemas": ["RA2 sin actividad"],
        },
        "avisos": ["No se pudo leer el banco de preguntas"],
    }
    datos.update(cambios)
    return datos


def _md(datos):
    doc = informe.construir(informe.cargar(datos))
    return informe.a_markdown(doc)


def _seccion(md, titulo):
    inicio = md.index(f"## {titulo}")
    fin = md.find("\n## ", inicio + 1)
    return md[inicio:fin if fin >= 0 else None]


def test_secciones_en_orden():
    md = _md(_diagnostico())
    titulos = ["# Diagnóstico del diseño del aula", "## Resumen", "## Hallazgos prioritarios",
               "## Resultados por área", "## Alineamiento con los resultados de aprendizaje",
               "## Para revisar a mano", "## Privacidad"]
    posiciones = [md.index(t) for t in titulos]
    assert posiciones == sorted(posiciones)
    assert "Aula de prueba" in md and "2026-12-17" in md and "avac.example.edu/demo" in md
    assert "no se leyeron datos de estudiantes" in md


def test_resumen_cuenta_por_area_y_total():
    resumen = _seccion(_md(_diagnostico()), "Resumen")
    assert "| Diseño del aula | 1 | 2 | 1 | 1 | 0 | 5 |" in resumen
    assert "| Interacción y colaboración | 0 | 0 | 1 | 0 | 1 | 2 |" in resumen
    assert "| Criterios propios del docente | 0 | 0 | 1 | 0 | 0 | 1 |" in resumen
    assert "| **Total** | **1** | **2** | **4** | **1** | **1** | **9** |" in resumen
    assert "**Esenciales (7):** 1 cumple, 1 cumple parcialmente, 3 no cumplen, 1 por revisar a mano y 1 no aplica." \
        in resumen
    assert "Se incluye 1 criterio propio del docente." in resumen
    assert "No se usaron por decisión del docente: S4-07 (Lección ramificada)." in resumen


def test_orden_dentro_del_area_por_gravedad_nivel_e_id():
    area = _seccion(_md(_diagnostico()), "Resultados por área").split("### Diseño del aula")[1].split("###")[0]
    ids = [linea.split("**")[1] for linea in area.splitlines() if linea.startswith("| **")]
    assert ids == ["S1-02", "S1-04", "S1-03", "S1-05", "S1-10"]


def test_criterios_propios_en_tabla_aparte():
    resultados = _seccion(_md(_diagnostico()), "Resultados por área")
    propios = resultados.split("### Criterios propios del docente")[1]
    assert "**P-01**" in propios
    assert "**P-01**" not in resultados.split("### Criterios propios del docente")[0]
    assert "la lista completa de elementos está en diagnostico.json" in resultados


def test_evidencia_automatica_con_tres_ejemplos_y_resto():
    md = _md(_diagnostico())
    fila = next(linea for linea in md.splitlines() if linea.startswith("| **S1-02**"))
    assert ("0 de 5 elementos cumplen. Sin condición de finalización: «Elemento 1», «Elemento 2», «Elemento 3» "
            "y 2 más.") in fila
    assert "Elemento 4" not in fila


def test_evidencia_de_secciones_y_de_juicio_larga():
    texto = informe.evidencia_automatica([
        "0 de 2 secciones mencionan logro",
        "Sección 1 «Unidad 1»: el resumen no menciona logro",
        "Sección 2: el resumen no menciona logro",
    ])
    assert texto == "0 de 2 secciones mencionan logro. El resumen no menciona logro: «Unidad 1» y Sección 2."
    larga = informe.evidencia_corta({"tipo": "juicio", "evidencia": ["palabra " * 100]})
    assert len(larga) <= informe.MAX_JUICIO + 1 and larga.endswith("…")


def test_hallazgos_explicitos_con_donde():
    datos = _diagnostico(hallazgos=[{"texto": "Ningún elemento tiene finalización", "criterios": ["S1-02", "S2-02"]}])
    hallazgos = _seccion(_md(datos), "Hallazgos prioritarios")
    assert "1. Ningún elemento tiene finalización. (S1-02, S2-02)" in hallazgos
    assert "**Dónde se corrige:** Lugar de S1-02; Lugar de S2-02." in hallazgos
    assert "Criterios esenciales" not in hallazgos


def test_hallazgos_automaticos_esenciales_no_cumple_y_luego_parcial():
    hallazgos = _seccion(_md(_diagnostico()), "Hallazgos prioritarios")
    ids = [linea.split("**")[1].split(" · ")[0] for linea in hallazgos.splitlines() if linea[:1].isdigit()]
    # One per area first (S1-02, S2-02, P-01), then S1-04 (parcial); recomendados never appear.
    assert ids == ["S1-02", "S2-02", "P-01", "S1-04"]
    assert "**Dónde se corrige:** Lugar de S1-02." in hallazgos


def test_alineamiento_tablas_y_problemas():
    ali = _seccion(_md(_diagnostico()), "Alineamiento con los resultados de aprendizaje")
    assert "Documento publicado en el aula «Programa Analítico de la asignatura»" in ali
    assert "| **RA1** | Tarea 1; Foro 2 | 20 % |" in ali
    assert "| Tarea 1 | Unidad 1 | RA1 | ✅ Sí | Pide analizar un caso. |" in ali
    assert "🟡 Parcial" in ali and "- RA2 sin actividad." in ali


def test_alineamiento_ausente_o_sin_ra():
    assert "no incluye el alineamiento" in _md(_diagnostico(alineamiento={}))
    md = _md(_diagnostico(alineamiento={"fuente_ra": "sin RA", "ra": [], "problemas": []}))
    assert "No se encontraron resultados de aprendizaje" in md and "Sin RA" in md


def test_revisar_a_mano_con_casillas_y_avisos():
    revisar = _seccion(_md(_diagnostico()), "Para revisar a mano")
    assert ("- [ ] **S1-05 · Criterio S1-05** — Dónde: Lugar de S1-05. Qué mirar: Qué mirar en S1-05.") in revisar
    assert "Por qué no se pudo comprobar: No se pudo leer la página del curso." in revisar
    assert "otra línea" not in revisar
    assert "- No se pudo leer el banco de preguntas." in revisar


def test_escapa_markdown_y_html():
    datos = _diagnostico()
    datos["resultados"][0]["evidencia"] = ["a | b\nc <script>alert(1)</script>"]
    md = _md(datos)
    fila = next(linea for linea in md.splitlines() if linea.startswith("| **S1-10**"))
    assert "a \\| b c &lt;script>" in fila
    html = informe.a_html(informe.construir(informe.cargar(datos)))
    assert "<script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert 'class="insignia e-no_cumple"' in html
    assert "<link" not in html and "src=" not in html and "<script" not in html  # self-contained


def test_limpia_datos_personales():
    datos = _diagnostico()
    datos["resultados"][0]["evidencia"] = ["Escriba a docente@ups.edu.ec o al 0991234567"]
    datos["hallazgos"] = [{"texto": "Contacto: otra.persona@ups.edu.ec", "criterios": []}]
    md = _md(datos)
    assert "@ups.edu.ec" not in md and "0991234567" not in md
    assert "[correo oculto]" in md


def test_traduce_tipos_de_evidencias_antiguas():
    datos = _diagnostico()
    datos["resultados"][1]["evidencia"] = ["1 de 2 actividades calificables usan rubric o guide",
                                           "Método «simple» en lugar de rubric o guide: «Informe» (assign, sección 5)"]
    fila = next(linea for linea in _md(datos).splitlines() if linea.startswith("| **S1-02**"))
    assert "usan rúbrica o guía de evaluación" in fila
    assert "Usa calificación simple directa en lugar de rúbrica o guía de evaluación: «Informe»" in fila
    assert "assign" not in fila and "rubric " not in fila


def test_estados_escritos_de_otra_forma_se_aceptan():
    datos = _diagnostico()
    datos["resultados"][0]["estado"] = "No cumple"
    assert informe.cargar(datos)["resultados"][0]["estado"] == "no_cumple"


@pytest.mark.parametrize("datos, mensaje", [
    ([], "objeto JSON"),
    ({"curso": {}}, "falta «resultados»"),
    ({"curso": {}, "resultados": [{"id": "S1-01", "estado": "excelente"}]}, "estado no válido"),
    ({"curso": {}, "resultados": [{"estado": "cumple"}]}, "le falta «id»"),
])
def test_formato_invalido(datos, mensaje):
    with pytest.raises(ErrorUsuario, match=mensaje):
        informe.cargar(datos)


def test_cli_escribe_md_y_html(tmp_path, capsys):
    guardar_json(tmp_path / "diagnostico.json", _diagnostico())
    assert main(["informe", str(tmp_path)]) == 0
    salida = capsys.readouterr().out
    for nombre in ("diagnostico.md", "diagnostico.html"):
        assert (tmp_path / nombre).is_file() and nombre in salida
    assert not (tmp_path / "diagnostico.pdf").exists()
    assert (tmp_path / "diagnostico.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")



def test_cli_sin_archivo_o_json_invalido(tmp_path, capsys):
    assert main(["informe", str(tmp_path)]) == 2
    assert "No existe" in capsys.readouterr().err
    (tmp_path / "diagnostico.json").write_text("{no es json", encoding="utf-8")
    assert main(["informe", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "no es un JSON válido" in err and "Traceback" not in err
    guardar_json(tmp_path / "diagnostico.json", {"curso": {}})
    assert main(["informe", str(tmp_path)]) == 2
    assert "falta «resultados»" in capsys.readouterr().err


def test_primitivas_usan_nombres_del_avac():
    aula = {"secciones": [{"numero": 1, "visible": True, "modulos": [
        {"cmid": 1, "tipo": "assign", "nombre": "Informe", "visible": True,
         "calificacion": {"maxima": 10, "metodo": "simple"}, "finalizacion": {"modo": 0}},
        {"cmid": 2, "tipo": "forum", "nombre": "Debate", "visible": True, "finalizacion": {"modo": 0}},
    ]}]}
    metodo = calificables_con_metodo(aula, metodos=["rubric", "guide"], tipos=["assign"])
    assert metodo.resumen == "0 de 1 actividades calificables usan rúbrica o guía de evaluación"
    assert metodo.evidencia == ["Usa calificación simple directa en lugar de rúbrica o guía de evaluación: "
                                "«Informe» (Tarea, sección 1)"]
    fin = modulos_con_finalizacion(aula)
    assert "Sin condición de finalización: «Debate» (Foro, sección 1)" in fin.evidencia
    taller = existe_modulo(aula, tipos=["workshop"])
    assert taller.resumen == "Elementos de tipo Taller en el aula: 0"
    assert taller.evidencia == ["Se esperaba al menos 1 (Taller) y hay 0"]
    texto = " ".join(metodo.evidencia + fin.evidencia + taller.evidencia)
    assert "workshop" not in texto and "assign" not in texto and "forum" not in texto
