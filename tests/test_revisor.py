import pytest


def _tipos(r, gravedad=None):
    return {h["tipo"] for h in r["hallazgos"] if gravedad is None or h["gravedad"] == gravedad}


def test_factura_bien_cobrada_con_productos_adicionales(revisor, ejemplos):
    r = revisor.revisar(**ejemplos["enel-estrato-3"]["factura"])
    assert r["veredicto"] == "revisar"
    assert _tipos(r, "alerta") == set()
    assert r["productos_adicionales_al_ano_cop"] == 21400 * 12
    assert r["resumen"].startswith("La energía está bien cobrada")
    assert {"lecturas", "tarifa", "valor_energia", "total"} <= set(r["comprobado"])
    assert "texto_reclamo" not in r
    assert sum(d["porcentaje"] for d in r["a_donde_va_tu_plata"]) == pytest.approx(100, abs=0.3)


def test_lecturas_que_no_cuadran(revisor, ejemplos):
    r = revisor.revisar(**ejemplos["enel-lectura"]["factura"])
    assert r["veredicto"] == "alerta"
    assert r["hallazgos"][0]["tipo"] == "lecturas"
    assert r["posible_cobro_de_mas_cop"] == round(40 * 1016.9383)
    assert "[escribe aquí tu número de cuenta]" in r["texto_reclamo"]


def test_recargo_meta_con_factor_equivocado(revisor, ejemplos):
    r = revisor.revisar(**ejemplos["epm-meta"]["factura"])
    meta = next(h for h in r["hallazgos"] if h["tipo"] == "meta")
    assert meta["gravedad"] == "alerta" and "estratos 4 a 6" in meta["mensaje"]
    exceso = 215 - 1.1 * 5.2 * 31
    assert meta["diferencia_cop"] == round(18676 - 0.3 * 991.29 * exceso)
    assert r["energia_segun_pliego_cop"] == round(215 * 991.29 - 130 * (991.29 - 533.81))


def test_falta_el_subsidio(revisor):
    r = revisor.revisar(empresa="enel", estrato=1, mes_tarifa="2026-08", consumo_kwh=120, valor_energia_cop=round(120 * 863.6052))
    sub = next(h for h in r["hallazgos"] if h["tipo"] == "subsidio")
    assert sub["gravedad"] == "revisar" and sub["diferencia_cop"] == round(120 * (863.6052 - 408.1123))
    assert r["resumen"].startswith("Hay algo en el cobro de la energía")


def test_contribucion_estrato_5(revisor):
    kwh = 300
    bien = revisor.revisar(empresa="enel", estrato=5, mes_tarifa="2026-08", consumo_kwh=kwh,
                           valor_energia_cop=round(kwh * 863.6052), contribucion_cop=round(kwh * 863.6052 * 0.2))
    assert bien["veredicto"] == "cuadra"
    neto = revisor.revisar(empresa="enel", estrato=5, mes_tarifa="2026-08", consumo_kwh=kwh, valor_energia_cop=round(kwh * 1036.3262))
    assert neto["veredicto"] == "cuadra"


def test_tarifa_de_otro_estrato(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, tarifa_kwh=1036.3262)
    h = next(h for h in r["hallazgos"] if h["tipo"] == "tarifa")
    assert h["gravedad"] == "alerta" and "estratos 5 y 6" in h["mensaje"]


def test_tarifa_de_otro_mes(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, tarifa_kwh=875.8926)
    h = next(h for h in r["hallazgos"] if h["tipo"] == "tarifa")
    assert h["gravedad"] == "info" and "2026-06" in h["mensaje"]


def test_subsistencia_prorrateada_se_acepta(revisor):
    dias, kwh, cu, sub = 33, 160, 863.6052, 510.1405
    cs = 130 * dias / 30
    valor = round(kwh * cu - cs * (cu - sub))
    r = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2026-08", dias_facturados=dias, consumo_kwh=kwh, valor_energia_cop=valor)
    assert r["veredicto"] == "cuadra"
    assert any("prorrateado" in h["mensaje"] for h in r["hallazgos"])


def test_cobro_de_mas_en_la_energia(revisor):
    r = revisor.revisar(empresa="epm", estrato=4, mes_tarifa="2026-10", consumo_kwh=150, valor_energia_cop=round(150 * 991.29) + 9000)
    assert r["veredicto"] == "alerta" and r["posible_cobro_de_mas_cop"] == pytest.approx(9000, abs=2)


