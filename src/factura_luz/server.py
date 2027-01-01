"""Servidor MCP: revisa la factura de luz de Enel o EPM contra las tarifas publicadas.

Proyecto abierto y no comercial de Isnos AI. No está afiliado a Enel Colombia ni a EPM.
No guarda nada, no se conecta a internet y no recibe datos personales: solo números.
"""

from __future__ import annotations

import json
from importlib import resources
from typing import Annotated, Any, Literal

from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

try:  # SDK oficial de MCP 2.x
    from mcp.server.mcpserver import MCPServer as _Servidor
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Servidor
    from mcp.server.fastmcp.exceptions import ToolError

from .hogar import Hogar
from .revisor import Revisor, _mes_de
from .tarifas import COMPONENTES, Tarifas, normalizar_empresa

INSTRUCCIONES = """\
Revisa facturas de luz residenciales de Enel (Bogotá y Cundinamarca) y EPM (Antioquia) contra el
pliego tarifario que cada empresa publica cada mes.

Privacidad: antes de que la persona comparta su factura, sugiérele tapar nombre, dirección, número
de cuenta (NIC) y código de barras, o escribir solo los números. Pasa a revisar_factura solo números
y conceptos de cobro. Nunca pases nombre, dirección, cédula, número de cuenta, código de barras,
teléfono ni correo: la herramienta no los necesita y no tiene dónde recibirlos.

- Lee de la factura: empresa, estrato, mes, periodo o días, lecturas anterior y actual, factor,
  consumo en kWh, tarifa por kWh, valor de la energía, subsidio o contribución, meta diaria y
  recargo (si aparecen), consumo promedio y cada otro cobro con su valor.
- Si no sabes algo, no lo inventes: déjalo vacío. Obligatorios: empresa, estrato, consumo y mes.
  Para una revisión útil pasa también valor_energia_cop, tarifa_kwh, subsidio o contribución y lecturas.
- Pregunta el municipio si no es Bogotá o Medellín: bajo 1.000 m de altura cambia el subsidio.
- Los hallazgos 'alerta' son posibles errores, no certezas: dilo así.
- Muestra primero el veredicto y el resumen. Explica cada hallazgo en palabras simples.
- Si hay alertas, ofrece el texto_reclamo; la persona lo completa con su cuenta y lo envía ella.
- Para '¿cuánto debería pagar?' o '¿es normal mi consumo?', usa estimar_consumo_hogar con municipio,
  estrato, personas y los aparatos que la persona tenga. Pregunta por los que más gastan: nevera (tamaño
  y edad), ducha eléctrica, calentador, aire acondicionado y carro eléctrico. Es una estimación, no
  sirve para reclamar; si trae su consumo real, compáralo con consumo_factura_kwh.
- Aclara que el proyecto no es oficial y que el PDF de la empresa manda. No es asesoría legal.
"""

servidor = _Servidor("factura-luz", instructions=INSTRUCCIONES)

SOLO_LECTURA = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)
Empresa = Literal["enel", "epm"]
Propiedad = Literal["operador", "compartida", "cliente"]
PROPIEDAD_DESC = ("De quién son el transformador y las redes que llegan a tu casa. En casi todas las casas son de la empresa: "
                  "'operador'. Solo cambia si la factura dice propiedad compartida o del cliente.")

_estado: dict[str, Any] = {}


def _revisor() -> Revisor:
    if "r" not in _estado:
        _estado["r"] = Revisor(Tarifas.cargar())
    return _estado["r"]


def _hogar() -> Hogar:
    if "h" not in _estado:
        _estado["h"] = Hogar(_revisor())
    return _estado["h"]


def _ejemplos() -> dict[str, Any]:
    return json.loads(resources.files("factura_luz.data").joinpath("ejemplos.json").read_text(encoding="utf-8"))


class OtroCobro(BaseModel):
    concepto: str = Field(max_length=80, description="Cómo aparece el cobro, p. ej. 'Seguro hogar' o 'Aseo'. Sin números de cuenta.")
    valor_cop: float = Field(description="Valor en pesos de este mes.")


