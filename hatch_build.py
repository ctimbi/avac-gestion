"""Build hook: ship the repository criteria file inside the wheel as package data."""

from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        source = Path(self.root) / "criterios" / "criterios.yaml"
        if source.is_file():
            build_data["force_include"][str(source)] = "avac_diag/data/criterios.yaml"
