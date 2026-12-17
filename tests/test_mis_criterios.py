import json
import os
import stat

import pytest

from avac_diag.cli import main
from avac_diag.config import ErrorUsuario, home, ruta_mis_criterios
from avac_diag.evaluate import evaluar
from avac_diag.mis_criterios import (
    DONDES,
    ETIQUETA_PROPIOS,
    MAX_BYTES,
    MAX_CRITERIOS,
    cargar,
    leer_texto,
    plantilla,
    resolver_donde,
)
from conftest import FIX, guardar_json

VALIDO = """# Mis criterios

Texto de introducción que no se lee.

## Cada unidad tiene un video de bienvenida
- Nivel: esencial
- Dónde: Secciones
- Qué comprobar: al inicio de cada unidad hay un video corto del docente
- Pregunta: ¿Cada unidad empieza con un video de bienvenida?

## Tareas con ejemplo resuelto
- Dónde: Tareas
- Qué comprobar: cada tarea trae un ejemplo
- Pregunta: ¿Cada Tarea incluye un ejemplo
  de lo que se espera?

## No usar
- E-01
- J-02 (no aplica a mi curso)
"""


def test_archivo_valido():
    m = leer_texto(VALIDO)
    assert [c["id"] for c in m.criterios] == ["P-01", "P-02"]
    p1, p2 = m.criterios
    assert p1["nombre"] == "Cada unidad tiene un video de bienvenida"
    assert p1["nivel"] == "esencial" and p1["tipo"] == "juicio" and p1["origen"] == "propio"
    assert p1["sesion"] is None and p1["sesion_nombre"] == ETIQUETA_PROPIOS
    assert p1["donde"] == "Secciones" and p1["extracto"] == DONDES["Secciones"]
    assert p2["nivel"] == "recomendado"  # default
    assert p2["pregunta"] == "¿Cada Tarea incluye un ejemplo de lo que se espera?"  # continuation line
    assert m.no_usar == [("E-01", 18), ("J-02", 19)]


def test_variantes_de_campos_tildes_y_mayusculas():
    texto = (
        "## Mi criterio\n"
        "* NIVEL : Recomendado\n"
        "- donde: configuracion del curso\n"
        "- Que Comprobar: algo\n"
        "- pregunta:¿algo?\n"
        "\n## otro ##\n"
        "- Dónde: tarea y FOROS\n"
        "- Qué comprobar :  x\n"
        "- Pregunta: ¿x?\n"
        "\n### no usar\n"
        "- s2-05, S4-07\n"
    )
    m = leer_texto(texto)
    assert m.criterios[0]["donde"] == "Configuración del curso"
    assert m.criterios[0]["pregunta"] == "¿algo?"
    assert m.criterios[1]["nombre"] == "otro"
    assert m.criterios[1]["donde"] == "Tareas, Foros"
    assert set(DONDES["Tareas"]) | set(DONDES["Foros"]) == set(m.criterios[1]["extracto"])
    assert [i for i, _ in m.no_usar] == ["S2-05", "S4-07"]


def test_todas_las_partes_del_aula_se_resuelven():
    for nombre in DONDES:
        assert resolver_donde(nombre.upper()) == [nombre]
    assert resolver_donde("Lección") == ["Lecciones"]
    assert resolver_donde("todo el aula") == ["Toda el aula"]
    assert resolver_donde("La cafetería") is None
    assert resolver_donde("Tareas y cafetería") is None


def _error(texto: str) -> str:
    with pytest.raises(ErrorUsuario) as e:
        leer_texto(texto)
    return str(e.value)


def test_campos_faltantes_con_numero_de_linea():
    msg = _error("# T\n\n## Sin pregunta\n- Dónde: Tareas\n- Qué comprobar: algo\n")
    assert "Revise mis-criterios.md" in msg
    assert "Línea 3: al criterio «Sin pregunta» le falta la Pregunta." in msg
    msg = _error("## A\n- Pregunta: ¿?\n")
    assert "Línea 1" in msg and "«Dónde»" in msg and "«Qué comprobar»" in msg


