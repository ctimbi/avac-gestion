from avac_diag.ra import extraer_desde_archivo, extraer_ra

PLAN = """UNIVERSIDAD DE EJEMPLO
PROGRAMA ANALÍTICO
Docente: correo docente.demo@example.edu
OBJETIVO GENERAL
Formar profesionales.
RESULTADOS DE APRENDIZAJE
RA1: Analiza casos de gestión académica con criterios
de calidad.
RA2. Aplica herramientas del AVAC.
RA 3 - Diseña actividades de evaluación.
CONTENIDOS
Unidad 1: Introducción
"""


def test_extrae_ra():
    d = extraer_ra(PLAN)
    assert d["seccion_encontrada"] is True
    assert [r["id"] for r in d["ra"]] == ["RA1", "RA2", "RA3"]
    assert d["ra"][0]["texto"] == "Analiza casos de gestión académica con criterios de calidad."
    assert "Unidad 1" not in d["texto"]


def test_lista_numerada_en_markdown():
    d = extraer_ra("# Plan\n## Resultados de aprendizaje\n1. Analizar casos.\n2. Crear un proyecto.\n"
                   "## Evaluación\nTexto")
    assert [r["texto"] for r in d["ra"]] == ["Analizar casos.", "Crear un proyecto."]


def test_sin_seccion_devuelve_texto_completo():
    d = extraer_ra("Un documento sin la sección buscada.")
    assert d == {"seccion_encontrada": False, "ra": [], "texto": "Un documento sin la sección buscada."}


def test_desde_archivo_limpia_datos(tmp_path):
    ruta = tmp_path / "plan.txt"
    ruta.write_text(PLAN.replace("Formar", "CI 0102030405. Formar"), encoding="utf-8")
    d = extraer_desde_archivo(ruta)
    assert d["fuente"] == "plan.txt"
    assert len(d["ra"]) == 3


def test_pdf(tmp_path):
    from fpdf_min import pdf_con_texto

    ruta = tmp_path / "plan.pdf"
    ruta.write_bytes(pdf_con_texto(["Resultados de aprendizaje", "RA1: Analiza casos.", "RA2: Aplica normas.",
                                    "CONTENIDOS"]))
    d = extraer_desde_archivo(ruta)
    assert [r["id"] for r in d["ra"]] == ["RA1", "RA2"]


UPS = """2. Descripción de la Asignatura
En esta asignatura se estudian los sistemas distribuidos.
Página 1 de 4
3. Resultados de Aprendizaje
• • RA1. - Identifica las características de los sistemas
distribuidos.
• • RA2. Diseña aplicaciones distribuidas
13-nov-2026 09:24:20
Página 1 de 4
público
4. Contenidos
Unidades Contenidos de la Unidad Resultados de Aprendizaje de la Horas
UNIDAD 1 - • RA1. Identifica las características 10 15 5
"""


def test_formato_del_programa_analitico_ups():
    d = extraer_ra(UPS)
    assert d["ra"] == [
        {"id": "RA1", "texto": "Identifica las características de los sistemas distribuidos."},
        {"id": "RA2", "texto": "Diseña aplicaciones distribuidas"},
    ]
    assert "Contenidos" not in d["texto"] and "Página" not in d["texto"]


def test_vinetas_sin_identificador():
    d = extraer_ra("3. Resultados de Aprendizaje\n• Conoce técnicas.\n• Diseña aplicaciones.\n4. Contenidos\nUNIDAD 1")
    assert d["ra"] == [{"id": "RA1", "texto": "Conoce técnicas."}, {"id": "RA2", "texto": "Diseña aplicaciones."}]
