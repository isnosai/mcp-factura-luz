"""Estimación del consumo de un hogar a partir de sus aparatos.

Usa consumos promedio de estudios de la UPME (nevera por tamaño, edad y clima; horas de uso por ciudad)
y valores de placa típicos donde no hay dato oficial. Cada aparato dice de dónde sale su cifra.
No pide ni guarda datos personales: solo municipio, estrato, número de personas y aparatos.
"""

from __future__ import annotations

import json
import math
from importlib import resources
from typing import Any

from .revisor import FIRMA, PAGINA, Revisor, _n, _tapar_datos
from .tarifas import normalizar_empresa, sin_tildes

SEMANAS_MES = 52 / 12
PLURAL = {"ahorrador": "ahorradores", "incandescente": "incandescentes", "led": "LED"}
DIAS_MES = 30


def _clima(altitud_m: float) -> str:
    if altitud_m >= 2000:
        return "frio"
    if altitud_m >= 1000:
        return "templado"
    return "calido"


def _por_clima(valor: Any, clima: str) -> float:
    return float(valor[clima]) if isinstance(valor, dict) else float(valor)


def _clave(texto: str) -> str:
    return sin_tildes(texto).lower().replace(" ", "-").replace("(", "").replace(")", "")


def _num(valor: Any, campo: str, minimo: float = 0, maximo: float | None = None) -> float:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise ValueError(f"{campo} debe ser un número.") from None
    if math.isnan(n) or n < minimo or (maximo is not None and n > maximo):
        rango = f"entre {_n(minimo)} y {_n(maximo)}" if maximo is not None else f"de {_n(minimo)} o más"
        raise ValueError(f"{campo} debe ser {rango}.")
    return n