def test_donde_desconocido_nivel_y_campo_invalidos():
    base = "## A\n- Dónde: {d}\n- Qué comprobar: x\n- Pregunta: ¿x?\n"
    msg = _error(base.format(d="Cafetería"))
    assert "Línea 2: «Cafetería» no es una parte del aula" in msg and "Libro de calificaciones" in msg
    msg = _error("## A\n- Nivel: urgente\n- Dónde: Foros\n- Qué comprobar: x\n- Pregunta: ¿x?\n")
    assert "Línea 2: el nivel «urgente» no es válido" in msg
    msg = _error("## A\n- Color: rojo\n")
    assert "Línea 2: el campo «Color» no se reconoce" in msg
    msg = _error("## A\n- Pregunta sin dos puntos\n")
    assert "Línea 2: falta «:»" in msg
    msg = _error("## A\nTexto suelto\n")
    assert "Línea 2: escriba los datos del criterio «A» como «- Campo: valor»" in msg
    msg = _error("## A\n- Pregunta: ¿x?\n- Pregunta: ¿y?\n")
    assert "Línea 3: el campo «Pregunta» aparece dos veces" in msg


def test_no_usar_sin_codigo_es_error():
    assert "Línea 2: en «No usar» escriba el código" in _error("## No usar\n- el foro de dudas\n")


def test_comentarios_y_citas_se_ignoran_sin_mover_las_lineas():
    texto = "<!-- un\ncomentario -->\n> ## No es un criterio\n## A\n- Dónde: Foros\n- Qué comprobar: x\n"
    assert "Línea 4: al criterio «A» le falta la Pregunta." in _error(texto)


def test_limites(tmp_path):
    grande = tmp_path / "grande.md"
    grande.write_bytes(b"#" * (MAX_BYTES + 1))
    with pytest.raises(ErrorUsuario, match="demasiado grande"):
        cargar(grande)
    uno = "## C{n}\n- Dónde: Foros\n- Qué comprobar: x\n- Pregunta: ¿x?\n"
    assert len(leer_texto("".join(uno.format(n=i) for i in range(MAX_CRITERIOS))).criterios) == MAX_CRITERIOS
    msg = _error("".join(uno.format(n=i) for i in range(MAX_CRITERIOS + 3)))
    assert msg.count(f"más de {MAX_CRITERIOS} criterios") == 1
    assert "demasiado largo" in _error("## A\n- Dónde: Foros\n- Qué comprobar: x\n- Pregunta: " + "x" * 3000 + "\n")


def test_bom_y_codificacion(tmp_path):
    con_bom = tmp_path / "bom.md"
    con_bom.write_bytes("﻿## Á\n- Dónde: Foros\n- Qué comprobar: x\n- Pregunta: ¿x?\n".encode())
    assert cargar(con_bom).criterios[0]["nombre"] == "Á"
    latin = tmp_path / "latin.md"
    latin.write_bytes("## Lección\n".encode("latin-1"))
    with pytest.raises(ErrorUsuario, match="UTF-8"):
        cargar(latin)


def test_plantilla_se_lee_sin_errores():
    m = leer_texto(plantilla())
    assert m.criterios == [] and m.no_usar == []


def test_ejemplo_de_la_plantilla_es_un_criterio_valido():
    lineas = plantilla().splitlines()
    inicio = next(i for i, linea in enumerate(lineas) if linea.startswith("> ## "))
    ejemplo = []
    for linea in lineas[inicio:]:
        if not linea.startswith("> ") or not linea[2:].strip():
            break
        ejemplo.append(linea[2:])
    m = leer_texto("\n".join(ejemplo))
    assert len(m.criterios) == 1 and m.criterios[0]["id"] == "P-01"
    for nombre in DONDES:
        assert nombre in plantilla()


