# Se ejecuta dentro de Pyodide (navegador). Usa el revisor real del paquete factura_luz.
import json
from factura_luz.hogar import Hogar
from factura_luz.revisor import Revisor

_R = Revisor()
_H = Hogar(_R)


def revisar(params_json: str) -> str:
    p = {k: v for k, v in json.loads(params_json).items() if v not in (None, "", [])}
    if "consumo_kwh" not in p:
        return json.dumps({"error": "Escribe el consumo en kWh que cobra la factura."}, ensure_ascii=False)
    try:
        return json.dumps(_R.revisar(**p), ensure_ascii=False)
    except (ValueError, TypeError) as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


def meses() -> str:
    return json.dumps({e: _R.t.meses(e) for e in ("enel", "epm")})


def estimar(params_json: str) -> str:
    p = {k: v for k, v in json.loads(params_json).items() if v not in (None, "")}
    try:
        return json.dumps(_H.estimar(**p), ensure_ascii=False)
    except (ValueError, TypeError) as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


def catalogo() -> str:
    return json.dumps({**_H.catalogo(), "municipios": _H.municipios()}, ensure_ascii=False)
