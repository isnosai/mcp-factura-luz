"""Prueba rápida en la terminal, sin cliente MCP."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import resources

from .revisor import Revisor, _cop, _n

ICONOS = {"alerta": "🚨", "revisar": "🔎", "info": "ℹ️ "}


def como_texto(r: dict) -> str:
    f = r["factura"]
    out = [f"⚡ {f['empresa']} · {f['mes_tarifa']} · estrato {f['estrato']} · {_n(f['consumo_kwh'])} kWh", "", r["resumen"], ""]
    for h in r["hallazgos"]:
        out.append(f"{ICONOS[h['gravedad']]} {h['mensaje']}")
    if r.get("energia_segun_pliego_cop") is not None:
        out += ["", f"Energía según el pliego: {_cop(r['energia_segun_pliego_cop'])}"]
        out.append("A dónde va cada peso: " + " · ".join(f"{d['componente']} {_n(d['porcentaje'], 1)} %" for d in r["a_donde_va_tu_plata"]))
    a = r["ahorro"]
    if a:
        out.append("")
        if "quitar_productos_adicionales_al_ano_cop" in a:
            out.append(f"💸 Quitando lo que no es energía: {_cop(a['quitar_productos_adicionales_al_ano_cop'])} al año")
        if "consumir_10_por_ciento_menos_al_ano_cop" in a:
            out.append(f"🌱 Consumiendo 10 % menos: {_cop(a['consumir_10_por_ciento_menos_al_ano_cop'])} al año")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="factura-luz-demo", description="Revisa una factura de luz de Enel o EPM (proyecto no oficial).")
    p.add_argument("--ejemplo", choices=["enel-estrato-3", "enel-lectura", "epm-meta"], help="Usa una factura de prueba inventada.")
    p.add_argument("--empresa", choices=["enel", "epm"])
    p.add_argument("--estrato", type=int)
    p.add_argument("--mes", help="AAAA-MM")
    p.add_argument("--kwh", type=float, help="Consumo facturado")
    p.add_argument("--dias", type=int)
    p.add_argument("--lecturas", nargs=2, type=float, metavar=("ANTERIOR", "ACTUAL"))
    p.add_argument("--tarifa", type=float, help="$/kWh de la factura")
    p.add_argument("--valor", type=float, help="Valor de la energía en la factura")
    p.add_argument("--subsidio", type=float)
    p.add_argument("--json", action="store_true", help="Salida completa en JSON")
    a = p.parse_args(argv)
    if a.ejemplo:
        ej = json.loads(resources.files("factura_luz.data").joinpath("ejemplos.json").read_text(encoding="utf-8"))
        datos = ej["ejemplos"][a.ejemplo]["factura"]
        print(f"(Factura de prueba inventada: {ej['ejemplos'][a.ejemplo]['titulo']})\n")
    elif a.empresa and a.estrato and a.kwh is not None and a.mes:
        datos = {"empresa": a.empresa, "estrato": a.estrato, "consumo_kwh": a.kwh, "mes_tarifa": a.mes, "dias_facturados": a.dias,
                 "tarifa_kwh": a.tarifa, "valor_energia_cop": a.valor, "subsidio_cop": a.subsidio}
        if a.lecturas:
            datos["lectura_anterior"], datos["lectura_actual"] = a.lecturas
    else:
        p.error("usa --ejemplo, o --empresa, --estrato, --mes y --kwh")
    try:
        r = Revisor().revisar(**datos)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else como_texto(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
