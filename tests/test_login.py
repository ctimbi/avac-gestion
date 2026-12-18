"""The sign-in wait loop must let Playwright process events (sync API)."""

from avac_diag import login
from avac_diag.navegador import motivo_fallo_navegador


class _Pagina:
    def __init__(self):
        self.esperas = []

    def wait_for_timeout(self, ms):
        self.esperas.append(ms)


class _Contexto:
    def __init__(self, paginas):
        self.pages = paginas


def test_esperar_usa_playwright_y_no_bloquea(monkeypatch):
    def prohibido(_):
        raise AssertionError("time.sleep blocks Playwright's event loop")

    monkeypatch.setattr(login.time, "sleep", prohibido)
    pagina = _Pagina()
    login._esperar(_Contexto([pagina]), 2)
    assert pagina.esperas == [2000]


def test_esperar_sin_paginas_duerme(monkeypatch):
    dormido = []
    monkeypatch.setattr(login.time, "sleep", dormido.append)
    login._esperar(_Contexto([]), 2)
    assert dormido == [2]


def test_fallo_por_sandbox_no_sugiere_reinstalar():
    motivo = motivo_fallo_navegador("EPERM: operation not permitted, mkdtemp '/var/x'")
    assert "sandbox" in motivo
    assert "instalar-navegador" not in motivo


def test_fallo_sin_navegador_sugiere_instalarlo():
    motivo = motivo_fallo_navegador("Executable doesn't exist at /x/chrome")
    assert "instalar-navegador" in motivo
