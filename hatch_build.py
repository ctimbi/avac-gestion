"""Build hook: ship the criteria file and the skills inside the wheel as package data.

With them in the wheel, an install from the GitHub archive (no git clone) can run
«avac-diag evaluar» and «avac-diag instalar-skills».
"""

from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

SKILLS = ("diagnosticar-aula", "recomendar-mejoras")


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        root = Path(self.root)
        criterios = root / "criterios" / "criterios.yaml"
        if criterios.is_file():
            build_data["force_include"][str(criterios)] = "avac_diag/data/criterios.yaml"
        for nombre in SKILLS:
            carpeta = root / "skills" / nombre
            if (carpeta / "SKILL.md").is_file():
                build_data["force_include"][str(carpeta)] = f"avac_diag/data/skills/{nombre}"
