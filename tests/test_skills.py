"""instalar-skills / desinstalar-skills: copy into the personal skills folders, only touch what this tool created."""

import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from avac_diag import skills
from avac_diag.cli import main

REPO = Path(__file__).resolve().parents[1]
CLAUDE = (".claude", "skills")
CODEX = (".agents", "skills")


@pytest.fixture
def hogar(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("USERPROFILE", str(casa))
    monkeypatch.setattr(skills.shutil, "which", lambda _cmd: None)  # no agent CLI on PATH
    return casa


def _archivos(raiz: Path) -> set[str]:
    return {str(p.relative_to(raiz)) for p in raiz.rglob("*")}


def test_instala_en_los_agentes_detectados(hogar, capsys):
    (hogar / ".claude").mkdir()
    assert main(["instalar-skills"]) == 0
    for nombre in skills.SKILLS:
        destino = hogar.joinpath(*CLAUDE, nombre)
        assert (destino / "SKILL.md").read_text(encoding="utf-8") == (REPO / "skills" / nombre / "SKILL.md").read_text(
            encoding="utf-8")
        assert (destino / skills.MARCA).is_file()
    assert not hogar.joinpath(*CODEX).exists()
    salida = capsys.readouterr().out
    assert "instalada" in salida and "vuelva a abrirla" in salida


def test_sin_agentes_detectados_instala_para_los_dos(hogar, capsys):
    assert main(["instalar-skills"]) == 0
    for partes in (CLAUDE, CODEX):
        assert all((hogar.joinpath(*partes, n) / "SKILL.md").is_file() for n in skills.SKILLS)
    assert "No se detectó" in capsys.readouterr().out


def test_opciones_explicitas(hogar):
    (hogar / ".claude").mkdir()
    assert main(["instalar-skills", "--codex"]) == 0
    assert hogar.joinpath(*CODEX, "diagnosticar-aula", "SKILL.md").is_file()
    assert not hogar.joinpath(*CLAUDE).exists()
    assert main(["instalar-skills", "--todas"]) == 0
    assert hogar.joinpath(*CLAUDE, "recomendar-mejoras", "SKILL.md").is_file()


def test_no_toca_nada_fuera_de_las_carpetas_de_skills(hogar):
    (hogar / ".claude").mkdir()
    (hogar / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    otra = hogar.joinpath(*CLAUDE, "otra-skill")
    otra.mkdir(parents=True)
    (otra / "SKILL.md").write_text("---\nname: otra-skill\n---\n", encoding="utf-8")
    antes = _archivos(hogar)
    assert main(["instalar-skills", "--todas"]) == 0
    nuevos = _archivos(hogar) - antes
    permitidos = {str(Path(*p)) for p in (CLAUDE, CODEX, (".agents",))}
    for n in nuevos:
        assert n in permitidos or any(n.startswith(str(Path(*p, s))) for p in (CLAUDE, CODEX) for s in skills.SKILLS), n
    assert (otra / "SKILL.md").is_file() and (hogar / ".claude" / "settings.json").is_file()
    assert main(["desinstalar-skills"]) == 0
    assert _archivos(hogar) - antes <= permitidos


def test_actualiza_la_suya_y_respeta_la_ajena(hogar, capsys):
    (hogar / ".claude").mkdir()
    main(["instalar-skills"])
    nuestra = hogar.joinpath(*CLAUDE, "diagnosticar-aula")
    (nuestra / "SKILL.md").write_text("vieja", encoding="utf-8")
    (nuestra / "sobrante.txt").write_text("x", encoding="utf-8")
    ajena = hogar.joinpath(*CLAUDE, "recomendar-mejoras")
    shutil.rmtree(ajena)
    ajena.mkdir()
    (ajena / "SKILL.md").write_text("del docente", encoding="utf-8")
    capsys.readouterr()

    assert main(["instalar-skills"]) == 0
    assert (nuestra / "SKILL.md").read_text(encoding="utf-8") != "vieja"
    assert not (nuestra / "sobrante.txt").exists()
    assert (ajena / "SKILL.md").read_text(encoding="utf-8") == "del docente"
    salida = capsys.readouterr().out
    assert "actualizada" in salida and "--forzar" in salida

    assert main(["desinstalar-skills"]) == 0
    assert not nuestra.exists()
    assert (ajena / "SKILL.md").read_text(encoding="utf-8") == "del docente"


def test_forzar_reemplaza_la_ajena(hogar):
    ajena = hogar.joinpath(*CLAUDE, "diagnosticar-aula")
    ajena.mkdir(parents=True)
    (ajena / "SKILL.md").write_text("del docente", encoding="utf-8")
    assert main(["instalar-skills", "--claude"]) == 0  # the other skill was installed
    assert (ajena / "SKILL.md").read_text(encoding="utf-8") == "del docente"
    assert main(["instalar-skills", "--claude", "--forzar"]) == 0
    assert (ajena / skills.MARCA).is_file()


def test_solo_ajenas_termina_con_codigo_1(hogar):
    for n in skills.SKILLS:
        d = hogar.joinpath(*CLAUDE, n)
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("ajena", encoding="utf-8")
    assert main(["instalar-skills", "--claude"]) == 1


def test_enlace_simbolico_no_se_sigue(hogar, tmp_path):
    externa = tmp_path / "externa"
    externa.mkdir()
    (externa / "SKILL.md").write_text("no tocar", encoding="utf-8")
    (externa / skills.MARCA).write_text("", encoding="utf-8")  # even with a marker inside
    base = hogar.joinpath(*CLAUDE)
    base.mkdir(parents=True)
    (base / "diagnosticar-aula").symlink_to(externa, target_is_directory=True)
    main(["instalar-skills", "--claude"])
    assert (base / "diagnosticar-aula").is_symlink()
    main(["desinstalar-skills", "--claude"])
    assert (base / "diagnosticar-aula").is_symlink()
    main(["instalar-skills", "--claude", "--forzar"])
    assert not (base / "diagnosticar-aula").is_symlink()
    assert (externa / "SKILL.md").read_text(encoding="utf-8") == "no tocar"


def test_desinstalar_sin_nada(hogar, capsys):
    assert main(["desinstalar-skills"]) == 0
    assert "No había" in capsys.readouterr().out


def test_skills_del_paquete_cuando_no_hay_repositorio(tmp_path, monkeypatch):
    paquete = tmp_path / "site-packages" / "avac_diag"
    for n in skills.SKILLS:
        (paquete / "data" / "skills" / n).mkdir(parents=True)
        (paquete / "data" / "skills" / n / "SKILL.md").write_text(n, encoding="utf-8")
    monkeypatch.setattr(skills, "__file__", str(paquete / "skills.py"))
    assert skills.carpeta_origen() == (paquete / "data" / "skills").resolve()


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv no disponible")
def test_la_rueda_incluye_skills_y_criterios(tmp_path):
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path), str(REPO)], check=True,
                   capture_output=True)
    (rueda,) = tmp_path.glob("*.whl")
    nombres = set(zipfile.ZipFile(rueda).namelist())
    assert "avac_diag/data/criterios.yaml" in nombres
    for n in skills.SKILLS:
        assert f"avac_diag/data/skills/{n}/SKILL.md" in nombres