class Hogar:
    def __init__(self, revisor: Revisor | None = None, datos: dict[str, Any] | None = None):
        self.r = revisor or Revisor()
        if datos is None:
            datos = json.loads(resources.files("factura_luz.data").joinpath("hogar.json").read_text(encoding="utf-8"))
        self.d = datos
        self.aparatos = {a["id"]: a for a in datos["aparatos"]}
        self._municipios = {m["id"]: m for m in datos["municipios"]["lista"]}
        self._por_nombre = {_clave(m["nombre"]): m for m in datos["municipios"]["lista"]}

    # ------------------------------------------------------------------ catálogo
    def municipios(self) -> list[dict[str, Any]]:
        return [dict(m, clima=_clima(m["altitud_m"]), bajo_1000_msnm=m["altitud_m"] < 1000) for m in self.d["municipios"]["lista"]]

    def municipio(self, texto: str) -> dict[str, Any] | None:
        k = _clave(texto)
        m = self._municipios.get(k) or self._por_nombre.get(k)
        if not m:
            m = next((v for n, v in self._por_nombre.items() if n.startswith(k) or k.startswith(n)), None)
        return m

    def catalogo(self) -> dict[str, Any]:
        """Aparatos con sus supuestos y fuentes, para mostrarlos o editarlos."""
        return {
            "aparatos": self.d["aparatos"], "nevera": self.d["nevera"], "fuentes": self.d["fuentes"],
            "climas": self.d["climas"], "aviso": self.d["aviso"],
        }

    def tipico(self, clima: str, personas: int) -> list[dict[str, Any]]:
        """Un hogar común, para empezar. Es un punto de partida, no un promedio oficial."""
        lista: list[dict[str, Any]] = [
            {"id": "nevera", "tamano": "mediana", "edad": "6_a_10"},
            {"id": "bombillos", "cantidad": 6, "tipo": "led"},
            {"id": "televisor", "cantidad": 1},
            {"id": "lavadora"},
            {"id": "plancha"},
            {"id": "licuadora"},
            {"id": "microondas"},
            {"id": "router"},
            {"id": "computador"},
        ]
        if clima == "frio":
            lista.append({"id": "ducha"})
        if clima == "calido":
            lista.append({"id": "ventilador", "cantidad": 2})
        return lista

    # ------------------------------------------------------------------ cálculo por aparato
    def _nevera(self, a: dict[str, Any], clima: str) -> tuple[float, str]:
        n = self.d["nevera"]
        tam = a.get("tamano", "mediana")
        edad = a.get("edad", "6_a_10")
        if tam not in n["tamanos"]:
            raise ValueError(f"Tamaño de nevera no válido: {tam}. Usa: {', '.join(n['tamanos'])}.")
        if edad not in n["edades"]:
            raise ValueError(f"Edad de nevera no válida: {edad}. Usa: {', '.join(n['edades'])}.")
        if edad == "eficiente":
            kwh = n["nueva_kwh_mes"][tam][clima]
            txt = f"nevera {tam} eficiente en clima {self.d['climas'][clima].split(' (')[0].lower()}: {_n(kwh, 1)} kWh al mes"
        else:
            base = n["antigua_kwh_mes"][edad][tam]
            kwh = round(base * n["factor_clima"][clima], 1)
            ajuste = "" if clima == "frio" else f", × {_n(n['factor_clima'][clima])} por clima {self.d['climas'][clima].split(' (')[0].lower()}"
            txt = f"nevera {tam}, {n['edades'][edad].lower()}: {_n(base, 1)} kWh al mes{ajuste}"
        return float(kwh), txt

    def _kwh(self, a: dict[str, Any], clima: str, personas: int) -> tuple[float, str, dict[str, Any]]:
        """kWh al mes de UN aparato (sin cantidad), cómo se calculó y la ficha del catálogo."""
        aid = a.get("id")
        if aid == "nevera":
            kwh, txt = self._nevera(a, clima)
            return kwh, txt, {"id": "nevera", "nombre": "Nevera", "grupo": "Cocina", "fuente": self.d["nevera"]["fuente"], "nota": self.d["nevera"]["nota_clima"]}
        if aid == "otro":
            w = _num(a.get("potencia_w"), "La potencia del otro aparato", 0, 20000)
            h = _num(a.get("horas_dia"), "Las horas al día del otro aparato", 0, 24)
            ficha = {"id": "otro", "nombre": _tapar_datos((a.get("descripcion") or "Otro aparato")[:40]), "grupo": "Otros", "fuente": "placa"}
            return w * h * DIAS_MES / 1000, f"{_n(w)} W × {_n(h)} h al día × 30 días", ficha
        f = self.aparatos.get(aid)
        if not f:
            raise ValueError(f"No conozco el aparato '{aid}'. Usa uno de: nevera, {', '.join(self.aparatos)}, otro.")
        c = f["calculo"]
        w = _num(a.get("potencia_w", f.get("potencia_w", 0)), f"La potencia de {f['nombre']}", 0, 20000)
        if c == "horas_dia":
            h = _num(a.get("horas_dia", _por_clima(f["horas_dia"], clima)), f"Las horas al día de {f['nombre']}", 0, 24)
            return w * h * DIAS_MES / 1000, f"{_n(w)} W × {_n(h)} h al día × 30 días", f
        if c == "horas_persona_mes":
            h = _num(a.get("horas_persona_mes", _por_clima(f["horas_persona_mes"], clima)), f"Las horas al mes de {f['nombre']}", 0, 200)
            return w * h * personas / 1000, f"{_n(w)} W × {_n(h)} h al mes × {personas} persona{'s' if personas != 1 else ''}", f
        if c == "horas_hogar_mes":
            h = _num(a.get("horas_mes", _por_clima(f["horas_hogar_mes"], clima)), f"Las horas al mes de {f['nombre']}", 0, 720)
            return w * h / 1000, f"{_n(w)} W × {_n(h)} h al mes", f
        if c == "cargas":
            cargas = _num(a.get("cargas_semana", personas), f"Las cargas a la semana de {f['nombre']}", 0, 50)
            kg = _num(a.get("kg_por_carga", f["kg_por_carga"]), "Los kilos por carga", 1, 30)
            por_carga = f["kwh_por_kg"] * kg
            return por_carga * cargas * SEMANAS_MES, f"{_n(por_carga)} kWh por carga de {_n(kg)} kg × {_n(cargas)} cargas a la semana", f
        if c == "horas_carga":
            cargas = _num(a.get("cargas_semana", max(1, personas // 2)), f"Las cargas a la semana de {f['nombre']}", 0, 50)
            h = _num(a.get("horas_por_carga", f["horas_por_carga"]), "Las horas por carga", 0, 5)
            return w * h * cargas * SEMANAS_MES / 1000, f"{_n(w)} W × {_n(h)} h × {_n(cargas)} cargas a la semana", f
        if c == "bombillos":
            tipo = a.get("tipo", "led")
            if tipo not in f["tipos_w"]:
                raise ValueError(f"Tipo de bombillo no válido: {tipo}. Usa: {', '.join(f['tipos_w'])}.")
            w = float(a.get("potencia_w", f["tipos_w"][tipo]))
            h = _num(a.get("horas_dia", f["horas_dia"]), "Las horas al día de los bombillos", 0, 24)
            return w * h * DIAS_MES / 1000, f"bombillo {tipo} de {_n(w)} W × {_n(h)} h al día × 30 días", f
        if c == "km":
            km = _num(a.get("km_mes", f["km_mes"]), "Los kilómetros al mes", 0, 20000)
            k100 = _num(a.get("kwh_100km", f["kwh_100km"]), "Los kWh por 100 km", 5, 40)
            return km * k100 / 100, f"{_n(km)} km al mes × {_n(k100)} kWh por 100 km", f
        raise ValueError(f"Cálculo desconocido para {aid}.")

    # ------------------------------------------------------------------ estimación
    def estimar(
        self,
        estrato: int,
        personas: int,
        municipio: str | None = None,
        empresa: str | None = None,
        altitud_m: float | None = None,
        aparatos: list[dict[str, Any]] | None = None,
        mes: str | None = None,
        propiedad_activos: str | None = None,
        consumo_factura_kwh: float | None = None,
    ) -> dict[str, Any]:
        if estrato not in range(1, 7):
            raise ValueError("El estrato va de 1 a 6. Sale en la factura.")
        personas = int(_num(personas, "El número de personas", 1, 30))

        # Dónde vive: define empresa, clima y consumo de subsistencia
        mun = self.municipio(municipio) if municipio else None
        if municipio and not mun and not empresa:
            nombres = ", ".join(m["nombre"] for m in self.d["municipios"]["lista"])
            raise ValueError(f"No tengo '{municipio}'. Tengo: {nombres}. Si es otro, dime la empresa (Enel o EPM) y la altitud.")
        emp = normalizar_empresa(empresa) if empresa else (mun["empresa"] if mun else None)
        if not emp:
            raise ValueError("Necesito el municipio, o la empresa (Enel o EPM).")
        if mun and empresa and normalizar_empresa(empresa) != mun["empresa"]:
            raise ValueError(f"{mun['nombre']} lo atiende {self.r.t.empresa(mun['empresa'])['nombre']}, no {self.r.t.empresa(emp)['nombre']}.")
        alt = float(altitud_m) if altitud_m is not None else (mun["altitud_m"] if mun else (2640 if emp == "enel" else 1495))
        altitud_supuesta = altitud_m is None and not mun
        clima = _clima(alt)
        bajo_1000 = alt < 1000

        lista = aparatos if aparatos else self.tipico(clima, personas)
        filas = []
        for a in lista:
            if not isinstance(a, dict) or not a.get("id"):
                raise ValueError("Cada aparato necesita un id, por ejemplo {\"id\": \"nevera\"}.")
            cant = int(_num(a.get("cantidad", 1), "La cantidad", 0, 100))
            if cant == 0:
                continue
            uno, como, ficha = self._kwh(a, clima, personas)
            fuente = self.d["fuentes"][ficha["fuente"]]
            fila = {
                "id": ficha["id"], "aparato": ficha["nombre"] if cant == 1 else f"{ficha['nombre']} × {cant}",
                "grupo": ficha["grupo"], "cantidad": cant, "kwh_mes": round(uno * cant, 1),
                "como_se_calcula": como + (f" × {cant}" if cant > 1 else ""),
                "fuente": fuente["nombre"], "fuente_url": fuente["url"],
            }
            if ficha.get("fuente_potencia"):
                fila["fuente_potencia"] = self.d["fuentes"][ficha["fuente_potencia"]]["nombre"]
            if ficha.get("nota"):
                fila["nota"] = ficha["nota"]
            filas.append(fila)
        if not filas:
            raise ValueError("Agrega al menos un aparato.")
        filas.sort(key=lambda f: -f["kwh_mes"])
        total = round(sum(f["kwh_mes"] for f in filas), 1)

        meses = self.r.t.meses(emp)
        mes_usado = mes if mes in meses else meses[-1]
        costo = self.r.calcular(emp, mes_usado, estrato, total, propiedad_activos, bajo_1000_msnm=bajo_1000)
        por_kwh = costo["energia_cop"] / total if total else 0
        for f in filas:
            f["cop_mes_aprox"] = round(f["kwh_mes"] * por_kwh)
            f["porcentaje"] = round(100 * f["kwh_mes"] / total, 1) if total else 0

        bajo, alto = round(total * 0.8), round(total * 1.2)
        res: dict[str, Any] = {
            "hogar": {
                "municipio": mun["nombre"] if mun else None, "empresa": costo["empresa"], "altitud_m": alt,
                "altitud_supuesta": altitud_supuesta, "clima": self.d["climas"][clima], "estrato": estrato, "personas": personas,
                "aparatos_tipicos": not aparatos,
            },
            "consumo_estimado_kwh": total,
            "rango_kwh": [bajo, alto],
            "por_persona_kwh": round(total / personas, 1),
            "energia_estimada_cop": costo["energia_cop"],
            "rango_cop": [round(costo["energia_cop"] * 0.8), round(costo["energia_cop"] * 1.2)],
            "subsidio_cop": costo["subsidio_cop"], "contribucion_cop": costo["contribucion_cop"],
            "tarifa_plena_kwh": costo["tarifa_plena_kwh"], "mes_tarifa": mes_usado,
            "consumo_subsistencia_kwh": costo["consumo_subsistencia_kwh"],
            "promedio_nacional_kwh": self.d["promedio_nacional_kwh_mes"],
            "por_aparato": filas,
            "ahorros": self._ahorros(lista, clima, personas, lambda kwh: costo["energia_cop"] - self.r.calcular(
                emp, mes_usado, estrato, max(0.0, total - kwh), propiedad_activos, bajo_1000_msnm=bajo_1000)["energia_cop"]),
            "a_donde_va_tu_plata": costo["a_donde_va_tu_plata"],
            "fuente_tarifa": costo["fuente"],
            "aviso": self.d["aviso"] + " El rango de ±20 % es un margen aproximado, no un intervalo estadístico. No incluye el recargo por la meta de consumo, aseo, alumbrado público ni otros cobros de la factura.",
        }
        if estrato <= 3:
            cs = costo["consumo_subsistencia_kwh"]
            res["nota_subsidio"] = (
                f"Los primeros {cs} kWh del mes tienen subsidio. "
                + (f"Tu hogar se pasa por unos {round(total - cs)} kWh, que se cobran a la tarifa plena." if total > cs
                   else "Tu hogar cabe en ese consumo.")
            )
        if consumo_factura_kwh is not None:
            res["comparacion_factura"] = self._comparar(float(consumo_factura_kwh), total)
        mayor = filas[0]
        res["texto_para_compartir"] = (
            f"Según mis aparatos, mi casa debería gastar unos {_n(round(total), 0)} kWh de luz al mes. Lo que más gasta: "
            f"{mayor['aparato'].split(' × ')[0].lower()} ({_n(mayor['porcentaje'], 0)} % del total). Calcula la tuya; solo pide tus aparatos: "
            f"{PAGINA} · {FIRMA} · Proyecto no oficial"
        )
        return res

    def _comparar(self, factura: float, estimado: float) -> dict[str, Any]:
        r = factura / estimado if estimado else 0
        if r > 1.3:
            txt = (f"Tu factura marca {_n(factura, 0)} kWh y estos aparatos gastarían unos {_n(estimado, 0)}. Revisa si falta algún aparato "
                   "o si usas más horas de las que puse. Si no, apaga todo en la casa y mira el medidor: si sigue avanzando, "
                   "puede haber una fuga o una falla, y vale la pena pedir una revisión.")
            estado = "mas_de_lo_esperado"
        elif r < 0.7:
            txt = (f"Tu factura marca {_n(factura, 0)} kWh, menos que los {_n(estimado, 0)} que calculé. Seguramente usas los aparatos menos "
                   "horas de lo que supuse. Si la lectura fue estimada, la próxima puede venir más alta.")
            estado = "menos_de_lo_esperado"
        else:
            txt = f"Tu factura marca {_n(factura, 0)} kWh y el cálculo da {_n(estimado, 0)}: está dentro de lo razonable para tu hogar."
            estado = "en_rango"
        return {"consumo_factura_kwh": factura, "diferencia_porcentaje": round(100 * (r - 1), 1), "estado": estado, "mensaje": txt}

    def _ahorros(self, lista: list[dict[str, Any]], clima: str, personas: int, pesos: Any) -> list[dict[str, Any]]:
        out = []
        for a in lista:
            cant = int(float(a.get("cantidad", 1) or 0))
            if not cant:
                continue
            if a.get("id") == "bombillos" and a.get("tipo", "led") != "led" and "potencia_w" not in a:
                ahora, _, _ = self._kwh(a, clima, personas)
                led, _, _ = self._kwh(dict(a, tipo="led"), clima, personas)
                kwh = (ahora - led) * cant
                out.append({"idea": f"Cambiar los {cant} bombillos {PLURAL[a['tipo']]} por LED", "kwh_mes": round(kwh, 1), "cop_mes": round(pesos(kwh))})
            if a.get("id") == "nevera" and a.get("edad", "6_a_10") != "eficiente":
                ahora, _ = self._nevera(a, clima)
                nueva, _ = self._nevera(dict(a, edad="eficiente"), clima)
                kwh = (ahora - nueva) * cant
                if kwh > 5:
                    out.append({"idea": "Cambiar la nevera por una eficiente del mismo tamaño", "kwh_mes": round(kwh, 1), "cop_mes": round(pesos(kwh))})
            if a.get("id") == "ducha":
                w = float(a.get("potencia_w", self.aparatos["ducha"]["potencia_w"]))
                kwh = w / 1000 * (2 / 60) * DIAS_MES * personas * cant
                out.append({"idea": "Bañarse 2 minutos menos cada persona", "kwh_mes": round(kwh, 1), "cop_mes": round(pesos(kwh))})
        out.sort(key=lambda x: -x["kwh_mes"])
        return out
