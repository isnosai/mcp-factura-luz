import pytest

from factura_luz.tarifas import Tarifas, normalizar_empresa, normalizar_propiedad


def test_pliegos_cuadran_por_dentro():
    assert Tarifas.cargar().validar() == []


def test_validar_atrapa_un_error_de_transcripcion():
    t = Tarifas.cargar()
    t.datos["empresas"]["enel"]["meses"]["2026-08"]["cu"]["operador"]["D"] = 287.1338  # un dígito cambiado
    assert any("suman" in e for e in t.validar())


def test_valores_publicados():
    t = Tarifas.cargar()
    agosto = t.tarifa("enel", "2026-08", 3)
    assert agosto["cu"] == 863.6052 and agosto["hasta_cs"] == 734.0644
    assert t.tarifa("epm", "2026-10", 5, "cliente")["con_contribucion"] == 1113.28
    assert t.tarifa("enel", "2026-08", 4)["hasta_cs"] is None
    assert t.tarifa("enel", "2030-01", 4) is None


def test_sinonimos():
    assert normalizar_empresa("Enel-Codensa") == "enel" and normalizar_empresa("Empresas Públicas de Medellín") == "epm"
    assert normalizar_propiedad(None) == "operador" and normalizar_propiedad("Compartido") == "compartida"
    with pytest.raises(ValueError):
        normalizar_empresa("Air-e")
