"""Prueba de punta a punta: arranca el servidor por stdio y lo usa como lo haría Claude Desktop."""

import json
import os
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SRC = str(Path(__file__).resolve().parents[1] / "src")


def _attr(obj, camel, snake):
    """El SDK 1.x usa camelCase y el 2.x snake_case en los modelos."""
    return getattr(obj, camel, None) if hasattr(obj, camel) else getattr(obj, snake, None)


def _datos(res):
    sc = _attr(res, "structuredContent", "structured_content")
    if sc:
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(res.content[0].text)


async def _sesion():
    params = StdioServerParameters(command=sys.executable, args=["-m", "factura_luz"], env={**os.environ, "PYTHONPATH": SRC})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            herramientas = {t.name: t for t in (await s.list_tools()).tools}
            assert {"revisar_factura", "calcular_energia", "ver_tarifas", "ver_factura_de_prueba", "estimar_consumo_hogar", "ver_aparatos_y_municipios"} <= set(herramientas)
            for t in herramientas.values():
                assert _attr(t.annotations, "readOnlyHint", "read_only_hint") is True
            esquema = json.dumps(_attr(herramientas["revisar_factura"], "inputSchema", "input_schema"))
            for prohibido in ("nombre", "direccion", "cedula", "numero_cuenta", "nic"):
                assert f'"{prohibido}"' not in esquema

            prueba = _datos(await s.call_tool("ver_factura_de_prueba", {"nombre": "epm-meta"}))
            rev = _datos(await s.call_tool("revisar_factura", prueba["factura"]))
            assert rev["veredicto"] == "alerta" and rev["texto_reclamo"]

            extra = await s.call_tool("revisar_factura", {**prueba["factura"], "nic": "987654321", "nombre": "Ana Pérez"})
            texto_extra = json.dumps([getattr(c, "text", "") for c in extra.content], ensure_ascii=False)
            assert "987654321" not in texto_extra and "Ana Pérez" not in texto_extra

            tar = _datos(await s.call_tool("ver_tarifas", {"empresa": "enel", "estrato": 2}))
            assert tar["mes"] == "2026-12" and tar["tarifas_kwh"][0]["operador"]["plena"] == 1064.7513

            calc = _datos(await s.call_tool("calcular_energia", {"empresa": "enel", "mes": "2026-08", "estrato": 4, "consumo_kwh": 100}))
            assert calc["energia_cop"] == round(100 * 863.6052)

            est = _datos(await s.call_tool("estimar_consumo_hogar", {
                "estrato": 3, "personas": 4, "municipio": "Bogotá", "consumo_factura_kwh": 188,
                "aparatos": [{"id": "nevera", "tamano": "mediana", "edad": "eficiente"}, {"id": "ducha"}, {"id": "bombillos", "cantidad": 8}]}))
            assert est["hogar"]["empresa"] == "Enel Colombia" and est["consumo_estimado_kwh"] == round(32.1 + 51 + 9.6, 1)
            assert est["comparacion_factura"]["estado"] == "mas_de_lo_esperado"
            cat = _datos(await s.call_tool("ver_aparatos_y_municipios", {}))
            assert any(m["id"] == "girardot" and m["bajo_1000_msnm"] for m in cat["municipios"])

            malo = await s.call_tool("calcular_energia", {"empresa": "enel", "mes": "2019-01", "estrato": 4, "consumo_kwh": 100})
            assert _attr(malo, "isError", "is_error")

            prompts = (await s.list_prompts()).prompts
            assert any(p.name == "revisar_mi_factura" for p in prompts)
            recursos = {str(x.uri) for x in (await s.list_resources()).resources}
            assert {"factura-luz://tarifas", "factura-luz://como-leer-la-factura"} <= recursos
            guia = await s.read_resource("factura-luz://como-leer-la-factura")
            assert "número de cuenta" in guia.contents[0].text
            return rev


def test_servidor_por_stdio():
    rev = anyio.run(_sesion)
    assert rev["posible_cobro_de_mas_cop"] > 0
