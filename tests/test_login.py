"""The sign-in wait loop must let Playwright process events (sync API)."""

from avac_diag import login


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