def test_meta_por_debajo_de_subsistencia(revisor):
    r = revisor.revisar(empresa="epm", estrato=1, mes_tarifa="2026-10", dias_facturados=30, consumo_kwh=140, meta_kwh_dia=3.0)
    assert any(h["tipo"] == "meta" and "subsistencia" in h["mensaje"] for h in r["hallazgos"])


def test_recargo_sin_pasarse(revisor):
    r = revisor.revisar(empresa="epm", estrato=4, mes_tarifa="2026-10", dias_facturados=30, consumo_kwh=150, meta_kwh_dia=5, recargo_meta_cop=4000)
    assert r["veredicto"] == "alerta" and r["posible_cobro_de_mas_cop"] == 4000


def test_meta_antes_del_programa_no_aplica(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=150)
    assert "meta" not in _tipos(r)
    r2 = revisor.revisar(empresa="epm", estrato=4, mes_tarifa="2026-10", consumo_kwh=150)
    assert "meta" in _tipos(r2, "info")


def test_sin_pliego_revisa_lo_interno(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2027-01", consumo_kwh=100, tarifa_kwh=900, valor_energia_cop=95000)
    assert "sin_pliego" in _tipos(r) and "valor_energia" in _tipos(r, "revisar")


def test_sin_datos_para_comparar_no_dice_que_cuadra(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100)
    assert r["veredicto"] == "incompleto" and "debería costar" in r["resumen"]
    solo_tarifa = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100, tarifa_kwh=863.6052)
    assert solo_tarifa["veredicto"] == "incompleto" and "La tarifa por kWh coincide" in solo_tarifa["resumen"]


def test_consumo_alto_y_lectura_estimada(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=300, consumo_promedio_kwh=180, lectura_estimada=True)
    assert {"consumo_alto", "lectura_estimada"} <= _tipos(r, "revisar")


def test_tapa_numeros_de_cuenta_en_conceptos(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100,
                        otros_cobros=[{"concepto": "Cuota crédito cuenta 1234567-8", "valor_cop": 50000}])
    assert "1234567" not in str(r)
    assert r["otros_cobros"][0]["tipo"] == "producto_adicional"


def test_clasifica_otros_cobros(revisor):
    cobros = [{"concepto": c, "valor_cop": 1000} for c in ("Alumbrado público", "Intereses de mora", "Saldo opción tarifaria", "Cargo XYZ")]
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100, otros_cobros=cobros)
    assert [o["tipo"] for o in r["otros_cobros"]] == ["otro_servicio", "mora_o_corte", "opcion_tarifaria", "desconocido"]
    assert "cobro_desconocido" in _tipos(r, "revisar")


def test_texto_para_compartir_sin_datos_personales(revisor, ejemplos):
    for e in ejemplos.values():
        t = revisor.revisar(**e["factura"])["texto_para_compartir"]
        assert "Isnos AI" in t and "lectura" not in t.lower() and len(t) < 600


@pytest.mark.parametrize("malo", [{"estrato": 7}, {"empresa": "air-e"}, {"mes_tarifa": "agosto"}, {"mes_tarifa": None}])
def test_errores_claros(revisor, malo):
    datos = {"empresa": "enel", "estrato": 4, "mes_tarifa": "2026-08", "consumo_kwh": 100, **malo}
    with pytest.raises(ValueError):
        revisor.revisar(**datos)


def test_calcular_energia(revisor):
    c = revisor.calcular("epm", "2026-10", 2, 100, dias=31)
    assert c["energia_cop"] == round(100 * 533.81) and c["subsidio_cop"] == round(100 * (991.29 - 533.81))


