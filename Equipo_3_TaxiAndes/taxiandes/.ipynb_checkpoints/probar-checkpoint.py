"""Prueba rápida de los agentes de Normativa y Lugares desde la terminal.

    python -m taxiandes.probar normativa "¿Cuánto es la carrera mínima en la noche?"
    python -m taxiandes.probar lugar "el parque"
    python -m taxiandes.probar parada "Av. Amazonas"
    python -m taxiandes.probar control        # casos de control del enunciado
"""
from __future__ import annotations

import json
import sys

from . import agente_lugares, agente_normativa

CONTROL = [
    ("normativa", "¿Cuánto es la carrera mínima en la noche?"),
    ("normativa", "¿Cuánto cuesta un Uber al aeropuerto?"),
    ("normativa", "¿Cuánto se cobra al aeropuerto a un adulto mayor? ¿Tiene descuento?"),
    ("lugar", "el parque"),
    ("lugar", "Parque La Carolina"),
    ("lugar", "Aeropuerto de Tababela"),
    ("parada", "la parada de la Av. Amazonas"),
]


def ejecutar(tipo: str, texto: str) -> None:
    print(f"\n### {tipo}: {texto}")
    if tipo == "normativa":
        print(agente_normativa.consultar_normativa.invoke({"pregunta": texto}))
    else:
        r = agente_lugares.buscar_lugar.invoke({"consulta": texto, "solo_paradas_taxi": tipo == "parada"})
        print(json.dumps(json.loads(r), ensure_ascii=False, indent=2))


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "control":
        for tipo, texto in CONTROL:
            ejecutar(tipo, texto)
    elif len(sys.argv) >= 3 and sys.argv[1] in ("normativa", "lugar", "parada"):
        ejecutar(sys.argv[1], " ".join(sys.argv[2:]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
