"""Valores del tarifario y del reglamento que usan las tools de cálculo.

Se LEEN de los documentos de base_conocimiento/ (no se escriben a mano en el
código): si la cooperativa cambia un valor en el .txt, las tools lo usan sin
tocar el código, y si el texto cambia de forma que un valor ya no se encuentra,
se lanza un error en vez de usar un número viejo. Así se cumple la regla del
enunciado: "los valores de la tarifa vienen de la normativa, no del modelo".

Cada valor guarda su cita ("Tarifario, sección 4") para mostrarla en los desgloses.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .. import config


@dataclass(frozen=True)
class Reglas:
    # Tarifario
    arranque: float
    valor_km_diurno: float
    valor_km_nocturno: float
    valor_minuto_espera: float
    inicio_diurno: int          # minutos desde 00:00
    inicio_nocturno: int
    minima_diurna: float
    minima_nocturna: float
    tarifa_aeropuerto: float
    recargo_terminal: float
    recargo_maleta_extra: float
    descuento: float            # 0.5 = 50 %
    edad_descuento: int
    redondeo: float             # 0.05 = 5 centavos
    costo_km_vacio: float
    # Reglamento
    max_carreras_agendadas: int
    tolerancia_recogida_min: int
    espera_max_min: int
    velocidad_centro: float
    velocidad_centro_pico: float
    franjas_pico: tuple[tuple[int, int], ...]
    velocidad_sur_valles: float
    velocidad_vias_rapidas: float
    max_pasajeros: int
    max_maletas_grandes: int


CITAS = {
    "arranque": "Tarifario, sección 2", "valor_km_diurno": "Tarifario, sección 2",
    "valor_minuto_espera": "Tarifario, sección 2", "valor_km_nocturno": "Tarifario, sección 3",
    "horario": "Tarifario, sección 3", "minima": "Tarifario, sección 4",
    "tarifa_aeropuerto": "Tarifario, sección 5", "recargo_terminal": "Tarifario, sección 5",
    "recargo_maleta_extra": "Tarifario, sección 6", "descuento": "Tarifario, sección 7",
    "redondeo": "Tarifario, sección 8", "costo_km_vacio": "Tarifario, sección 9",
    "max_carreras_agendadas": "Reglamento, sección 2", "tolerancia_recogida": "Reglamento, sección 3",
    "espera": "Reglamento, sección 4", "velocidades": "Reglamento, sección 5",
    "prioridad": "Reglamento, sección 6", "capacidad": "Reglamento, sección 7",
}


def a_minutos(hora: str) -> int:
    """'07:45' -> 465. Lanza ValueError si el formato no es HH:MM válido."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(hora))
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise ValueError(f"Hora inválida: {hora!r} (formato esperado HH:MM, por ejemplo 07:45)")
    return int(m[1]) * 60 + int(m[2])