def test_sin_pliego_nunca_dice_bien_cobrada(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2027-03", consumo_kwh=100, tarifa_kwh=900, valor_energia_cop=90000)
    assert r["veredicto"] == "sin_pliego" and "bien cobrada" not in r["resumen"] and "✅" not in r["texto_para_compartir"]


def test_tarifa_mas_barata_no_es_alerta(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, tarifa_kwh=839.0448)
    assert _tipos(r, "alerta") == set() and "tarifa" in _tipos(r, "info")


def test_otra_propiedad_mas_cara_es_revisar(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, tarifa_kwh=863.6052, propiedad_activos="cliente")
    assert "tarifa" in _tipos(r, "revisar")


def test_otro_mes_con_valor_no_se_contradice(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, tarifa_kwh=875.8926, valor_energia_cop=round(200 * 875.8926))
    assert r["veredicto"] == "cuadra" and r["factura"]["pliego_usado"] == "2026-06"


def test_subsidio_ya_descontado_y_pasado_aparte(revisor):
    neto = round(120 * 863.6052 - 120 * (863.6052 - 510.1405))
    r = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2026-08", consumo_kwh=120, valor_energia_cop=neto, subsidio_cop=42416)
    assert _tipos(r, "alerta") == set() and "subsidio" in _tipos(r, "revisar")


def test_total_muestra_que_el_subsidio_si_esta(revisor):
    bruto = round(120 * 863.6052)
    sub = round(120 * (863.6052 - 510.1405))
    r = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2026-08", consumo_kwh=120, valor_energia_cop=bruto, total_a_pagar_cop=bruto - sub)
    assert _tipos(r, "alerta") == set() and "subsidio" in _tipos(r, "info") and "total" not in _tipos(r)


def test_contribucion_contada_dos_veces(revisor):
    kwh = 300
    r = revisor.revisar(empresa="enel", estrato=5, mes_tarifa="2026-08", consumo_kwh=kwh, valor_energia_cop=round(kwh * 1036.3262),
                        contribucion_cop=round(kwh * 863.6052 * 0.2))
    assert _tipos(r, "alerta") == set() and "contribucion" in _tipos(r, "revisar")


def test_altitud_equivocada_es_revisar(revisor):
    cu, sub = 863.6052, 510.1405
    valor = round(200 * cu - 173 * (cu - sub))
    r = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2026-08", consumo_kwh=200, valor_energia_cop=valor)
    assert _tipos(r, "alerta") == set() and "altitud" in _tipos(r, "revisar")
    bien = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2026-08", consumo_kwh=200, valor_energia_cop=valor, bajo_1000_msnm=True)
    assert bien["veredicto"] == "cuadra"


def test_factor_del_medidor(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, lectura_anterior=100, lectura_actual=120)
    assert _tipos(r, "alerta") == set() and "lecturas" in _tipos(r, "revisar")
    con_factor = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, lectura_anterior=100,
                                 lectura_actual=120, factor_multiplicacion=10)
    assert "lecturas" not in _tipos(con_factor)


def test_estimada_no_alarma_por_lecturas(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, lectura_anterior=100, lectura_actual=150, lectura_estimada=True)
    assert _tipos(r, "alerta") == set()


def test_meta_sin_dias_lo_dice(revisor):
    r = revisor.revisar(empresa="epm", estrato=4, mes_tarifa="2026-10", consumo_kwh=200, meta_kwh_dia=5, recargo_meta_cop=50000)
    assert any(h["tipo"] == "meta" and h["gravedad"] == "revisar" and "días" in h["mensaje"] for h in r["hallazgos"])


def test_cobros_de_financiacion_y_saldo(revisor):
    cobros = [{"concepto": c, "valor_cop": v} for c, v in (("Cuota financiación", 30000), ("Cuota acuerdo de pago", 20000), ("Saldo anterior", 50000),
                                                            ("Gastos de cobranza", 5000), ("Descuento seguro", -30000), ("IVA", 1000))]
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100, otros_cobros=cobros)
    assert [o["tipo"] for o in r["otros_cobros"]] == ["financiacion", "financiacion", "saldo_anterior", "mora_o_corte", "producto_adicional", "impuesto"]
    assert r["productos_adicionales_al_ano_cop"] == 0 and "cobro_desconocido" not in _tipos(r)


def test_reclamo_formal(revisor, ejemplos):
    r = revisor.revisar(**ejemplos["epm-meta"]["factura"])
    t = r["texto_reclamo"]
    assert "mi meta" in t and "Te " not in t and "pásame" not in t.lower()


def test_fechas_dd_mm(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, consumo_kwh=100, periodo_desde="10/07/2026", periodo_hasta="09/08/2026")
    assert r["factura"]["mes_tarifa"] == "2026-08" and r["factura"]["dias"] == 30
    with pytest.raises(ValueError, match="AAAA-MM-DD"):
        revisor.revisar(empresa="enel", estrato=4, consumo_kwh=100, mes_tarifa="2026-08", periodo_desde="ayer", periodo_hasta="hoy")


