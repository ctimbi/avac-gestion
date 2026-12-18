"""Judgment extracts fit an AI context; the alignment extract has what it needs."""

from avac_diag.evaluate import PRESUPUESTO_EXTRACTO, _tamano, extracto_alineamiento, recortar


def test_extracto_pequeno_no_se_toca():
    extracto = {"modulos": [{"cmid": 1, "descripcion_texto": "corto"}]}
    assert recortar(extracto) == extracto


def test_extracto_grande_se_recorta_y_se_marca():
    largo = "x" * 9000
    extracto = {"modulos": [{"cmid": i, "descripcion_texto": largo} for i in range(5)]}
    corto = recortar(extracto)
    assert "_recortado" in corto
    assert _tamano(corto) <= PRESUPUESTO_EXTRACTO
    texto = corto["modulos"][0]["descripcion_texto"]
    assert "recortado" in texto and "aula.json" in texto
    assert corto["modulos"][0]["cmid"] == 0  # identifiers are kept


def test_extracto_de_alineamiento():
    aula = {"secciones": [{"numero": 5, "nombre": "Prácticas", "modulos": [
        {"cmid": 7, "tipo": "assign", "nombre": "Práctica sockets", "visible": True,
         "descripcion_texto": "Implemente un chat con sockets.",
         "calificacion": {"maxima": 5, "metodo": "simple", "categoria": "Primer Interciclo"}},
        {"cmid": 8, "tipo": "resource", "nombre": "Diapositivas", "visible": True},
    ]}]}
    ra = {"ra": [{"id": "RA3", "texto": "Experimenta con esquemas de comunicación."}],
          "unidades": [{"unidad": "UNIDAD 2", "ra": "RA3", "logro": "Aplica tipos de comunicación.",
                        "contenidos": ["2.2 Comunicación con sockets"]}]}
    datos = extracto_alineamiento(aula, ra)
    assert datos["unidades"][0]["ra"] == "RA3"
    [actividad] = datos["actividades"]
    assert actividad["nombre"] == "Práctica sockets"
    assert actividad["seccion_nombre"] == "Prácticas"
    assert actividad["consigna"] == "Implemente un chat con sockets."
