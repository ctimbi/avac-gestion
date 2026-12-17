import json
from pathlib import Path

import pytest

from avac_diag import primitives as P
from avac_diag.evaluate import (
    ESTADOS,
    cargar_criterios,
    construir_extracto,
    estado_desde_medicion,
    estado_desde_ratio,
    evaluar,
)

REPO = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("ratio,esperado", [
    (None, "no_aplica"), (1.0, "cumple"), (0.99, "parcial"), (0.5, "parcial"), (0.49, "no_cumple"), (0, "no_cumple"),
])
def test_umbrales_por_defecto(ratio, esperado):
    assert estado_desde_ratio(ratio) == esperado


def test_umbrales_personalizados():
    assert estado_desde_ratio(0.6, 0.6, 0.3) == "cumple"
    assert estado_desde_ratio(0.3, 0.6, 0.3) == "parcial"


def test_todas_las_primitivas_registradas():
    esperadas = {
        "secciones_con_resumen", "resumen_contiene", "modulos_con_finalizacion", "modulos_con_descripcion",
        "descripcion_contiene", "calificables_con_metodo", "existe_modulo", "modulos_con_restriccion",
        "cuestionarios_con_retroalimentacion", "banco_con_categorias", "libro_con_categorias",
        "curso_finalizacion_habilitada", "secciones_visibles_con_contenido",
    }
    assert esperadas <= set(P.PRIMITIVAS)


def test_ejemplo_completo(aula, criterios_ejemplo):
    ev = evaluar(aula, criterios_ejemplo)
    r = {x["id"]: x for x in ev["resultados"]}
    assert r["E-01"]["estado"] == "cumple"
    assert r["E-02"]["estado"] == "parcial"           # Unidad 1 yes, Unidad 2 no (Unidad 3 hidden)
    assert any("Unidad 2" in e for e in r["E-02"]["evidencia"])
    assert r["E-03"]["estado"] == "parcial"
    assert r["E-04"]["estado"] == "cumple" or r["E-04"]["ratio"] == 0.75  # page has no completion
    assert r["E-04"]["ratio"] == 0.75
    assert any("Guía del curso" in e for e in r["E-04"]["evidencia"])
    assert r["E-06"]["ratio"] == 0.5                  # page + assign have «para qué» (accent-insensitive)
    assert r["E-07"]["estado"] == "parcial"           # assign rubric, forum simple
    assert r["E-08"]["estado"] == "no_cumple"
    assert r["E-09"]["estado"] == "parcial"           # 1 of 3 restricted, thresholds 0.6/0.3
    assert r["E-10"]["estado"] == "cumple"
    assert r["E-11"]["estado"] == "cumple"            # Unidad 1 and Unidad 2 have questions
    assert r["E-12"]["estado"] == "cumple"
    assert r["E-13"]["estado"] == "cumple"            # hidden Unidad 3 does not count
    for x in ev["resultados"]:
        assert x["estado"] in ESTADOS
        assert isinstance(x["evidencia"], list)
        assert {"donde", "que_comprobar", "area_nombre"} <= set(x)
    assert r["E-01"]["area_nombre"] == "Diseño del aula"
    assert ev["avisos"] == []


def test_pendientes_de_juicio(aula, criterios_ejemplo):
    ev = evaluar(aula, criterios_ejemplo)
    p = {x["id"]: x for x in ev["pendientes_juicio"]}
    j1 = p["J-01"]
    assert j1["pregunta"].startswith("¿Los logros")
    assert set(j1["extracto"]) == {"secciones"}
    assert all(set(f) <= {"numero", "nombre", "resumen_texto"} for f in j1["extracto"]["secciones"])
    j2 = p["J-02"]
    assert j2["extracto"]["curso"]["nombre"] == "Curso de ejemplo"
    assert [m["cmid"] for m in j2["extracto"]["modulos"]] == [1003]  # only modules with a rubric
    assert j2["extracto"]["actividad_curso"][0]["vistas"] == 12


def test_reglas_y_alineamiento(aula, criterios_ejemplo):
    ra = {"ra": [{"id": "RA1", "texto": "Analiza casos."}], "fuente": "plan.pdf"}
    ev = evaluar(aula, criterios_ejemplo, ra)
    assert ev["reglas_redaccion"] == ["«Un estudiante», nunca «su estudiante»."]
    al = ev["alineamiento"]
    assert al["ra"] == ["RA1 Analiza casos."]
    assert al["descripcion"].startswith("Cada RA")
    assert {a["cmid"] for a in al["actividades_calificables"]} == {1003, 1004, 1005}


