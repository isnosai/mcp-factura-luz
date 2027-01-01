# Conversación de ejemplo

Así se ve el MCP dentro de Claude. Las respuestas de Claude son un ejemplo de redacción; **las cifras salen de llamar de verdad a las herramientas** con los parámetros que se muestran. **Las facturas son inventadas.**

---

**Tú:** *(adjunta la foto de su factura de Enel, con el nombre y la dirección tapados)* ¿Me están cobrando bien la luz?

> 🔧 `revisar_factura(empresa="enel", estrato=3, mes_tarifa="2026-12", periodo_desde="2026-11-10", periodo_hasta="2026-12-10", lectura_anterior=10230, lectura_actual=10418, consumo_kwh=188, tarifa_kwh=1064.7513, valor_energia_cop=200173, subsidio_cop=20763, meta_kwh_dia=6.4, consumo_promedio_kwh=181, otros_cobros=[{"concepto": "Seguro hogar protegido", "valor_cop": 12900}, {"concepto": "Asistencia eléctrica 24 horas", "valor_cop": 8500}], total_a_pagar_cop=200810)`

**Claude:** La energía está bien cobrada: las lecturas dan los 188 kWh que te cobran, la tarifa es la del pliego de diciembre de Enel para estrato 3 y te descontaron el subsidio de los primeros 130 kWh.

Lo que sí puedes revisar son dos cobros que no son energía: el **seguro hogar protegido** ($12.900) y la **asistencia eléctrica 24 horas** ($8.500). Si se repiten cada mes son **$256.800 al año**. Si no los pediste, puedes pedirle a Enel que los quite.

De cada peso de la tarifa, el 39 % paga la energía que compra Enel, el 27 % las redes de Bogotá y casi el 14 % las restricciones, que eran menos del 1 % en agosto. ¿Quieres que te diga cuánto bajaría la factura si consumes menos?

---

**Tú:** *(otra factura, de EPM)* Y esta de mi mamá en Medellín, que le llegó un recargo.

> 🔧 `revisar_factura(empresa="epm", estrato=2, mes_tarifa="2026-10", dias_facturados=31, lectura_anterior=88412, lectura_actual=88627, consumo_kwh=215, tarifa_kwh=991.29, valor_energia_cop=213127, subsidio_cop=59472, meta_kwh_dia=5.2, recargo_meta_cop=18676, otros_cobros=[{"concepto": "Aseo", "valor_cop": 28450}], total_a_pagar_cop=200781)`

**Claude:** El recargo no me cuadra. Tu mamá se pasó de su meta: consumió 215 kWh y el tope era 177 kWh (5,2 kWh al día por 31 días, más 10 %). Para estrato 2 el recargo es de 30 % sobre los 37,7 kWh de más, unos **$11.206**, pero la factura cobra **$18.676**: una diferencia de unos **$7.470** que vale la pena preguntarle a EPM. La cifra coincidiría con un recargo de 50 %, el de los estratos 4 a 6.

Te dejo un borrador de reclamo para EPM; solo falta el número de cuenta:

> Presento reclamo sobre la factura de energía de 2026-10 de la cuenta [escribe aquí tu número de cuenta]. […] El recargo por la meta de consumo (CREG 101 120 de 2026) debería ser de unos $11.206: 30 % sobre 37,7 kWh por encima del 110 % de mi meta, para estrato 2. Se facturan $18.676. […]

Si baja a 177 kWh el próximo mes, se ahorra el recargo; y como los kWh por encima de 130 se pagan sin subsidio, bajar a 130 le ahorraría unos $84.260 al mes.

*Proyecto no oficial; el PDF de EPM y la factura mandan. No es asesoría legal.*