@servidor.tool(title="Revisar mi factura de luz", annotations=SOLO_LECTURA)
def revisar_factura(
    empresa: Annotated[Empresa, Field(description="'enel' (Bogotá y Cundinamarca, antes Codensa) o 'epm' (Antioquia).")],
    estrato: Annotated[int, Field(ge=1, le=6, description="Estrato que aparece en la factura.")],
    consumo_kwh: Annotated[float, Field(ge=0, le=100000, description="Consumo que cobra la factura, en kWh.")],
    mes_tarifa: Annotated[str | None, Field(description="Mes del pliego que aplica la factura, AAAA-MM: normalmente el mes de expedición. Si no lo sabes, pasa fecha_expedicion.")] = None,
    fecha_expedicion: Annotated[str | None, Field(description="Fecha de expedición, AAAA-MM-DD o DD/MM/AAAA.")] = None,
    periodo_desde: Annotated[str | None, Field(description="Fecha de la lectura anterior (inicio del periodo), AAAA-MM-DD o DD/MM/AAAA.")] = None,
    periodo_hasta: Annotated[str | None, Field(description="Fecha de la lectura actual (fin del periodo), AAAA-MM-DD o DD/MM/AAAA. Los días son la resta de las dos fechas.")] = None,
    dias_facturados: Annotated[int | None, Field(ge=1, le=120, description="Días facturados, si la factura los dice.")] = None,
    propiedad_activos: Annotated[Propiedad, Field(description=PROPIEDAD_DESC)] = "operador",
    bajo_1000_msnm: Annotated[bool, Field(description="True si el municipio está a menos de 1.000 m de altura (p. ej. Girardot). Bogotá y Medellín: False.")] = False,
    lectura_anterior: Annotated[float | None, Field(description="Lectura anterior del medidor.")] = None,
    lectura_actual: Annotated[float | None, Field(description="Lectura actual del medidor.")] = None,
    factor_multiplicacion: Annotated[float, Field(gt=0, description="Factor del medidor; casi siempre 1.")] = 1,
    lectura_estimada: Annotated[bool, Field(description="True si la factura dice que el consumo es estimado o promedio porque no leyeron el medidor.")] = False,
    tarifa_kwh: Annotated[float | None, Field(description="Tarifa o costo unitario por kWh que muestra la factura.")] = None,
    valor_energia_cop: Annotated[float | None, Field(description="Lo que cobran por la energía tal como sale en la línea de consumo. Si el subsidio o la contribución salen en líneas aparte, pásalos en sus campos; si no salen aparte, déjalos vacíos.")] = None,
    subsidio_cop: Annotated[float | None, Field(ge=0, description="Descuento por subsidio (estratos 1 a 3), como número positivo.")] = None,
    contribucion_cop: Annotated[float | None, Field(ge=0, description="Contribución (estratos 5 y 6), si viene aparte.")] = None,
    meta_kwh_dia: Annotated[float | None, Field(ge=0, description="Meta de consumo diaria que muestra la factura desde septiembre de 2026.")] = None,
    recargo_meta_cop: Annotated[float | None, Field(ge=0, description="Recargo por pasarse de la meta, si aparece.")] = None,
    consumo_promedio_kwh: Annotated[float | None, Field(ge=0, description="Consumo promedio de los meses anteriores que muestra la factura.")] = None,
    otros_cobros: Annotated[list[OtroCobro] | None, Field(max_length=30, description="Los demás cobros de la factura: seguros, aseo, alumbrado, intereses, ajustes, saldo anterior… Sin subsidio, contribución ni recargo, que tienen su campo.")] = None,
    total_a_pagar_cop: Annotated[float | None, Field(ge=0, description="Total a pagar.")] = None,
) -> dict[str, Any]:
    """Compara una factura de luz residencial de Enel o EPM con el pliego tarifario publicado: lecturas,
    tarifa, subsidio o contribución, recargo por la meta de consumo y cobros que no son energía. Devuelve
    un veredicto (alerta, revisar, cuadra, incompleto o sin_pliego), los hallazgos, a dónde va cada peso,
    cuánto se puede ahorrar y, si hay alertas, un borrador de reclamo. Mínimo útil: empresa, estrato, mes,
    consumo_kwh y valor_energia_cop. Solo recibe números: no pases datos personales."""
    try:
        return _revisor().revisar(
            empresa=empresa, estrato=estrato, consumo_kwh=consumo_kwh, mes_tarifa=mes_tarifa, fecha_expedicion=fecha_expedicion,
            periodo_desde=periodo_desde, periodo_hasta=periodo_hasta, dias_facturados=dias_facturados,
            propiedad_activos=propiedad_activos, bajo_1000_msnm=bajo_1000_msnm, lectura_anterior=lectura_anterior,
            lectura_actual=lectura_actual, factor_multiplicacion=factor_multiplicacion, lectura_estimada=lectura_estimada,
            tarifa_kwh=tarifa_kwh, valor_energia_cop=valor_energia_cop, subsidio_cop=subsidio_cop, contribucion_cop=contribucion_cop,
            meta_kwh_dia=meta_kwh_dia, recargo_meta_cop=recargo_meta_cop, consumo_promedio_kwh=consumo_promedio_kwh,
            otros_cobros=[c.model_dump() for c in otros_cobros or []], total_a_pagar_cop=total_a_pagar_cop,
        )
    except ValueError as e:
        raise ToolError(str(e)) from e