# ---------------------------------------------------------------- evaluar


def test_evaluar_con_criterios_propios(aula, criterios_ejemplo):
    m = leer_texto(VALIDO + "- X-99\n")
    ev = evaluar(aula, criterios_ejemplo, None, m)
    ids_res = {r["id"] for r in ev["resultados"]}
    ids_pend = {p["id"] for p in ev["pendientes_juicio"]}
    assert "E-01" not in ids_res and "J-02" not in ids_pend
    assert {"P-01", "P-02"} <= ids_pend
    p1 = next(p for p in ev["pendientes_juicio"] if p["id"] == "P-01")
    assert p1["origen"] == "propio" and p1["sesion_nombre"] == ETIQUETA_PROPIOS
    assert "secciones" in p1["extracto"]
    assert all(r["origen"] == "curso" for r in ev["resultados"])
    assert ev["desactivados"] == [{"id": "E-01", "nombre": next(c["nombre"] for c in criterios_ejemplo["criterios"]
                                                                 if c["id"] == "E-01")},
                                  {"id": "J-02", "nombre": next(c["nombre"] for c in criterios_ejemplo["criterios"]
                                                                 if c["id"] == "J-02")}]
    assert ev["criterios_propios"] == {"archivo": "mis-criterios.md", "cantidad": 2}
    assert any("«X-99»" in a and "línea 20" in a for a in ev["avisos"])
    sin = evaluar(aula, criterios_ejemplo)
    assert sum(sin["resumen"][e] for e in ("cumple", "parcial", "no_cumple", "no_aplica", "no_verificable")) - 1 == \
        sum(ev["resumen"][e] for e in ("cumple", "parcial", "no_cumple", "no_aplica", "no_verificable"))
    assert ev["resumen"]["pendientes_juicio"] == sin["resumen"]["pendientes_juicio"] - 1 + 2
    assert "E-01" not in ev["resumen"]["esenciales_pendientes"]
    assert sin["criterios_propios"] is None and sin["desactivados"] == []


def test_evaluar_cli_escribe_extractos_propios(tmp_path, aula, capsys):
    guardar_json(tmp_path / "aula.json", aula)
    mis = tmp_path / "mis.md"
    mis.write_text(VALIDO, encoding="utf-8")
    assert main(["evaluar", str(tmp_path), "--criterios", str(FIX / "criterios_ejemplo.yaml"),
                 "--mis-criterios", str(mis)]) == 0
    ev = json.loads((tmp_path / "evaluacion.json").read_text(encoding="utf-8"))
    p = {x["id"]: x for x in ev["pendientes_juicio"]}
    assert p["P-01"]["extracto_archivo"] == "juicio/P-01.json"
    extracto = json.loads((tmp_path / "juicio" / "P-02.json").read_text(encoding="utf-8"))
    assert {m["tipo"] for m in extracto["modulos"]} == {"assign"}
    assert not (tmp_path / "juicio" / "J-02.json").exists()
    assert "E-01" not in {r["id"] for r in ev["resultados"]}
    salida = capsys.readouterr().out
    assert "Criterios propios del docente: 2 (de " in salida and "desactivados: 2 (E-01, J-02)." in salida


def test_evaluar_cli_error_en_mis_criterios(tmp_path, aula, capsys):
    guardar_json(tmp_path / "aula.json", aula)
    mis = tmp_path / "mis.md"
    mis.write_text("## A\n- Dónde: Foros\n", encoding="utf-8")
    assert main(["evaluar", str(tmp_path), "--mis-criterios", str(mis)]) == 2
    err = capsys.readouterr().err
    assert "Línea 1: al criterio «A» le falta la Pregunta." in err and "Traceback" not in err
    assert not (tmp_path / "evaluacion.json").exists()


# ---------------------------------------------------------------- lookup