def a_hora(minutos: float) -> str:
    m = int(round(minutos)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def _num(txt: str) -> float:
    return float(txt.replace(",", "."))


def _buscar(patron: str, texto: str, que: str, archivo: str) -> re.Match:
    m = re.search(patron, texto)
    if not m:
        raise RuntimeError(f"No encontré '{que}' en {archivo}. ¿Cambió la redacción del documento? "
                           f"(patrón: {patron})")
    return m


def _leer(nombre_parcial: str) -> tuple[str, str]:
    ruta = next(Path(config.DIR_NORMATIVA).glob(f"*{nombre_parcial}*.txt"), None)
    if ruta is None:
        raise RuntimeError(f"No está el documento *{nombre_parcial}*.txt en {config.DIR_NORMATIVA}")
    return ruta.read_text(encoding="utf-8"), ruta.name


@lru_cache(maxsize=1)
def reglas() -> Reglas:
    t, ta = _leer("Tarifaria")
    r, ra = _leer("Reglamento")
    N = r"(\d+,\d+)"
    H = r"(\d{2}:\d{2})"

    vel = _buscar(rf"Hipercentro y centro-norte: (\d+) km/h \((\d+) km/h de {H} a {H} y de {H} a {H}\)",
                  r, "velocidades del centro", ra)
    return Reglas(
        arranque=_num(_buscar(rf"Arranque \(bandera\): USD {N}", t, "arranque", ta)[1]),
        valor_km_diurno=_num(_buscar(rf"Valor por kilómetro recorrido: USD {N}", t, "valor por km", ta)[1]),
        valor_km_nocturno=_num(_buscar(rf"valor por kilómetro sube a USD {N}", t, "km nocturno", ta)[1]),
        valor_minuto_espera=_num(_buscar(rf"minuto de espera o tráfico detenido: USD {N}", t, "minuto de espera", ta)[1]),
        inicio_diurno=a_minutos(_buscar(rf"Tarifa diurna: de {H}", t, "horario diurno", ta)[1]),
        inicio_nocturno=a_minutos(_buscar(rf"Tarifa nocturna: de {H}", t, "horario nocturno", ta)[1]),
        minima_diurna=_num(_buscar(rf"Diurna: USD {N}", t, "mínima diurna", ta)[1]),
        minima_nocturna=_num(_buscar(rf"Nocturna: USD {N}", t, "mínima nocturna", ta)[1]),
        tarifa_aeropuerto=_num(_buscar(rf"viceversa: USD {N} fijos", t, "tarifa aeropuerto", ta)[1]),
        recargo_terminal=_num(_buscar(rf"terminal terrestre.*?recargo de USD {N}", t, "recargo terminal", ta)[1]),
        recargo_maleta_extra=_num(_buscar(rf"adicional a la primera: USD {N}", t, "maleta extra", ta)[1]),
        descuento=int(_buscar(r"tienen un (\d+) % de descuento", t, "descuento", ta)[1]) / 100,
        edad_descuento=int(_buscar(r"\((\d+) años o más\)", t, "edad del descuento", ta)[1]),
        redondeo=int(_buscar(r"redondea a los (\d+) centavos", t, "redondeo", ta)[1]) / 100,
        costo_km_vacio=_num(_buscar(rf"estimado en USD {N} por kilómetro", t, "costo km vacío", ta)[1]),
        max_carreras_agendadas=int(_buscar(r"máximo (\d+) carreras agendadas", r, "máx. carreras", ra)[1]),
        tolerancia_recogida_min=int(_buscar(r"como máximo (\d+) minutos después", r, "tolerancia", ra)[1]),
        espera_max_min=int(_buscar(r"hasta (\d+) minutos en el punto", r, "espera máxima", ra)[1]),
        velocidad_centro=float(vel[1]),
        velocidad_centro_pico=float(vel[2]),
        franjas_pico=((a_minutos(vel[3]), a_minutos(vel[4])), (a_minutos(vel[5]), a_minutos(vel[6]))),
        velocidad_sur_valles=float(_buscar(r"Sur y valles: (\d+) km/h", r, "velocidad sur", ra)[1]),
        velocidad_vias_rapidas=float(_buscar(r"Ruta Viva: (\d+) km/h", r, "velocidad vías rápidas", ra)[1]),
        max_pasajeros=int(_buscar(r"Máximo (\d+) pasajeros", r, "capacidad pasajeros", ra)[1]),
        max_maletas_grandes=int(_buscar(r"pasajeros y (\d+) maletas grandes", r, "capacidad maletas", ra)[1]),
    )


def es_nocturna(minuto_del_dia: int) -> bool:
    """La tarifa se define por la hora en que el pasajero sube (Tarifario, sección 3)."""
    R = reglas()
    return not (R.inicio_diurno <= minuto_del_dia % 1440 < R.inicio_nocturno)


def en_hora_pico(minuto_del_dia: float) -> bool:
    m = minuto_del_dia % 1440
    return any(a <= m <= b for a, b in reglas().franjas_pico)