@servidor.tool(title="Calcular cuánto cuesta un consumo", annotations=SOLO_LECTURA)
def calcular_energia(
    empresa: Annotated[Empresa, Field(description="'enel' o 'epm'.")],
    mes: Annotated[str, Field(description="Mes del pliego, AAAA-MM. Usa ver_tarifas para ver cuáles hay.")],
    estrato: Annotated[int, Field(ge=1, le=6)],
    consumo_kwh: Annotated[float, Field(ge=0, le=100000)],
    propiedad_activos: Annotated[Propiedad, Field(description=PROPIEDAD_DESC)] = "operador",
    dias: Annotated[int | None, Field(ge=1, le=120, description="Días del periodo, para ver el caso de subsistencia prorrateada.")] = None,
    bajo_1000_msnm: Annotated[bool, Field(description="Municipio a menos de 1.000 m de altura.")] = False,
) -> dict[str, Any]:
    """Cuánto debería costar la energía de un consumo según el pliego, con subsidio o contribución y a dónde va
    cada peso. Sirve para preguntas como '¿cuánto pagaría si consumo 150 kWh?'. No incluye otros cobros."""
    try:
        return _revisor().calcular(empresa, mes, estrato, consumo_kwh, propiedad_activos, dias, bajo_1000_msnm)
    except ValueError as e:
        raise ToolError(str(e)) from e


class Aparato(BaseModel):
    id: str = Field(description="nevera, ducha, calentador, lavadora, secadora, plancha, bombillos, televisor, computador, "
                                "escritorio, router, microondas, licuadora, estufa, airfryer, ventilador, aire, secador, carro u otro.")
    cantidad: int = Field(1, ge=0, le=100)
    tamano: Literal["pequena", "mediana", "grande"] | None = Field(None, description="Solo nevera.")
    edad: Literal["eficiente", "menos_de_1", "1_a_5", "6_a_10", "11_a_15", "16_a_20", "mas_de_20"] | None = Field(
        None, description="Solo nevera: 'eficiente' si es nueva con etiqueta A o B; si no, los años que tiene.")
    tipo: Literal["led", "ahorrador", "incandescente"] | None = Field(None, description="Solo bombillos.")
    potencia_w: float | None = Field(None, ge=0, le=20000, description="Si la persona sabe la potencia de la placa.")
    horas_dia: float | None = Field(None, ge=0, le=24)
    horas_mes: float | None = Field(None, ge=0, le=720, description="Microondas y licuadora: horas al mes del hogar.")
    horas_persona_mes: float | None = Field(None, ge=0, le=200, description="Ducha y plancha: horas al mes por persona.")
    cargas_semana: float | None = Field(None, ge=0, le=50, description="Lavadora y secadora.")
    km_mes: float | None = Field(None, ge=0, le=20000, description="Carro eléctrico.")
    descripcion: str | None = Field(None, max_length=40, description="Solo para 'otro': qué aparato es, p. ej. consola.")


@servidor.tool(title="Estimar el consumo de un hogar", annotations=SOLO_LECTURA)
def estimar_consumo_hogar(
    estrato: Annotated[int, Field(ge=1, le=6)],
    personas: Annotated[int, Field(ge=1, le=30, description="Personas que viven en la casa.")],
    municipio: Annotated[str | None, Field(description="Municipio, p. ej. 'Bogotá', 'Medellín', 'Girardot'. Define empresa, clima y subsidio.")] = None,
    aparatos: Annotated[list[Aparato] | None, Field(description="Aparatos de la casa. Vacío: un hogar típico del clima.")] = None,
    empresa: Annotated[Empresa | None, Field(description="Solo si el municipio no está en la lista.")] = None,
    altitud_m: Annotated[float | None, Field(ge=0, le=4000, description="Solo si el municipio no está en la lista.")] = None,
    mes: Annotated[str | None, Field(description="Mes del pliego AAAA-MM. Vacío: el más reciente.")] = None,
    propiedad_activos: Annotated[Propiedad, Field(description=PROPIEDAD_DESC)] = "operador",
    consumo_factura_kwh: Annotated[float | None, Field(ge=0, le=100000, description="Consumo real de la factura, para compararlo.")] = None,
) -> dict[str, Any]:
    """Cuántos kWh al mes debería gastar una casa según sus aparatos y cuánto costaría esa energía con el pliego.
    Cada aparato trae su fórmula y su fuente (UPME o valor de placa típico). Es una estimación con margen de ±20 %:
    sirve para saber si un consumo es razonable y qué ahorra más, no para reclamar."""
    try:
        lista = [a.model_dump(exclude_none=True) for a in aparatos] if aparatos else None
        return _hogar().estimar(estrato, personas, municipio, empresa, altitud_m, lista, mes, propiedad_activos, consumo_factura_kwh)
    except ValueError as e:
        raise ToolError(str(e)) from e


