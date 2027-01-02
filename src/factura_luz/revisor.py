"""Revisa una factura de luz residencial de Enel o EPM contra el pliego tarifario publicado.

Solo recibe números y conceptos de cobro. No pide ni guarda nombre, dirección, cédula ni número
de cuenta, y no se conecta a internet.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Callable

from .tarifas import COMPONENTES, Tarifas, normalizar_empresa, normalizar_propiedad, sin_tildes

PAGINA = "https://luz.isnosai.com"
FIRMA = "Hecho por Isnos AI"

ALERTA, REVISAR, INFO = "alerta", "revisar", "info"
_ORDEN = {ALERTA: 0, REVISAR: 1, INFO: 2}
_TIPOS_ENERGIA = {"lecturas", "lectura_estimada", "tarifa", "valor_energia", "subsidio", "contribucion", "altitud", "meta", "dias"}

# Cómo se reconocen los otros cobros (sin tildes, en minúsculas, por palabra). El orden importa: gana el primero.
_TIPOS_COBRO: list[tuple[str, list[str]]] = [
    ("mora_o_corte", ["mora", "reconexion", "reinstalacion", "suspension", "corte", "gastos de cobranza", "cobranza"]),
    ("energia", ["subsidio", "contribucion", "recargo meta", "recargo por meta", "recargo consumo", "meta de consumo", "incentivo", "energia", "consumo"]),
    ("saldo_anterior", ["saldo anterior", "saldo pendiente", "deuda anterior"]),
    ("opcion_tarifaria", ["opcion tarifaria"]),
    ("financiacion", ["financiacion", "financiado", "diferido", "acuerdo de pago", "convenio de pago", "plan de pagos", "intereses de financiacion"]),
    ("medidor_o_conexion", ["medidor", "contador", "conexion", "acometida", "revision tecnica", "inspeccion", "calibracion"]),
    ("ajuste", ["ajuste", "reliquidacion", "refacturacion", "dejado de facturar", "recuperacion"]),
    ("compensacion", ["compensacion"]),
    ("impuesto", ["iva", "impuesto", "estampilla", "sobretasa"]),
    ("otro_servicio", ["alumbrado", "aseo", "recoleccion", "basura", "acueducto", "alcantarillado", "gas natural", "gas"]),
    ("producto_adicional", ["seguro", "seguros", "asistencia", "credito", "credito facil", "tarjeta", "codensa hogar", "enel x", "el tiempo",
                            "suscripcion", "revista", "periodico", "donacion", "aporte voluntario", "garantia", "proteccion",
                            "mascota", "mascotas", "funerario", "funeraria", "exequial", "exequias"]),
]
_EXPLICACION_COBRO = {
    "producto_adicional": "No es energía: es un producto que se cobra en la factura. Revisa si lo contrataste; si no, puedes pedir que lo quiten.",
    "otro_servicio": "Es otro servicio que se cobra en la misma factura. No lo reviso.",
    "mora_o_corte": "Cargo por pago tardío o por corte y reconexión. Si pagaste a tiempo, puedes reclamarlo.",
    "opcion_tarifaria": "Saldo de la opción tarifaria: aumentos de años anteriores que se difirieron. Es un cobro regulado.",
    "ajuste": "Ajuste de periodos anteriores. Puedes pedir el detalle de cómo lo calcularon.",
    "financiacion": "Cuota o intereses de una deuda financiada. Revisa que corresponda a un acuerdo que hiciste.",
    "saldo_anterior": "Lo que quedó sin pagar de facturas anteriores. Si ya lo pagaste, ten a mano el comprobante.",
    "compensacion": "Compensación por fallas en el servicio, normalmente a tu favor.",
    "impuesto": "Impuesto o tasa. No lo reviso.",
    "medidor_o_conexion": "Cargo por medidor, conexión o revisión técnica. Revisa que lo hayas pedido o aceptado; si es una cuota, cuántas faltan.",
    "energia": "Es parte del cobro de energía. Pásalo en su campo (subsidio, contribución o recargo) para revisarlo bien.",
    "desconocido": "No reconozco este cobro. Pregunta a la empresa qué es.",
}

# Cobros con explicación propia, por palabra del concepto (sin tildes, en minúsculas).
_EXPLICACION_ESPECIAL: list[tuple[list[str], str]] = [
    (["aseo", "basura", "recoleccion", "barrido"],
     "Es el aseo del operador de tu zona; la empresa de energía solo lo recauda, así que los reclamos van al operador. "
     "En 2026 varias localidades de Bogotá pasaron el aseo del recibo del agua al de la luz, ahora mensual: revisa que no te "
     "cobren el mismo periodo en los dos recibos. Según la CRA, el aumento por la nueva fórmula del aseo se aplazó al 1 de julio de 2027."),
    (["alumbrado"],
     "En Bogotá el alumbrado público no va en la factura de luz: desde 2027 se paga con el impuesto predial. Entre las viviendas, "
     "lo pagan los estratos 4 a 6, y los de estratos 1 a 3 solo si el predio vale más de 20.000 UVT. Si vives en Bogotá y te lo "
     "cobran aquí, pregunta qué es. En otros municipios sí puede venir en la factura de luz como impuesto municipal."),
]


def explicar_cobro(concepto: str, tipo: str) -> str:
    c = " " + re.sub(r"[^a-z0-9]+", " ", sin_tildes(concepto).lower()) + " "
    for palabras, texto in _EXPLICACION_ESPECIAL:
        if any(f" {p} " in c for p in palabras):
            return texto
    return _EXPLICACION_COBRO[tipo]


def _cop(valor: float) -> str:
    signo = "−" if valor < 0 else ""
    return signo + "$" + f"{round(abs(valor)):,}".replace(",", ".")


def _n(valor: float, decimales: int = 2) -> str:
    """Número con coma decimal y punto de miles, sin ceros de sobra: 1.234,5."""
    texto = f"{valor:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return texto.rstrip("0").rstrip(",") if "," in texto else texto


def _tolerancia(esperado: float) -> float:
    return max(200.0, abs(esperado) * 0.003)


def _cerca(a: float, b: float, tol: float | None = None) -> bool:
    return abs(a - b) <= (tol if tol is not None else _tolerancia(b))


def _tapar_datos(texto: str) -> str:
    """Tapa números largos (cuentas, cédulas, teléfonos) y correos en los textos que llegan."""
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[correo oculto]", texto or "")
    t = re.sub(r"\d[\d .-]{3,}\d", "[número oculto]", t)
    return t.strip()[:80]


def _fecha(texto: str, campo: str) -> date:
    t = (texto or "").strip()
    try:
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        pass
    raise ValueError(f"No entiendo la fecha de {campo}. Escríbela como AAAA-MM-DD o DD/MM/AAAA.")


def _mes_de(texto: str | None, campo: str = "mes_tarifa") -> str | None:
    if not texto:
        return None
    t = texto.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{1,2})[/-](\d{4})", t)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    if re.fullmatch(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}", t):
        d = _fecha(t, campo)
        return f"{d.year:04d}-{d.month:02d}"
    raise ValueError(f"Escribe {campo} como AAAA-MM, por ejemplo 2026-08.")


def _dias(desde: str | None, hasta: str | None) -> int | None:
    if not (desde and hasta):
        return None
    d0, d1 = _fecha(desde, "periodo_desde"), _fecha(hasta, "periodo_hasta")
    if d1 <= d0:
        raise ValueError("La fecha final del periodo debe ser después de la inicial.")
    return (d1 - d0).days


def _meses_entre(a: str, b: str) -> int:
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return abs((ya * 12 + ma) - (yb * 12 + mb))


def clasificar_cobro(concepto: str) -> str:
    t = " " + re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", sin_tildes(concepto))) + " "
    for tipo, palabras in _TIPOS_COBRO:
        if any(f" {p} " in t for p in palabras):
            return tipo
    return "desconocido"


class Revisor:
    def __init__(self, tarifas: Tarifas | None = None):
        self.t = tarifas or Tarifas.cargar()

    # ------------------------------------------------------------------ cálculo esperado
    @staticmethod
    def _energia(kwh: float, tarifa: dict[str, Any], cs_kwh: float) -> dict[str, float]:
        cu = tarifa["cu"]
        bruto = kwh * cu
        subsidio = contribucion = 0.0
        if tarifa["hasta_cs"] is not None:
            subsidio = min(kwh, cs_kwh) * (cu - tarifa["hasta_cs"])
        if tarifa["con_contribucion"] is not None:
            contribucion = kwh * (tarifa["con_contribucion"] - cu)
        return {"bruto": bruto, "subsidio": subsidio, "contribucion": contribucion, "neto": bruto - subsidio + contribucion, "cs": cs_kwh}

    def _cs(self, bajo_1000_msnm: bool) -> int:
        return self.t.subsistencia["bajo_1000_msnm" if bajo_1000_msnm else "desde_1000_msnm"]

    def _desglose(self, kwh: float, tar: dict[str, Any]) -> list[dict[str, Any]]:
        total = sum(tar["componentes"].values())
        return [
            {"componente": k, "que_es": COMPONENTES[k], "cop": round(v * kwh), "porcentaje": round(100 * v / total, 1)}
            for k, v in sorted(tar["componentes"].items(), key=lambda kv: -kv[1])
        ]

    def calcular(self, empresa: str, mes: str, estrato: int, consumo_kwh: float, propiedad_activos: str | None = None,
                 dias: int | None = None, bajo_1000_msnm: bool = False) -> dict[str, Any]:
        """Cuánto debería costar la energía de un consumo, sin otros cobros."""
        emp, prop, mes = normalizar_empresa(empresa), normalizar_propiedad(propiedad_activos), _mes_de(mes, "mes")
        if estrato not in range(1, 7):
            raise ValueError("El estrato va de 1 a 6.")
        tar = self.t.tarifa(emp, mes, estrato, prop)
        if not tar:
            raise ValueError(f"No tengo el pliego de {self.t.empresa(emp)['nombre']} de {mes}. Tengo: {', '.join(self.t.meses(emp))}.")
        cs = self._cs(bajo_1000_msnm)
        e = self._energia(consumo_kwh, tar, cs)
        res = {
            "empresa": self.t.empresa(emp)["nombre"], "mes_tarifa": mes, "estrato": estrato, "propiedad_activos": prop,
            "consumo_kwh": consumo_kwh, "tarifa_plena_kwh": tar["cu"],
            "energia_cop": round(e["neto"]), "subsidio_cop": round(e["subsidio"]), "contribucion_cop": round(e["contribucion"]),
            "consumo_subsistencia_kwh": cs if estrato <= 3 else None,
            "a_donde_va_tu_plata": self._desglose(consumo_kwh, tar),
            "fuente": tar["fuente"], "aviso": self.t.aviso,
        }
        if estrato <= 3 and dias:
            res["energia_cop_si_prorratean_subsistencia"] = round(self._energia(consumo_kwh, tar, cs * dias / 30)["neto"])
        return res

    # ------------------------------------------------------------------ revisión
    def revisar(
        self,
        empresa: str,
        estrato: int,
        consumo_kwh: float,
        mes_tarifa: str | None = None,
        fecha_expedicion: str | None = None,
        periodo_desde: str | None = None,
        periodo_hasta: str | None = None,
        dias_facturados: int | None = None,
        propiedad_activos: str | None = None,
        bajo_1000_msnm: bool = False,
        lectura_anterior: float | None = None,
        lectura_actual: float | None = None,
        factor_multiplicacion: float = 1,
        lectura_estimada: bool = False,
        tarifa_kwh: float | None = None,
        valor_energia_cop: float | None = None,
        subsidio_cop: float | None = None,
        contribucion_cop: float | None = None,
        meta_kwh_dia: float | None = None,
        recargo_meta_cop: float | None = None,
        consumo_promedio_kwh: float | None = None,
        otros_cobros: list[dict[str, Any]] | None = None,
        total_a_pagar_cop: float | None = None,
    ) -> dict[str, Any]:
        emp, prop = normalizar_empresa(empresa), normalizar_propiedad(propiedad_activos)
        if estrato not in range(1, 7):
            raise ValueError("El estrato va de 1 a 6. Sale en la factura.")
        if consumo_kwh is None or consumo_kwh < 0:
            raise ValueError("Necesito el consumo en kWh que cobra la factura.")
        mes = _mes_de(mes_tarifa) or _mes_de(fecha_expedicion, "fecha_expedicion") or _mes_de(periodo_hasta, "periodo_hasta")
        if not mes:
            raise ValueError("Necesito el mes de la factura (mes_tarifa, fecha_expedicion o periodo_hasta).")
        dias_periodo = _dias(periodo_desde, periodo_hasta)
        dias = dias_facturados or dias_periodo
        nombre = self.t.empresa(emp)["nombre"]
        h: list[dict[str, Any]] = []
        comprobado: list[str] = []

        def hallazgo(gravedad: str, tipo: str, mensaje: str, cop: float | None = None, reclamo: str | None = None) -> None:
            item: dict[str, Any] = {"gravedad": gravedad, "tipo": tipo, "mensaje": mensaje}
            if cop is not None:
                item["diferencia_cop"] = round(cop)
            if reclamo:
                item["para_el_reclamo"] = reclamo
            h.append(item)

        tar = self.t.tarifa(emp, mes, estrato, prop)
        mes_usado = mes
        cs = self._cs(bajo_1000_msnm)

        # 1. Días del periodo
        if dias_facturados and dias_periodo and abs(dias_facturados - dias_periodo) > 1:
            hallazgo(INFO, "dias", f"La factura dice {dias_facturados} días y las fechas del periodo dan {dias_periodo}. Usé {dias_facturados}.")
        if dias and not 27 <= dias <= 33:
            hallazgo(INFO, "dias", f"El periodo tiene {dias} días; lo normal es entre 27 y 33. Más días es más consumo, no un error.")

        # 2. Tarifa por kWh que muestra la factura (puede indicar otro mes)
        if tarifa_kwh and tar:
            comprobado.append("tarifa")
            propias = [v for v in (tar["cu"], tar["hasta_cs"], tar["con_contribucion"]) if v]
            if not any(_cerca(tarifa_kwh, v, 0.5) for v in propias):
                otro_mes = next((m for m in self.t.meses(emp) if m != mes and _meses_entre(m, mes) <= 2 and any(
                    _cerca(tarifa_kwh, v, 0.5) for v in self._propias(emp, m, estrato, prop))), None)
                otra = next(((e, p, d) for e, p, d, v in self.t.candidatas(emp, mes) if _cerca(tarifa_kwh, v, 0.5)), None)
                if otro_mes:
                    mes_usado = otro_mes
                    tar = self.t.tarifa(emp, otro_mes, estrato, prop)
                    hallazgo(INFO, "tarifa", f"La tarifa de la factura ({_n(tarifa_kwh)} $/kWh) es la del pliego de {otro_mes}, no la de {mes}. "
                             f"Comparé con {otro_mes}; suele pasar cuando el periodo cae entre dos meses.")
                elif tarifa_kwh < max(propias):
                    hallazgo(INFO, "tarifa", f"La factura usa {_n(tarifa_kwh)} $/kWh, menos que la tarifa de tu estrato ({_n(tar['marginal'])} $/kWh).")
                elif otra and otra[1] != prop and estrato in otra[0]:
                    hallazgo(REVISAR, "tarifa", f"La factura usa {_n(tarifa_kwh)} $/kWh, que es la {otra[2]}. ¿Tu factura dice esa propiedad de las redes?")
                elif otra:
                    hallazgo(ALERTA, "tarifa", f"La factura usa {_n(tarifa_kwh)} $/kWh, que en el pliego de {mes} es la {otra[2]}. "
                             f"Para estrato {estrato} la tarifa es {_n(tar['marginal'])} $/kWh. Revisa que el estrato de la factura sea el tuyo.",
                             reclamo=f"La factura aplica {_n(tarifa_kwh)} $/kWh, que según su pliego de {mes} corresponde a la {otra[2]}, "
                                     f"aunque mi predio es estrato {estrato}, cuya tarifa es {_n(tar['marginal'])} $/kWh.")
                else:
                    hallazgo(REVISAR, "tarifa", f"No encuentro {_n(tarifa_kwh)} $/kWh en el pliego de {mes}. Para tu estrato es {_n(tar['marginal'])} $/kWh.")
        if not tar:
            hallazgo(INFO, "sin_pliego", f"No tengo el pliego de {nombre} de {mes} (tengo {', '.join(self.t.meses(emp))}). "
                     "Revisé solo que las cuentas de la factura cuadren entre sí.")
        marginal = tar["marginal"] if tar else tarifa_kwh

        # 3. Lecturas del medidor
        if lectura_anterior is not None and lectura_actual is not None:
            comprobado.append("lecturas")
            if lectura_actual < lectura_anterior:
                hallazgo(REVISAR, "lecturas", "La lectura actual es menor que la anterior. Pasa si cambiaron el medidor o si dio la vuelta; "
                         "pide que te expliquen cómo calcularon el consumo.")
            else:
                diferencia = lectura_actual - lectura_anterior
                kwh_lectura = round(diferencia * factor_multiplicacion, 2)
                kwh_de_mas = consumo_kwh - kwh_lectura
                razon = consumo_kwh / diferencia if diferencia else 0
                if kwh_de_mas > 1 and factor_multiplicacion == 1 and razon >= 1.9 and abs(razon - round(razon)) < 0.02:
                    hallazgo(REVISAR, "lecturas", f"El consumo cobrado es {round(razon)} veces la diferencia de lecturas. "
                             "¿Tu medidor tiene un factor de multiplicación? Sale junto a las lecturas.")
                elif kwh_de_mas > 1 and lectura_estimada:
                    hallazgo(REVISAR, "lecturas", f"Las lecturas dan {_n(kwh_lectura)} kWh y te cobran {_n(consumo_kwh)} kWh estimados. "
                             "Cuando lean el medidor deben ajustar la diferencia.")
                elif kwh_de_mas > 1:
                    cop = kwh_de_mas * (marginal or 0)
                    hallazgo(ALERTA, "lecturas", f"Las lecturas dan {_n(kwh_lectura)} kWh, pero la factura cobra {_n(consumo_kwh)} kWh: "
                             f"{_n(kwh_de_mas)} kWh que no se explican con las lecturas" + (f", unos {_cop(cop)}." if cop else "."), cop or None,
                             reclamo=f"Las lecturas de la factura ({_n(lectura_anterior)} y {_n(lectura_actual)}) dan un consumo de {_n(kwh_lectura)} kWh, "
                                     f"pero se facturan {_n(consumo_kwh)} kWh, es decir {_n(kwh_de_mas)} kWh de más.")
                elif kwh_de_mas < -1:
                    hallazgo(INFO, "lecturas", f"Te cobran {_n(-kwh_de_mas)} kWh menos de lo que marcan las lecturas. "
                             "Puede venir un ajuste en una próxima factura.")
        if lectura_estimada:
            hallazgo(REVISAR, "lectura_estimada", "Este mes no leyeron el medidor y cobraron un consumo estimado. "
                     "Cuando lo lean deben ajustarlo; toma una foto del medidor con la fecha.")

        # 4. Valor de la energía (con subsidio o contribución)
        esperado = None
        if tar:
            esperado = self._energia(consumo_kwh, tar, cs)
            if valor_energia_cop is not None:
                comprobado.append("valor_energia")
                esperado = self._comparar_energia(
                    hallazgo, estrato, consumo_kwh, tar, cs, dias, bajo_1000_msnm, valor_energia_cop, subsidio_cop, contribucion_cop,
                    total_a_pagar_cop, otros_cobros, recargo_meta_cop, mes_usado)
                if esperado is None:
                    esperado = self._energia(consumo_kwh, tar, cs)
        elif tarifa_kwh and valor_energia_cop is not None and subsidio_cop is None and contribucion_cop is None:
            comprobado.append("valor_energia")
            calc = consumo_kwh * tarifa_kwh
            if not _cerca(valor_energia_cop, calc):
                hallazgo(REVISAR, "valor_energia", f"{_n(consumo_kwh)} kWh × {_n(tarifa_kwh)} $/kWh dan {_cop(calc)}, pero la factura dice "
                         f"{_cop(valor_energia_cop)}.", valor_energia_cop - calc)

        # 5. Meta de consumo (programa transitorio de la CREG)
        recargo_esperado = self._meta(hallazgo, comprobado, mes, estrato, consumo_kwh, dias, cs, marginal, meta_kwh_dia, recargo_meta_cop,
                                      con_pliego=bool(tar))

        # 6. Consumo frente al promedio
        if consumo_promedio_kwh and consumo_kwh > 1.3 * consumo_promedio_kwh:
            sube = 100 * (consumo_kwh / consumo_promedio_kwh - 1)
            hallazgo(REVISAR, "consumo_alto", f"Consumiste {_n(sube, 0)} % más que tu promedio ({_n(consumo_promedio_kwh)} kWh). Si nada cambió en casa, "
                     "apaga todo y mira si el medidor sigue marcando: puede ser una fuga o un aparato dañado.")

        # 7. Otros cobros
        otros = []
        for c in otros_cobros or []:
            concepto = _tapar_datos(str(c.get("concepto", "")))
            valor = float(c.get("valor_cop") or 0)
            tipo = clasificar_cobro(concepto)
            otros.append({"concepto": concepto, "valor_cop": round(valor), "tipo": tipo, "que_hacer": explicar_cobro(concepto, tipo)})
        adicionales = sum(o["valor_cop"] for o in otros if o["tipo"] == "producto_adicional" and o["valor_cop"] > 0)
        if adicionales:
            nombres = ", ".join(o["concepto"] for o in otros if o["tipo"] == "producto_adicional" and o["valor_cop"] > 0)
            hallazgo(REVISAR, "productos_adicionales", f"Pagas {_cop(adicionales)} este mes en cosas que no son energía ({nombres}). "
                     f"Si se repiten cada mes son {_cop(adicionales * 12)} al año. Si no las pediste, puedes pedir que las quiten.", adicionales)
        for o in otros:
            if o["tipo"] == "desconocido" and o["valor_cop"] > 0:
                hallazgo(REVISAR, "cobro_desconocido", f"No sé qué es «{o['concepto']}» ({_cop(o['valor_cop'])}). Pregunta a la empresa qué es.")

        # 8. Total
        if total_a_pagar_cop is not None and valor_energia_cop is not None:
            comprobado.append("total")
            suma = self._suma(valor_energia_cop, subsidio_cop, contribucion_cop, recargo_meta_cop, otros)
            if not _cerca(suma, total_a_pagar_cop) and not any(x["tipo"] == "subsidio" for x in h):
                hallazgo(INFO, "total", f"Lo que me pasaste suma {_cop(suma)} y el total es {_cop(total_a_pagar_cop)}. "
                         "Puede faltar una línea (saldo anterior, intereses u otro servicio).")

        return self._armar(h, comprobado, nombre, emp, mes, mes_usado, estrato, prop, dias, consumo_kwh, tar, esperado, otros,
                           adicionales, cs, marginal, recargo_esperado)

    def _propias(self, emp: str, mes: str, estrato: int, prop: str) -> list[float]:
        t = self.t.tarifa(emp, mes, estrato, prop)
        return [v for v in (t["cu"], t["hasta_cs"], t["con_contribucion"]) if v] if t else []

    @staticmethod
    def _suma(valor: float, subsidio: float | None, contribucion: float | None, recargo: float | None, otros: list[dict[str, Any]]) -> float:
        return valor - (subsidio or 0) + (contribucion or 0) + (recargo or 0) + sum(o["valor_cop"] for o in otros if o["tipo"] != "energia")

    def _comparar_energia(self, hallazgo: Callable, estrato: int, kwh: float, tar: dict, cs: int, dias: int | None, bajo: bool,
                          valor: float, subsidio: float | None, contribucion: float | None, total: float | None,
                          otros_cobros: list[dict[str, Any]] | None, recargo: float | None, mes: str) -> dict[str, float] | None:
        cobrado = valor - (subsidio or 0) + (contribucion or 0)
        if kwh > 0 and valor < 100 * kwh:
            hallazgo(REVISAR, "valor_energia", f"El valor de la energía ({_cop(valor)}) es muy bajo para {_n(kwh)} kWh. "
                     "¿Escribiste el punto de miles como decimal? $162.358 se escribe 162358.")
            return None
        variantes = {"fijo": self._energia(kwh, tar, cs)}
        if estrato <= 3 and dias and dias != 30:
            variantes["prorrateado"] = self._energia(kwh, tar, cs * dias / 30)
        modo, cerca = min(variantes.items(), key=lambda kv: abs(cobrado - kv[1]["neto"]))
        fijo = variantes["fijo"]
        dif = cobrado - cerca["neto"]
        tol = _tolerancia(cerca["neto"])
        if abs(dif) <= tol:
            if len(variantes) > 1 and not _cerca(variantes["fijo"]["neto"], variantes["prorrateado"]["neto"]):
                texto = "prorrateado por los días del periodo" if modo == "prorrateado" else f"de {cs} kWh al mes, sin prorratear"
                hallazgo(INFO, "subsistencia", f"El valor cuadra con un consumo de subsistencia {texto}.")
            return cerca
        # Explicaciones benignas antes de alarmar.
        if subsidio and _cerca(valor, fijo["neto"]):
            hallazgo(REVISAR, "subsidio", "Parece que el valor de la energía ya trae el subsidio descontado y además me pasaste el subsidio aparte. "
                     "Revisa si el valor es antes o después del subsidio.")
            return fijo
        if contribucion and _cerca(valor, fijo["neto"]):
            hallazgo(REVISAR, "contribucion", "Parece que el valor de la energía ya incluye la contribución y además me la pasaste aparte. "
                     "Revisa si el valor es antes o después de la contribución.")
            return fijo
        if estrato <= 3 and not subsidio and _cerca(valor, fijo["bruto"]) and fijo["subsidio"] > tol:
            otros = [{"valor_cop": float(c.get("valor_cop") or 0), "tipo": clasificar_cobro(str(c.get("concepto", "")))} for c in otros_cobros or []]
            suma = self._suma(valor, 0, 0, recargo, otros)
            if total is not None and _cerca(total, suma - fijo["subsidio"]):
                hallazgo(INFO, "subsidio", f"El total indica que sí te descontaron el subsidio (unos {_cop(fijo['subsidio'])}). "
                         "Pásame esa línea como subsidio_cop para revisarlo.")
            else:
                hallazgo(REVISAR, "subsidio", f"No veo el subsidio de estrato {estrato}: deberían descontarte unos {_cop(fijo['subsidio'])} "
                         f"por los primeros {cs} kWh. Si viene en otra línea de la factura, pásamela; si no está, reclámalo.", fijo["subsidio"])
            return fijo
        if estrato <= 3 and not dias:
            for d in range(27, 34):
                if _cerca(cobrado, self._energia(kwh, tar, cs * d / 30)["neto"]):
                    hallazgo(REVISAR, "dias", f"El valor cuadra si la subsistencia se prorratea por un periodo de {d} días. "
                             "Pásame los días facturados para confirmarlo.")
                    return self._energia(kwh, tar, cs * d / 30)
        if estrato <= 3:
            otra_cs = self._cs(not bajo)
            alt = self._energia(kwh, tar, otra_cs)
            if _cerca(cobrado, alt["neto"]):
                donde = "a menos de 1.000 m de altura" if otra_cs > cs else "a 1.000 m o más de altura"
                hallazgo(REVISAR, "altitud", f"El valor cuadra si la subsistencia es de {otra_cs} kWh, la de municipios {donde}. "
                         "Confirma la altura de tu municipio.")
                return alt
        if dif > tol:
            hallazgo(ALERTA, "valor_energia", f"Por {_n(kwh)} kWh la energía debería salir en {_cop(cerca['neto'])} según el pliego de {mes}, "
                     f"y la factura cobra {_cop(cobrado)}: una posible diferencia de {_cop(dif)}.", dif,
                     reclamo=f"Por {_n(kwh)} kWh, con el pliego tarifario de {mes} para estrato {estrato}, la energía debería costar "
                             f"{_cop(cerca['neto'])}, pero se facturan {_cop(cobrado)}: una diferencia de {_cop(dif)}.")
        elif -dif > 0.03 * cerca["neto"]:
            hallazgo(REVISAR, "valor_energia", f"La energía sale {_cop(-dif)} más barata de lo que da el pliego de {mes}. "
                     "Revisa que el mes y los valores estén bien escritos; también puede ser un ajuste a tu favor.")
        else:
            hallazgo(INFO, "valor_energia", f"La energía sale {_cop(-dif)} más barata de lo que da el pliego. "
                     "Puede ser un redondeo o un ajuste a tu favor.")
        return cerca

    def _meta(self, hallazgo: Callable, comprobado: list[str], mes: str, estrato: int, kwh: float, dias: int | None, cs: int,
              marginal: float | None, meta_dia: float | None, recargo: float | None, con_pliego: bool = True) -> float:
        pm = self.t.meta
        res = pm["resolucion"].split(" (")[0]
        grave = ALERTA if con_pliego else REVISAR
        if mes < pm["desde"]:
            if recargo:
                hallazgo(REVISAR, "meta", f"Te cobran un recargo por meta de consumo en {mes}, pero el programa ({res}) empezó en {pm['desde']}. Pregunta qué es.")
            return 0.0
        if mes > pm["hasta"]:
            if meta_dia is None and recargo is None:
                return 0.0
            hallazgo(INFO, "meta", f"El programa de meta de consumo ({res}) iba hasta {pm['hasta']}" + (", salvo prórroga" if pm.get("hasta_es_estimado") else "")
                     + ". No sé si sigue; reviso con las mismas reglas.")
        if meta_dia is None and recargo is None:
            hallazgo(INFO, "meta", f"Desde septiembre de 2026 hay una meta de consumo ({res}). Tu factura debe mostrar tu meta diaria; "
                     "pásamela para revisar si hay recargo.")
            return 0.0
        if meta_dia is None or not dias:
            falta = "la meta diaria" if meta_dia is None else "los días del periodo"
            hallazgo(REVISAR if recargo else INFO, "meta", f"Para revisar el recargo por la meta de consumo me faltan {falta}.")
            return 0.0
        comprobado.append("meta")
        if estrato <= 3 and meta_dia < cs / 30 - 0.01:
            hallazgo(REVISAR, "meta", f"Tu meta es {_n(meta_dia)} kWh/día. Según la guía del programa que publicó Enel, en estratos 1 a 3 no puede quedar por debajo de la "
                     f"subsistencia ({_n(cs / 30)} kWh/día). Pregunta cómo la calcularon.")
            meta_dia = cs / 30
        meta = meta_dia * dias
        umbral = pm["banda_neutra"][1] * meta
        exceso = max(0.0, kwh - umbral)
        factor = pm["recargo"][str(estrato)]
        esperado = factor * (marginal or 0) * exceso
        # La factura muestra la meta con un decimal: dejo margen por ese redondeo.
        margen_kwh = 0.05 * dias * pm["banda_neutra"][1]
        margen_cop = factor * (marginal or 0) * margen_kwh + _tolerancia(esperado)
        if exceso > margen_kwh and marginal:
            otro = 0.5 if factor == 0.3 else 0.3
            texto = (f"Te pasaste de tu meta: {_n(kwh)} kWh contra un tope de {_n(umbral, 0)} kWh ({_n(meta_dia)} kWh/día × {dias} días + 10 %). "
                     f"Para estrato {estrato} el recargo es de {int(factor * 100)} % sobre los {_n(exceso, 1)} kWh de más: unos {_cop(esperado)}.")
            if recargo is None:
                hallazgo(INFO, "meta", texto + " No me pasaste el recargo que cobra la factura.")
            elif recargo - esperado > margen_cop:
                extra = recargo - esperado
                pista = ""
                if con_pliego and _cerca(recargo, otro * marginal * exceso):
                    pista = f" La cifra coincidiría con un recargo de {int(otro * 100)} %, el de estratos {'4 a 6' if otro == 0.5 else '1 a 3'}."
                hallazgo(grave, "meta", texto + f" La factura cobra {_cop(recargo)}: una posible diferencia de {_cop(extra)}.{pista}", extra,
                         reclamo=f"El recargo por la meta de consumo ({res}) debería ser de unos {_cop(esperado)}: {int(factor * 100)} % sobre "
                                 f"{_n(exceso, 1)} kWh por encima del 110 % de mi meta, para estrato {estrato}. Se facturan {_cop(recargo)}.")
            elif esperado - recargo > margen_cop:
                hallazgo(INFO, "meta", texto + f" Te cobran {_cop(recargo)}, menos de lo que calculé; puede ser por el tope que fija la resolución.")
            else:
                hallazgo(INFO, "meta", texto + " El recargo cuadra.")
        elif recargo and kwh > umbral - margen_kwh:
            hallazgo(INFO, "meta", f"Estás justo en el tope de tu meta ({_n(kwh)} kWh contra {_n(umbral, 1)} kWh) y te cobran un recargo de "
                     f"{_cop(recargo)}. Por el redondeo de la meta en la factura no puedo decir si está bien.")
        elif recargo and not marginal:
            hallazgo(REVISAR, "meta", f"Te cobran un recargo de {_cop(recargo)}. Pásame la tarifa por kWh para revisarlo.")
        elif recargo:
            hallazgo(grave, "meta", f"Te cobran un recargo de {_cop(recargo)}, pero no pasaste el 110 % de tu meta "
                     f"({_n(kwh)} kWh contra {_n(umbral, 0)} kWh).", recargo,
                     reclamo=f"Se factura un recargo de {_cop(recargo)} por la meta de consumo, pero mi consumo ({_n(kwh)} kWh) "
                             f"no supera el 110 % de mi meta ({_n(umbral, 0)} kWh).")
        elif kwh < pm["banda_neutra"][0] * meta:
            hallazgo(INFO, "meta", f"Consumiste menos del 90 % de tu meta ({_n(meta, 0)} kWh). Ese ahorro puede darte un incentivo: "
                     "según la guía del programa que publicó Enel, llega como saldo a favor en la factura siguiente y sale de lo que se "
                     "recoge en recargos, así que su valor no se puede saber antes.")
        return esperado

    # ------------------------------------------------------------------ salida
    def _armar(self, h, comprobado, nombre, emp, mes, mes_usado, estrato, prop, dias, kwh, tar, esperado, otros, adicionales, cs,
               marginal, recargo_esperado) -> dict[str, Any]:
        h.sort(key=lambda x: _ORDEN[x["gravedad"]])
        alertas = [x for x in h if x["gravedad"] == ALERTA]
        de_mas = sum(x.get("diferencia_cop", 0) for x in alertas)
        energia_ok = bool(tar) and "valor_energia" in comprobado and not any(
            x["gravedad"] != INFO and x["tipo"] in _TIPOS_ENERGIA for x in h)
        if alertas:
            veredicto = ALERTA
        elif any(x["gravedad"] == REVISAR for x in h):
            veredicto = REVISAR
        elif energia_ok:
            veredicto = "cuadra"
        elif not tar:
            veredicto = "sin_pliego"
        else:
            veredicto = "incompleto"
        res: dict[str, Any] = {
            "veredicto": veredicto,
            "resumen": self._resumen(veredicto, de_mas, adicionales, round(esperado["neto"]) if esperado else None, energia_ok, comprobado, mes,
                                   any(x["gravedad"] == REVISAR and x["tipo"] in _TIPOS_ENERGIA for x in h)),
            "comprobado": comprobado,
            "energia_bien_cobrada": energia_ok,
            "posible_cobro_de_mas_cop": round(de_mas),
            "productos_adicionales_al_ano_cop": round(adicionales * 12),
            "hallazgos": h,
            "factura": {"empresa": nombre, "mes_tarifa": mes, "pliego_usado": mes_usado if tar else None, "estrato": estrato,
                        "propiedad_activos": prop, "dias": dias, "consumo_kwh": kwh},
            "otros_cobros": otros,
            "ahorro": self._ahorro(kwh, estrato, tar, esperado["cs"] if esperado else cs, marginal, adicionales, recargo_esperado),
        }
        if esperado and tar:
            res["energia_segun_pliego_cop"] = round(esperado["neto"])
            res["subsidio_segun_pliego_cop"] = round(esperado["subsidio"])
            res["contribucion_segun_pliego_cop"] = round(esperado["contribucion"])
            res["a_donde_va_tu_plata"] = self._desglose(kwh, tar)
            res["fuente"] = {"pliego": tar["fuente"], "transcrito": tar["leido"], "pagina": self.t.empresa(emp)["pagina_tarifas"]}
        if alertas:
            res["texto_reclamo"] = self._reclamo(nombre, mes, alertas)
        res["texto_para_compartir"] = self._compartir(res)
        res["aviso"] = ("Proyecto abierto y no oficial de Isnos AI, sin relación con Enel ni EPM. Las tarifas son una transcripción con fecha "
                        "de los pliegos públicos: el PDF oficial manda. No es asesoría legal.")
        return res

    def _resumen(self, veredicto, de_mas, adicionales, energia, energia_ok, comprobado, mes, revisar_energia=False) -> str:
        if veredicto == ALERTA:
            p = (f"Encontré una posible diferencia de {_cop(de_mas)} en esta factura, para revisar con la empresa." if de_mas
                 else "Encontré algo que vale la pena preguntarle a la empresa.")
        elif energia_ok:
            p = "La energía está bien cobrada según el pliego publicado."
        elif veredicto == "sin_pliego":
            p = (f"No tengo el pliego de {mes}, así que no puedo decir si la tarifa es la correcta. "
                 + ("Las cuentas de la factura cuadran entre sí." if "valor_energia" in comprobado else ""))
        elif veredicto == REVISAR and revisar_energia:
            p = "Hay algo en el cobro de la energía que conviene revisar antes de pagar."
        elif veredicto == REVISAR:
            p = "No vi errores claros en la energía, pero hay cosas para revisar."
        else:
            coincide = [x for x in ("tarifa", "lecturas", "meta") if x in comprobado]
            p = (f"Según el pliego, esa energía debería costar {_cop(energia)}. " if energia is not None else "")
            if coincide:
                p += {"tarifa": "La tarifa por kWh coincide", "lecturas": "Las lecturas cuadran", "meta": "La meta cuadra"}[coincide[0]] + ". "
            p += "Pásame el valor de la energía de la factura para revisarla completa."
        if adicionales:
            p += f" Además pagas {_cop(adicionales)} al mes en productos que no son energía."
        return p.strip()

    def _ahorro(self, kwh, estrato, tar, cs_usado, marginal, adicionales, recargo_esperado) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if adicionales:
            out["quitar_productos_adicionales_al_ano_cop"] = round(adicionales * 12)
        if tar:
            ahorro_10 = self._energia(kwh, tar, cs_usado)["neto"] - self._energia(0.9 * kwh, tar, cs_usado)["neto"]
            out["consumir_10_por_ciento_menos_al_ano_cop"] = round(ahorro_10 * 12)
        elif marginal:
            out["consumir_10_por_ciento_menos_al_ano_cop"] = round(0.10 * kwh * marginal * 12)
        if tar and estrato <= 3 and kwh > cs_usado:
            out["kwh_sobre_subsistencia"] = round(kwh - cs_usado, 1)
            out["bajar_a_subsistencia_al_mes_cop"] = round((kwh - cs_usado) * tar["cu"])
            out["nota"] = f"Los kWh por encima de {_n(cs_usado, 0)} se pagan sin subsidio, a tarifa plena."
        if recargo_esperado:
            out["evitar_recargo_meta_al_mes_cop"] = round(recargo_esperado)
        return out

    @staticmethod
    def _reclamo(empresa: str, mes: str, alertas: list[dict[str, Any]]) -> str:
        lineas = "\n".join(f"{i}. {a.get('para_el_reclamo', a['mensaje'])}" for i, a in enumerate(alertas, 1))
        return (
            f"Señores {empresa}:\n\n"
            f"Presento reclamo sobre la factura de energía de {mes} de la cuenta [escribe aquí tu número de cuenta]. "
            "Al comparar la factura con el pliego tarifario que ustedes publicaron encontré lo siguiente:\n\n"
            f"{lineas}\n\n"
            "Solicito revisar la factura, enviarme el detalle del cálculo y, si corresponde, reliquidarla y devolver o abonar lo cobrado de más. "
            "Les pido también confirmar qué valor debo pagar mientras resuelven el reclamo.\n\n"
            "Atentamente,\n[tu nombre]"
        )

    @staticmethod
    def _compartir(r: dict[str, Any]) -> str:
        lineas = [f"⚡ Revisé mi factura de luz de {r['factura']['empresa']} con IA."]
        if r["posible_cobro_de_mas_cop"]:
            lineas.append(f"🔎 Encontré una posible diferencia de {_cop(r['posible_cobro_de_mas_cop'])} para revisar con la empresa.")
        elif r["energia_bien_cobrada"]:
            lineas.append("✅ La energía está bien cobrada.")
        if r["productos_adicionales_al_ano_cop"]:
            lineas.append(f"💸 Pago {_cop(r['productos_adicionales_al_ano_cop'])} al año en cosas que no son energía.")
        if r.get("a_donde_va_tu_plata"):
            top = r["a_donde_va_tu_plata"][:2]
            lineas.append("📊 De cada peso, " + " y ".join(f"{_n(d['porcentaje'], 0)} % va a {d['que_es'].split(' (')[0].lower()}" for d in top) + ".")
        lineas.append(f"Revisa la tuya; solo pide números: {PAGINA} · {FIRMA} · Proyecto no oficial")
        return "\n".join(lineas)
