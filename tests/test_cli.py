from factura_luz.cli import main


def test_cli_ejemplo(capsys):
    assert main(["--ejemplo", "enel-lectura"]) == 0
    out = capsys.readouterr().out
    assert "inventada" in out and "40 kWh que no se explican" in out


def test_cli_datos_sueltos(capsys):
    assert main(["--empresa", "epm", "--estrato", "3", "--mes", "2026-10", "--kwh", "120", "--valor", "101111"]) == 0
    assert "EPM" in capsys.readouterr().out


def test_cli_error(capsys):
    assert main(["--empresa", "enel", "--estrato", "9", "--mes", "2026-08", "--kwh", "1"]) == 1
