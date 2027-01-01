# ⚡ ¿Te cobraron bien la luz? · MCP

**Pásale a Claude los números de tu factura de Enel o EPM. Te dice si la energía está bien cobrada según el pliego tarifario del mes que la empresa publica, qué cobros no son energía y cuánto te puedes ahorrar.**

*Give Claude the numbers on your Enel or EPM electricity bill (Colombia). It checks them against the regulated tariffs each company publishes monthly, flags charges that aren't electricity, and drafts a complaint if something is off. English below.*

![Demo](demo/demo.gif)

> ⚠️ Proyecto abierto y **no oficial**, sin relación con Enel Colombia ni con EPM. Sus nombres se usan solo para decir de dónde vienen las tarifas; no se usan sus logos. Las tarifas son una transcripción con fecha de los pliegos públicos y pueden tener errores: **el PDF oficial y tu factura mandan**. No es asesoría legal. Las facturas de ejemplo son inventadas.

**[Pruébalo en el navegador](https://luz.isnosai.com)** sin instalar nada · **[Ver una conversación de ejemplo](docs/conversacion-ejemplo.md)**

---

## Español

### Qué revisa

```
Tú:     ¿Me están cobrando bien la luz? (foto de la factura, con nombre y dirección tapados)
Claude: La energía está bien cobrada: las lecturas dan los 188 kWh, la tarifa es la del
        pliego de diciembre para estrato 3 y te descontaron el subsidio.
        Pero pagas $21.400 al mes en un seguro y una asistencia que no son energía:
        $256.800 al año. Si no los pediste, puedes pedir que los quiten.
```

- **Lecturas:** que el consumo cobrado sea la lectura actual menos la anterior (por el factor del medidor). Avisa si el consumo fue estimado.
- **Tarifa de tu estrato:** que la tarifa por kWh sea la del pliego del mes para tu estrato y la propiedad de las redes. Si coincide con la de otro estrato, lo dice.
- **Subsidio o contribución:** estratos 1 a 3 tienen subsidio en los primeros 130 kWh (173 bajo 1.000 m de altura); 4 paga tarifa plena; 5 y 6 pagan 20 % de contribución.
- **Meta de consumo:** desde septiembre de 2026 (Resolución CREG 101 120 de 2026, según la [guía del programa que publicó Enel](https://www.enel.com.co/content/dam/enel-co/meta-de-consumo/QA_INCENTIVO_USO_EFICIENTE_DE_ENERG%C3%8DA_EL%C3%89CTRICA.pdf)), si pasas del 110 % de tu meta hay un recargo de 30 % (estratos 1 a 3) o 50 % (4 a 6) solo sobre lo que pasa. Revisa que esté bien calculado. El programa dura seis meses salvo prórroga.
- **Cobros que no son energía:** seguros, asistencias, créditos, suscripciones. Los separa de los servicios municipales (aseo, alumbrado), la mora, los ajustes y la opción tarifaria, y explica qué hacer con cada uno.
- **A dónde va cada peso:** generación, transmisión, distribución, comercialización, pérdidas y restricciones.
- **Borrador de reclamo:** si encuentra un posible error, lo redacta en primera persona y deja el número de cuenta para que lo escribas tú.

Antes de marcar una posible diferencia busca explicaciones inocentes: subsistencia prorrateada por días, subsidio o contribución que ya venían en el valor, municipio bajo 1.000 m, un factor del medidor, el redondeo de la meta y, si le pasas la tarifa por kWh, la de un mes vecino. Si no tiene el pliego del mes, lo dice y solo revisa que las cuentas cuadren entre sí. Una «alerta» es una diferencia para preguntarle a la empresa, no la prueba de un error.

### ¿Cuánto debería gastar mi casa?

La demo y la herramienta `estimar_consumo_hogar` calculan cuántos kWh al mes debería gastar una casa según el municipio, el estrato, cuántas personas viven y qué aparatos tienen, y cuánto costaría esa energía con la tarifa del mes. Si le das el consumo de tu factura, te dice si está en un rango razonable.

- **Municipio:** define la empresa, el clima (frío, templado o cálido) y si el subsidio llega a 130 o a 173 kWh. Trae 26 municipios de Cundinamarca y Antioquia; para otro, pides la empresa y la altitud.
- **Nevera:** consumo por tamaño, edad y clima de las tablas 19 y 21 del estudio de [UPME y BID de 2025](https://docs.upme.gov.co/Documents/Coop_internacional/Climatizacion_refrigeracion_Colombia_2025/2/Volumen_2.pdf).
- **Ducha, plancha, televisor, microondas, licuadora, calentador y aire:** horas de uso por persona o por hogar y por ciudad del estudio de [UPME y Universidad Nacional](https://docs.upme.gov.co/DemandayEficiencia/Doc_Hemeroteca/Consumo_Final_Energia_UN_2006.pdf).
- **Bombillos, televisores LED y lavadora:** [balance de energía útil de la UPME](https://www1.upme.gov.co/DemandayEficiencia/Documents/Balance_energia_util/BEU-Residencial.pdf).
- **Computador, router, freidora, secadora y otros:** valor de placa típico, marcado como tal para que lo cambies por el de tu equipo.

Cada aparato devuelve su fórmula y su fuente. Es una estimación con un margen aproximado de ±20 %: sirve para saber si un consumo es razonable y qué te ahorra más (LED, nevera eficiente, duchas más cortas), no para reclamar.

### Privacidad

- La herramienta **solo recibe números y conceptos de cobro**. No tiene campos para nombre, dirección, cédula ni número de cuenta; si alguien los pasa de más, los ignora.
- Los conceptos de cobro se devuelven tal como llegan, con los números largos y los correos tapados. Escribe solo el nombre del cobro, por ejemplo «Seguro hogar».
- **No guarda nada y no se conecta a internet.** La demo web corre en tu navegador: carga Python (Pyodide) desde jsDelivr y lo que escribes no sale de tu computador.
- Si le pasas una foto de la factura a Claude, esa foto sí la ve el modelo: tapa tu nombre, dirección y número de cuenta antes, o escribe solo los números.

### Herramientas

| Herramienta | Para qué |
|---|---|
| `revisar_factura` | Revisa una factura: veredicto, hallazgos, a dónde va cada peso, ahorro y borrador de reclamo. |
| `calcular_energia` | Cuánto debería costar un consumo según el pliego, p. ej. "¿cuánto pagaría con 150 kWh?". |
| `estimar_consumo_hogar` | Cuántos kWh debería gastar una casa según municipio, estrato, personas y aparatos, cuánto costaría y qué ahorra más. |
| `ver_aparatos_y_municipios` | Los aparatos que sabe calcular, con sus supuestos y fuentes, y los municipios con empresa, altitud y clima. |
| `ver_tarifas` | Tarifas por kWh de un mes, por estrato y propiedad de las redes, con el enlace al PDF oficial. |
| `ver_factura_de_prueba` | Tres facturas inventadas para probar sin usar una real. |

También trae el prompt `revisar_mi_factura` y los recursos `factura-luz://tarifas` y `factura-luz://como-leer-la-factura`.

### Instalación

Necesitas Python 3.10 o más reciente. Con [uv](https://docs.astral.sh/uv/) no hay que instalar nada más.

**Claude Desktop:** abre *Configuración → Desarrollador → Editar configuración* y agrega:

```json
{
  "mcpServers": {
    "factura-luz": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/isnosai/mcp-factura-luz", "isnos-mcp-factura-luz"]
    }
  }
}
```

Si Claude Desktop no lo arranca (pasa en macOS cuando no encuentra `uvx`), cambia `"uvx"` por la ruta completa que te da `which uvx`.

**Claude Code:**

```bash
claude mcp add factura-luz -- uvx --from git+https://github.com/isnosai/mcp-factura-luz isnos-mcp-factura-luz
```

**Probarlo en la terminal, sin cliente MCP:**

```bash
uvx --from git+https://github.com/isnosai/mcp-factura-luz factura-luz-demo --ejemplo epm-meta
uvx --from git+https://github.com/isnosai/mcp-factura-luz factura-luz-demo --empresa enel --estrato 3 --mes 2026-12 --kwh 188 --valor 200173 --subsidio 20763
```

### De dónde salen las tarifas

| Empresa | Mercado | Meses incluidos | Fuente |
|---|---|---|---|
| Enel Colombia | Bogotá y Cundinamarca | junio y agosto a diciembre de 2026 | [Página de tarifas de Enel](https://www.enel.com.co/en/people/energy-rates.html), un PDF por mes |
| EPM | Antioquia | enero y septiembre a diciembre de 2026 | [Página de tarifas de EPM](https://www.epm.com.co/clientesyusuarios/energia/tarifas-energia/), un PDF por mes |

Las dos empresas publican el pliego de cada mes hacia el día 16 a 19. Cada mes está transcrito en `src/factura_luz/data/tarifas.json` con el enlace a su PDF y la fecha en que se transcribió. Las pruebas revisan que cada pliego cuadre por dentro (los componentes suman el costo unitario, estrato 3 es 15 % menos, estratos 5 y 6 son 20 % más), lo que atrapa la mayoría de errores al copiar. Los pliegos son públicos; aun así, si alguna empresa pide que no se usen, se quitan.

### Contribuir

Se buscan pliegos de más meses y de otras empresas (Air-e, Afinia, Celsia, EMCALI…). Agrega el mes en `tarifas.json` con su fuente y corre `pip install -e . pytest anyio && pytest`. Probado con el SDK oficial de MCP para Python 1.30 y 2.3.

---

## English

**Factura de Luz** is an open-source [Model Context Protocol](https://modelcontextprotocol.io) server that audits residential electricity bills from Enel Colombia (Bogotá) and EPM (Medellín) against the regulated tariff sheets both companies publish every month. Give it the numbers on the bill and it checks:

- metered consumption versus the two readings (and meter factor), and estimated readings,
- the per-kWh tariff for the household's *estrato* (socio-economic tier) and network ownership,
- the subsidy on the first 130 kWh for tiers 1–3 (173 kWh below 1,000 m altitude) and the 20 % contribution for tiers 5–6,
- the surcharge of the 2026 consumption-goal programme (CREG Resolution 101 120 of 2026: 30 % or 50 % on the kWh above 110 % of the household goal),
- non-electricity charges billed alongside (insurance, assistance plans, credit instalments), annualised.

It also estimates what a household *should* use: given the town (which sets the utility, climate band and subsidised block), tier, number of people and appliances, it returns kWh per month per appliance, the expected cost at the month's tariff and the biggest savings. Appliance figures come from UPME studies (fridges by size, age and climate from UPME–IDB 2025; hours of use by city from UPME–Universidad Nacional; lighting, TVs and washers from UPME's useful-energy balance) or typical nameplate values, each labelled with its source. It is an estimate with a rough ±20 % margin, not grounds for a complaint.

It explains where each peso goes (generation, transmission, distribution, retail, losses, constraints) and drafts a first-person complaint when it finds a likely error. Before raising an alert it tests innocent explanations (neighbouring month's tariff, day-prorated subsistence, subsidy already netted, low-altitude town, meter factor).

**Privacy:** the tool only receives numbers and charge labels; it has no fields for name, address, ID or account number and ignores extra fields, masks long digit runs and emails in labels, stores nothing and makes no network calls. The web demo runs in the browser (Pyodide, loaded from jsDelivr); nothing typed leaves the device. An “alert” is a discrepancy worth asking the company about, not proof of an error.

**Install in Claude Desktop** with the JSON config above (`uvx --from git+https://github.com/isnosai/mcp-factura-luz isnos-mcp-factura-luz`). Python 3.10+. Tested with the official MCP Python SDK 1.30 and 2.3.

**Disclaimer:** unofficial and non-commercial, not affiliated with Enel Colombia or EPM; their names are used only to describe the data source. Tariffs are a dated transcription of public PDFs and may contain errors; the official PDF and the bill prevail. Not legal advice. Sample bills are made up.

Built by [Isnos AI](https://isnosai.com) · MIT License
