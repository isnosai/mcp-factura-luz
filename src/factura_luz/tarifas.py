"""Tarifas reguladas de energía de Enel Colombia y EPM, transcritas de sus PDF mensuales."""

from __future__ import annotations

import json
import unicodedata
from importlib import resources
from pathlib import Path
from typing import Any

PROPIEDADES = ("operador", "compartida", "cliente")
COMPONENTES = {
    "G": "Generación (la energía que compra la empresa)",
    "T": "Transmisión (las redes de alta tensión del país)",
    "D": "Distribución (las redes de tu ciudad)",
    "Cv": "Comercialización (medir, facturar y atenderte)",
    "PR": "Pérdidas (energía que se pierde o se roba en las redes)",
    "R": "Restricciones (costos de mantener el sistema estable)",
}

_SINONIMOS_EMPRESA = {
    "enel": "enel", "enel colombia": "enel", "codensa": "enel", "enel codensa": "enel", "enel-codensa": "enel",
    "epm": "epm", "empresas publicas de medellin": "epm", "e.p.m.": "epm",
}
_SINONIMOS_PROPIEDAD = {
    "operador": "operador", "empresa": "operador", "enel": "operador", "epm": "operador", "or": "operador",
    "compartida": "compartida", "compartido": "compartida",
    "cliente": "cliente", "usuario": "cliente", "propia": "cliente", "del cliente": "cliente",
}


def sin_tildes(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower().strip()


def normalizar_empresa(nombre: str) -> str:
    clave = _SINONIMOS_EMPRESA.get(sin_tildes(nombre))
    if not clave:
        raise ValueError(f"Por ahora solo reviso facturas de Enel (Bogotá y Cundinamarca) y EPM (Antioquia), no '{nombre}'.")
    return clave


def normalizar_propiedad(valor: str | None) -> str:
    if not valor:
        return "operador"
    clave = _SINONIMOS_PROPIEDAD.get(sin_tildes(valor))
    if not clave:
        raise ValueError("propiedad_activos debe ser 'operador' (lo normal en una casa), 'compartida' o 'cliente'.")
    return clave


class Tarifas:
    def __init__(self, datos: dict[str, Any]):
        self.datos = datos
        self.aviso: str = datos["aviso"]
        self.subsistencia: dict[str, int] = datos["subsistencia_kwh_mes"]
        self.meta: dict[str, Any] = datos["programa_meta"]

    @classmethod
    def cargar(cls, ruta: str | Path | None = None) -> "Tarifas":
        if ruta:
            texto = Path(ruta).read_text(encoding="utf-8")
        else:
            texto = resources.files("factura_luz.data").joinpath("tarifas.json").read_text(encoding="utf-8")
        return cls(json.loads(texto))

    def empresa(self, clave: str) -> dict[str, Any]:
        return self.datos["empresas"][clave]

    def meses(self, empresa: str) -> list[str]:
        return sorted(self.empresa(empresa)["meses"])

    def mes(self, empresa: str, mes: str) -> dict[str, Any] | None:
        return self.empresa(empresa)["meses"].get(mes)

    def tarifa(self, empresa: str, mes: str, estrato: int, propiedad: str = "operador") -> dict[str, Any] | None:
        """Tarifa residencial de un estrato: cu (pleno), hasta_cs (estratos 1 a 3) y con_contribucion (5 y 6)."""
        m = self.mes(empresa, mes)
        if not m:
            return None
        cu = m["cu"][propiedad]
        res: dict[str, Any] = {"cu": cu["CU"], "componentes": {k: cu[k] for k in COMPONENTES}, "hasta_cs": None, "con_contribucion": None}
        if estrato in (1, 2, 3):
            res["hasta_cs"] = m["subsistencia"][str(estrato)][propiedad]
        if estrato in (5, 6):
            res["con_contribucion"] = m["estratos_5_6"][propiedad]
        res["marginal"] = res["con_contribucion"] or res["cu"]
        res["fuente"] = m["fuente"]
        res["leido"] = m["leido"]
        return res

    def candidatas(self, empresa: str, mes: str) -> list[tuple[frozenset[int], str, str, float]]:
        """Todas las tarifas por kWh del pliego de un mes: (estratos, propiedad, descripción, valor)."""
        m = self.mes(empresa, mes)
        if not m:
            return []
        salida = []
        for p in PROPIEDADES:
            salida.append((frozenset({1, 2, 3, 4}), p, f"tarifa plena (estratos 1 a 4) con propiedad {p}", m["cu"][p]["CU"]))
            for e in ("1", "2", "3"):
                salida.append((frozenset({int(e)}), p, f"tarifa subsidiada de estrato {e} con propiedad {p}", m["subsistencia"][e][p]))
            salida.append((frozenset({5, 6}), p, f"tarifa de estratos 5 y 6 (con contribución) con propiedad {p}", m["estratos_5_6"][p]))
        return salida

    def validar(self) -> list[str]:
        """Revisa que cada pliego cuadre por dentro, para atrapar errores al transcribir."""
        errores = []
        for emp, d in self.datos["empresas"].items():
            for mes, m in d["meses"].items():
                for p in PROPIEDADES:
                    c = m["cu"][p]
                    suma = sum(c[k] for k in COMPONENTES)
                    if abs(suma - c["CU"]) > 0.05:
                        errores.append(f"{emp} {mes} {p}: los componentes suman {suma:.4f}, no {c['CU']}")
                    if abs(m["estratos_5_6"][p] - 1.2 * c["CU"]) > 0.05:
                        errores.append(f"{emp} {mes} {p}: estratos 5 y 6 no son CU + 20 %")
                    if abs(m["subsistencia"]["3"][p] - 0.85 * c["CU"]) > 0.05:
                        errores.append(f"{emp} {mes} {p}: estrato 3 no es CU − 15 %")
                    for e in ("1", "2"):
                        if not 0.3 * c["CU"] < m["subsistencia"][e][p] < 0.85 * c["CU"]:
                            errores.append(f"{emp} {mes} {p}: subsidio de estrato {e} fuera de rango")
                    if p != "operador" and c["CU"] >= m["cu"]["operador"]["CU"]:
                        errores.append(f"{emp} {mes} {p}: debería ser más barata que propiedad del operador")
        return errores