def test_primitiva_desconocida_y_parametros_invalidos(aula):
    crit = {"criterios": [
        {"id": "X", "tipo": "automatico", "verificacion": {"primitiva": "no_existe"}},
        {"id": "Y", "tipo": "automatico", "verificacion": {"primitiva": "existe_modulo", "params": {"foo": 1}}},
    ]}
    ev = evaluar(aula, crit)
    assert [r["estado"] for r in ev["resultados"]] == ["no_aplica", "no_aplica"]
    assert len(ev["avisos"]) == 2


def test_extracto_vacio_sin_modulos():
    assert construir_extracto(["modulos.rubrica"], {"secciones": []}) == {"modulos": []}


@pytest.mark.skipif(not (REPO / "criterios" / "criterios.yaml").is_file(), reason="criterios.yaml no disponible")
def test_criterios_reales(aula):
    crit = cargar_criterios(REPO / "criterios" / "criterios.yaml")
    ev = evaluar(aula, crit)
    assert ev["avisos"] == [], ev["avisos"]
    auto = [c for c in crit["criterios"] if c["tipo"] == "automatico"]
    juicio = [c for c in crit["criterios"] if c["tipo"] == "juicio"]
    assert len(ev["resultados"]) == len(auto)
    assert len(ev["pendientes_juicio"]) == len(juicio)
    for x in ev["resultados"] + ev["pendientes_juicio"]:
        assert x["area_nombre"], x["id"]
        assert x["donde"] and x["que_comprobar"]
    assert ev["reglas_redaccion"] == crit["reglas_redaccion"]
    assert ev["alineamiento"]["referencia"] == crit["alineamiento"]["referencia"]
    json.dumps(ev)


def test_extracto_filtrado_por_tipo(aula):
    ex = construir_extracto(["modulos[forum].ajustes", "modulos.nombre"], aula)
    assert [m["cmid"] for m in ex["modulos"]] == [1004]
    assert ex["modulos"][0]["ajustes"]["type"] == "general"
    solo = construir_extracto(["modulos[quiz,assign].nombre"], aula)
    assert [m["cmid"] for m in solo["modulos"]] == [1003, 1005]


def test_sin_datos_es_no_verificable():
    sin_banco = P.Medicion(0, 0, ["No se pudo leer el banco"], None, sin_datos=True)
    assert estado_desde_medicion(sin_banco) == "no_verificable"
    assert estado_desde_medicion(P.Medicion(0, 0, [], None)) == "no_aplica"
    assert estado_desde_medicion(P.Medicion(2, 1, [], None, sin_datos=True)) == "parcial"  # data was partly read


def test_ajustes_sin_leer_de_todos_los_modulos_es_no_verificable():
    aula = {"secciones": [{"numero": 1, "visible": True, "modulos": [
        {"cmid": 1, "tipo": "assign", "nombre": "T1", "visible": True, "finalizacion": None},
        {"cmid": 2, "tipo": "assign", "nombre": "T2", "visible": True, "finalizacion": None}]}]}
    med = P.modulos_con_finalizacion(aula)
    assert med.ratio is None and med.sin_datos
    aula["secciones"][0]["modulos"][1]["finalizacion"] = {"modo": 2, "condiciones": ["submit"]}
    med = P.modulos_con_finalizacion(aula)
    assert med.ratio == 1.0 and not med.sin_datos
    assert any("No se pudieron leer los ajustes de 1" in e for e in med.evidencia)


def test_resumen_cuenta_no_verificables():
    crit = {"criterios": [
        {"id": "L", "tipo": "automatico", "nivel": "esencial", "verificacion": {"primitiva": "libro_con_categorias"}},
        {"id": "B", "tipo": "automatico", "verificacion": {"primitiva": "banco_con_categorias"}},
    ]}
    ev = evaluar({"secciones": [], "libro": None, "banco": None}, crit)
    assert [r["estado"] for r in ev["resultados"]] == ["no_verificable", "no_verificable"]
    assert ev["resultados"][0]["evidencia"] == ["No se pudo leer la configuración del libro de calificaciones"]
    assert ev["resumen"]["no_verificable"] == 2 and ev["resumen"]["no_aplica"] == 0
    assert ev["resumen"]["esenciales_pendientes"] == []


def test_clave_sesiones_antigua_se_acepta_como_areas(aula):
    crit = {"sesiones": {1: "Diseño del aula"},
            "criterios": [{"id": "X-01", "nombre": "Finalización", "sesion": 1, "nivel": "esencial",
                           "tipo": "automatico", "verificacion": {"primitiva": "curso_finalizacion_habilitada"}}]}
    r = evaluar(aula, crit)["resultados"][0]
    assert r["area"] == 1 and r["area_nombre"] == "Diseño del aula" and r["origen"] == "base"
    assert "sesion" not in r and "sesion_nombre" not in r