def test_busqueda_de_mis_criterios(tmp_path, monkeypatch):
    assert ruta_mis_criterios() is None
    en_home = home() / "mis-criterios.md"
    en_home.parent.mkdir(parents=True, exist_ok=True)
    en_home.write_text("", encoding="utf-8")
    assert ruta_mis_criterios() == en_home
    por_env = tmp_path / "env.md"
    por_env.write_text("", encoding="utf-8")
    monkeypatch.setenv("AVAC_DIAG_MIS_CRITERIOS", str(por_env))
    assert ruta_mis_criterios() == por_env
    explicita = tmp_path / "explicita.md"
    explicita.write_text("", encoding="utf-8")
    assert ruta_mis_criterios(str(explicita)) == explicita
    with pytest.raises(ErrorUsuario, match="No existe"):
        ruta_mis_criterios(str(tmp_path / "no.md"))
    monkeypatch.setenv("AVAC_DIAG_MIS_CRITERIOS", str(tmp_path / "no.md"))
    with pytest.raises(ErrorUsuario, match="AVAC_DIAG_MIS_CRITERIOS"):
        ruta_mis_criterios()


def test_evaluar_usa_el_de_home_y_sin_mis_criterios_lo_omite(tmp_path, aula, capsys):
    guardar_json(tmp_path / "aula.json", aula)
    criterios = str(FIX / "criterios_ejemplo.yaml")
    (home() / "mis-criterios.md").parent.mkdir(parents=True, exist_ok=True)
    (home() / "mis-criterios.md").write_text(VALIDO, encoding="utf-8")
    assert main(["evaluar", str(tmp_path), "--criterios", criterios]) == 0
    ev = json.loads((tmp_path / "evaluacion.json").read_text(encoding="utf-8"))
    assert ev["criterios_propios"]["cantidad"] == 2
    assert "Criterios propios del docente: 2" in capsys.readouterr().out
    assert main(["evaluar", str(tmp_path), "--criterios", criterios, "--sin-mis-criterios"]) == 0
    ev = json.loads((tmp_path / "evaluacion.json").read_text(encoding="utf-8"))
    assert ev["criterios_propios"] is None and ev["desactivados"] == []
    assert "Criterios propios" not in capsys.readouterr().out


def test_verificar_revisa_mis_criterios(capsys):
    from avac_diag.verify import _verificar_mis_criterios

    assert _verificar_mis_criterios() is True  # no file: nothing to check
    destino = home() / "mis-criterios.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("## A\n- Dónde: Foros\n", encoding="utf-8")
    assert _verificar_mis_criterios() is False
    assert "le falta la Pregunta" in capsys.readouterr().out
    destino.write_text(plantilla(), encoding="utf-8")
    assert _verificar_mis_criterios() is True


# ---------------------------------------------------------------- plantilla-criterios


def test_plantilla_en_home_sin_sobrescribir(capsys):
    destino = home() / "mis-criterios.md"
    assert main(["plantilla-criterios"]) == 0
    assert destino.read_text(encoding="utf-8") == plantilla()
    if os.name == "posix":
        assert stat.S_IMODE(destino.stat().st_mode) == 0o600
    assert "la usa automáticamente" in capsys.readouterr().out
    destino.write_text("mío", encoding="utf-8")
    assert main(["plantilla-criterios"]) == 2
    assert "--forzar" in capsys.readouterr().err
    assert destino.read_text(encoding="utf-8") == "mío"
    assert main(["plantilla-criterios", "--forzar"]) == 0
    assert destino.read_text(encoding="utf-8") == plantilla()
    assert cargar(destino).criterios == []


def test_plantilla_en_otra_ruta(tmp_path, capsys):
    assert main(["plantilla-criterios", str(tmp_path)]) == 0
    assert (tmp_path / "mis-criterios.md").is_file()
    assert "--mis-criterios" in capsys.readouterr().out
    otra = tmp_path / "otra.md"
    assert main(["plantilla-criterios", str(otra)]) == 0
    assert leer_texto(otra.read_text(encoding="utf-8")).criterios == []
