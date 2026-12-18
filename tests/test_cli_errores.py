"""Network failures get a clear message instead of «Error inesperado»."""

from avac_diag import cli


def test_sin_red_da_un_mensaje_claro(monkeypatch, capsys):
    def falla(_args):
        raise RuntimeError("APIRequestContext.get: getaddrinfo ENOTFOUND avac.ups.edu.ec")

    monkeypatch.setattr("avac_diag.cli.cmd_verificar", falla)
    assert cli.main(["verificar"]) == 1
    err = capsys.readouterr().err
    assert "Sin conexión con el AVAC" in err
    assert "sandbox" in err
    assert "Error inesperado" not in err


def test_otro_error_sigue_siendo_inesperado(monkeypatch, capsys):
    def falla(_args):
        raise KeyError("secciones")

    monkeypatch.setattr("avac_diag.cli.cmd_verificar", falla)
    assert cli.main(["verificar"]) == 1
    assert "Error inesperado (KeyError)" in capsys.readouterr().err


def test_detecta_errores_de_red_del_navegador():
    assert cli._sin_conexion("net::ERR_NAME_NOT_RESOLVED at https://avac.ups.edu.ec/")
    assert not cli._sin_conexion("KeyError: 'secciones'")
