"""Parte del Integrante 2 — Agente 3: Rutas y cobro.

Todo lo de esta parte vive en esta carpeta:

    taxiandes/rutas/
    ├── __init__.py   las tools que usa el orquestador (este archivo)
    ├── calculo.py    ordenar_carreras, calcular_cobro, cotizar_viaje (grafo + fuerza bruta)
    ├── reglas.py     valores del tarifario y del reglamento, leídos de base_conocimiento/
    ├── mapa.py       mapa folium de la ruta
    └── comparar.py   escenario de la agenda y comparación obligatoria

Uso desde el orquestador:
    from taxiandes.rutas import ordenar_carreras, calcular_cobro, cotizar_viaje

Desde la terminal (carpeta Equipo_3_TaxiAndes/):
    python -m taxiandes.rutas.comparar
    python -m unittest tests.test_rutas_cobro -v

Documentación: docs/rutas_y_cobro.md
"""
from .calculo import (
    calcular_cobro,
    calcular_cobro_detalle,
    cotizar_viaje,
    cotizar_viaje_detalle,
    ordenar_carreras,
    ordenar_carreras_detalle,
)

TOOLS = [ordenar_carreras, calcular_cobro, cotizar_viaje]

__all__ = ["TOOLS", "calcular_cobro", "calcular_cobro_detalle", "cotizar_viaje", "cotizar_viaje_detalle",
           "ordenar_carreras", "ordenar_carreras_detalle"]
