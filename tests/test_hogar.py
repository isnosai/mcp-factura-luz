"""Cálculo del consumo de un hogar por aparatos."""

import pytest

from factura_luz.hogar import Hogar


@pytest.fixture(scope="module")
def h():
    return Hogar()


def test_municipio_define_empresa_clima_y_subsistencia(h):
    bog = h.estimar(estrato=2, personas=3, municipio="bogota", aparatos=[{"id": "router"}])
    assert bog["hogar"]["empresa"] == "Enel Colombia" and bog["hogar"]["clima"].startswith("Frío")
    assert bog["consumo_subsistencia_kwh"] == 130
    gir = h.estimar(estrato=2, personas=3, municipio="Girardot", aparatos=[{"id": "router"}])
    assert gir["hogar"]["clima"].startswith("Cálido") and gir["consumo_subsistencia_kwh"] == 173
    med = h.estimar(estrato=2, personas=3, municipio="Medellín", aparatos=[{"id": "router"}])
    assert med["hogar"]["empresa"] == "EPM" or "EPM" in med["hogar"]["empresa"]


def test_nevera_usa_tablas_upme(h):
    nueva = h.estimar(estrato=4, personas=1, municipio="Apartadó", aparatos=[{"id": "nevera", "tamano": "grande", "edad": "eficiente"}])
    assert nueva["consumo_estimado_kwh"] == 64.4  # tabla 21, grande, cálido
    vieja = h.estimar(estrato=4, personas=1, municipio="Bogotá", aparatos=[{"id": "nevera", "tamano": "pequena", "edad": "mas_de_20"}])
    assert vieja["consumo_estimado_kwh"] == 79  # tabla 19
    assert vieja["ahorros"][0]["kwh_mes"] == round(79 - 19.8, 1)
    assert "de de" not in vieja["por_aparato"][0]["como_se_calcula"]
    calida = h.estimar(estrato=4, personas=1, municipio="Girardot", aparatos=[{"id": "nevera", "tamano": "pequena", "edad": "mas_de_20"}])
    assert calida["consumo_estimado_kwh"] == round(79 * 1.2, 1)
    assert calida["ahorros"][0]["kwh_mes"] == pytest.approx(1.2 * (79 - 19.8), abs=0.2)  # misma base de clima en los dos lados


def test_ducha_y_plancha_escalan_con_personas(h):
    una = h.estimar(estrato=4, personas=1, municipio="Bogotá", aparatos=[{"id": "ducha"}, {"id": "plancha"}])
    cuatro = h.estimar(estrato=4, personas=4, municipio="Bogotá", aparatos=[{"id": "ducha"}, {"id": "plancha"}])
    assert una["consumo_estimado_kwh"] == pytest.approx(3.75 * 3.4 + 1 * 2.7, abs=0.1)
    assert cuatro["consumo_estimado_kwh"] == pytest.approx(4 * (3.75 * 3.4 + 2.7), abs=0.1)


def test_lavadora_por_cargas(h):
    r = h.estimar(estrato=4, personas=2, municipio="Bogotá", aparatos=[{"id": "lavadora", "cargas_semana": 3}])
    assert r["consumo_estimado_kwh"] == round(0.045 * 8 * 3 * 52 / 12, 1)


def test_costo_coincide_con_calcular(h):
    r = h.estimar(estrato=3, personas=4, municipio="Bogotá", aparatos=[{"id": "aire", "horas_dia": 5}], mes="2026-12")
    c = h.r.calcular("enel", "2026-12", 3, r["consumo_estimado_kwh"])
    assert r["energia_estimada_cop"] == c["energia_cop"] and r["mes_tarifa"] == "2026-12"
    assert sum(f["cop_mes_aprox"] for f in r["por_aparato"]) == pytest.approx(r["energia_estimada_cop"], abs=2)


def test_hogar_tipico_cuando_no_hay_aparatos(h):
    frio = h.estimar(estrato=3, personas=4, municipio="Bogotá")
    calido = h.estimar(estrato=3, personas=4, municipio="Girardot")
    assert frio["hogar"]["aparatos_tipicos"]
    assert any(f["id"] == "ducha" for f in frio["por_aparato"])
    assert any(f["id"] == "ventilador" for f in calido["por_aparato"])
    assert 100 < frio["consumo_estimado_kwh"] < 300


def test_comparacion_con_factura(h):
    base = [{"id": "nevera", "edad": "eficiente"}]
    alto = h.estimar(estrato=3, personas=1, municipio="Bogotá", aparatos=base, consumo_factura_kwh=100)
    assert alto["comparacion_factura"]["estado"] == "mas_de_lo_esperado" and "medidor" in alto["comparacion_factura"]["mensaje"]
    ok = h.estimar(estrato=3, personas=1, municipio="Bogotá", aparatos=base, consumo_factura_kwh=33)
    assert ok["comparacion_factura"]["estado"] == "en_rango"


def test_otro_aparato_y_datos_tapados(h):
    r = h.estimar(estrato=4, personas=1, municipio="Bogotá", aparatos=[{"id": "otro", "descripcion": "consola 3001234567", "potencia_w": 200, "horas_dia": 2}])
    assert r["consumo_estimado_kwh"] == 12 and "3001234567" not in r["por_aparato"][0]["aparato"]


def test_errores_claros(h):
    with pytest.raises(ValueError, match="No tengo 'Cali'"):
        h.estimar(estrato=3, personas=2, municipio="Cali")
    with pytest.raises(ValueError, match="no Enel"):
        h.estimar(estrato=3, personas=2, municipio="Medellín", empresa="enel")
    with pytest.raises(ValueError, match="No conozco"):
        h.estimar(estrato=3, personas=2, municipio="Bogotá", aparatos=[{"id": "nave"}])
    with pytest.raises(ValueError, match="horas al día"):
        h.estimar(estrato=3, personas=2, municipio="Bogotá", aparatos=[{"id": "televisor", "horas_dia": 30}])
    otro = h.estimar(estrato=3, personas=2, municipio="Cali", empresa="epm", altitud_m=1000, aparatos=[{"id": "router"}])
    assert otro["consumo_subsistencia_kwh"] == 130


def test_numeros_en_espanol(h):
    r = h.estimar(estrato=4, personas=1, municipio="Bogotá", aparatos=[{"id": "secador"}])
    assert "0,15 h" in r["por_aparato"][0]["como_se_calcula"]
