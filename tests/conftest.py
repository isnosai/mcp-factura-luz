import json
from importlib import resources

import pytest

from factura_luz.revisor import Revisor
from factura_luz.tarifas import Tarifas


@pytest.fixture(scope="session")
def revisor():
    return Revisor(Tarifas.cargar())


@pytest.fixture(scope="session")
def ejemplos():
    return json.loads(resources.files("factura_luz.data").joinpath("ejemplos.json").read_text(encoding="utf-8"))["ejemplos"]