def test_consumo_cero(revisor):
    r = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2026-08", consumo_kwh=0, valor_energia_cop=0, lectura_anterior=50, lectura_actual=50)
    assert r["veredicto"] == "cuadra"


def test_compartir_no_dice_estrato(revisor, ejemplos):
    for e in ejemplos.values():
        assert "estrato" not in revisor.revisar(**e["factura"])["texto_para_compartir"].lower()


def test_tapa_correos(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100,
                        otros_cobros=[{"concepto": "Seguro a nombre de ana@correo.com tel 3001234567", "valor_cop": 9000}])
    assert "ana@" not in str(r) and "3001234567" not in str(r)


def test_prorrateo_sin_dias_no_alarma(revisor):
    r = revisor.revisar(empresa="enel", estrato=1, mes_tarifa="2026-08", consumo_kwh=150, valor_energia_cop=129538, subsidio_cop=53290)
    assert _tipos(r, "alerta") == set() and "dias" in _tipos(r, "revisar")


def test_meta_con_redondeo_de_la_factura(revisor):
    exceso = 215 - 1.1 * 5.15 * 31
    recargo = round(0.3 * 991.29 * exceso)
    r = revisor.revisar(empresa="epm", estrato=2, mes_tarifa="2026-10", dias_facturados=31, consumo_kwh=215, meta_kwh_dia=5.2, recargo_meta_cop=recargo)
    assert _tipos(r, "alerta") == set()


def test_meta_justo_en_el_tope(revisor):
    r = revisor.revisar(empresa="epm", estrato=2, mes_tarifa="2026-10", dias_facturados=31, consumo_kwh=177, meta_kwh_dia=5.2, recargo_meta_cop=108)
    assert _tipos(r, "alerta") == set()


def test_meta_sin_pliego_no_es_alerta(revisor):
    r = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2027-01", dias_facturados=31, consumo_kwh=215, meta_kwh_dia=5.2, recargo_meta_cop=11000)
    assert _tipos(r, "alerta") == set()
    r2 = revisor.revisar(empresa="enel", estrato=2, mes_tarifa="2027-01", dias_facturados=31, consumo_kwh=215, meta_kwh_dia=5.2,
                         recargo_meta_cop=11000, tarifa_kwh=510.1405)
    assert _tipos(r2, "alerta") == set() and "estratos 4 a 6" not in str(r2)


def test_punto_de_miles(revisor):
    r = revisor.revisar(empresa="enel", estrato=3, mes_tarifa="2026-08", consumo_kwh=188, valor_energia_cop=162.358, subsidio_cop=16.84)
    assert r["veredicto"] == "revisar" and "punto de miles" in str(r)


def test_mucho_mas_barato_es_revisar(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=200, valor_energia_cop=round(200 * 863.6052 * 0.9))
    assert r["veredicto"] == "revisar"


def test_mas_clasificaciones(revisor):
    cobros = [{"concepto": c, "valor_cop": 15000} for c in ("Recargo por mora", "Cuota medidor", "Plan de pagos")]
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=100, otros_cobros=cobros)
    assert [o["tipo"] for o in r["otros_cobros"]] == ["mora_o_corte", "medidor_o_conexion", "financiacion"]
    assert r["productos_adicionales_al_ano_cop"] == 0


def test_consumo_alto_no_parece_error_de_cobro(revisor):
    r = revisor.revisar(empresa="enel", estrato=4, mes_tarifa="2026-08", consumo_kwh=300, consumo_promedio_kwh=180, valor_energia_cop=round(300 * 863.6052))
    assert "conviene revisar antes de pagar" not in r["resumen"]


def test_programa_meta_despues_del_fin_estimado(revisor):
    r = revisor.revisar(empresa="epm", estrato=4, mes_tarifa="2027-04", dias_facturados=30, consumo_kwh=150, meta_kwh_dia=5)
    assert any("salvo prórroga" in h["mensaje"] for h in r["hallazgos"])


def test_aseo_y_alumbrado_tienen_explicacion_propia():
    from factura_luz.revisor import explicar_cobro
    assert "operador" in explicar_cobro("Aseo LIME", "otro_servicio")
    assert "predial" in explicar_cobro("Impuesto alumbrado público", "impuesto")
    assert explicar_cobro("Acueducto", "otro_servicio").startswith("Es otro servicio")
    assert explicar_cobro("Aseorama", "desconocido").startswith("No reconozco")