@servidor.tool(title="Ver los aparatos y municipios", annotations=SOLO_LECTURA)
def ver_aparatos_y_municipios() -> dict[str, Any]:
    """Aparatos que sabe calcular, con sus supuestos y fuentes, y municipios con empresa, altitud y clima."""
    h = _hogar()
    return {**h.catalogo(), "municipios": h.municipios(), "aviso_municipios": h.d["municipios"]["aviso"]}


@servidor.tool(title="Ver tarifas publicadas", annotations=SOLO_LECTURA)
def ver_tarifas(
    empresa: Annotated[Empresa, Field(description="'enel' o 'epm'.")],
    mes: Annotated[str | None, Field(description="Mes AAAA-MM. Vacío: el más reciente que tengo.")] = None,
    estrato: Annotated[int | None, Field(ge=1, le=6, description="Solo este estrato.")] = None,
) -> dict[str, Any]:
    """Tarifas residenciales por kWh de un mes, por estrato y propiedad de las redes, con la fuente oficial."""
    t = _revisor().t
    emp = normalizar_empresa(empresa)
    meses = t.meses(emp)
    try:
        mes = _mes_de(mes, "mes") or meses[-1]
    except ValueError as e:
        raise ToolError(str(e)) from e
    m = t.mes(emp, mes)
    if not m:
        raise ToolError(f"No tengo el pliego de {mes}. Tengo: {', '.join(meses)}.")
    estratos = [estrato] if estrato else range(1, 7)
    tabla = []
    for e in estratos:
        fila: dict[str, Any] = {"estrato": e}
        for p in ("operador", "compartida", "cliente"):
            tar = t.tarifa(emp, mes, e, p)
            fila[p] = {"hasta_subsistencia": tar["hasta_cs"], "plena": tar["cu"], "con_contribucion": tar["con_contribucion"]}
        tabla.append(fila)
    return {
        "empresa": t.empresa(emp)["nombre"], "mes": mes, "meses_disponibles": meses, "tarifas_kwh": tabla,
        "componentes_cu_operador": {COMPONENTES[k]: m["cu"]["operador"][k] for k in COMPONENTES},
        "consumo_subsistencia_kwh_mes": t.subsistencia, "fuente": m["fuente"], "transcrito": m["leido"], "aviso": t.aviso,
    }


@servidor.tool(title="Ver una factura de prueba", annotations=SOLO_LECTURA)
def ver_factura_de_prueba(
    nombre: Annotated[Literal["enel-estrato-3", "enel-lectura", "epm-meta"] | None, Field(description="Cuál. Vacío: la lista.")] = None,
) -> dict[str, Any]:
    """Facturas inventadas para probar revisar_factura sin usar una real."""
    ej = _ejemplos()
    if not nombre:
        return {"aviso": ej["aviso"], "facturas": {k: v["titulo"] for k, v in ej["ejemplos"].items()}}
    return {"aviso": ej["aviso"], **ej["ejemplos"][nombre]}


@servidor.prompt(title="Revisar mi factura de luz")
def revisar_mi_factura(empresa: str = "Enel") -> str:
    """Pide revisar una factura de luz que vas a adjuntar."""
    return (
        f"Te voy a pasar mi factura de luz de {empresa}. Léela, pasa a revisar_factura solo los números y los cobros "
        "(sin mi nombre, dirección ni número de cuenta) y dime si está bien cobrada, qué puedo quitar y cuánto me ahorraría."
    )


@servidor.resource("factura-luz://tarifas", name="tarifas", mime_type="application/json")
def recurso_tarifas() -> str:
    """Pliegos tarifarios transcritos de Enel y EPM, con su fuente y fecha."""
    return json.dumps(_revisor().t.datos, ensure_ascii=False)


@servidor.resource("factura-luz://como-leer-la-factura", name="como-leer-la-factura", mime_type="text/markdown")
def recurso_guia() -> str:
    """Qué es cada parte de la factura y qué datos hacen falta para revisarla."""
    return resources.files("factura_luz.data").joinpath("guia.md").read_text(encoding="utf-8")


def main() -> None:
    servidor.run()


if __name__ == "__main__":
    main()
