"""Agente 5 — Acción (registro de carreras en salidas/registro_carreras.txt).

Registra cada carrera completada o cotizada en un archivo .txt aplicando el
sistema de control de la sección 8 del Reglamento de Operación para Conductores:
si falta o es inválido cualquiera de los 8 datos obligatorios, NO registra y
devuelve exactamente qué falta.

Uso desde el orquestador:
    from taxiandes.agente_registro import registrar_carrera   # @tool
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from langchain_core.tools import tool

from . import config

REGISTRO_DEFAULT = config.RAIZ / "salidas" / "registro_carreras.txt"

TIPOS_TARIFA_VALIDOS = {"diurna", "nocturna", "fija"}

CAMPOS_OBLIGATORIOS = [
    ("pasajero", "nombre del pasajero"),
    ("recogida", "punto de recogida"),
    ("destino", "destino"),
    ("hora_inicio", "hora de inicio (HH:MM)"),
    ("km", "kilómetros recorridos"),
    ("minutos_espera", "minutos de espera"),
    ("tipo_tarifa", "tipo de tarifa (diurna, nocturna o fija)"),
    ("valor_cobrado", "valor cobrado (USD)"),
]


def _hora_valida(hora: str) -> bool:
    if not isinstance(hora, str):
        return False
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", hora.strip())
    return m is not None


def _siguiente_id(ruta: Path) -> str:
    if not ruta.exists():
        return "CAR-0001"
    lineas = [ln for ln in ruta.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return f"CAR-{len(lineas) + 1:04d}"


def _validar_datos(
    pasajero: str | None,
    recogida: str | None,
    destino: str | None,
    hora_inicio: str | None,
    km: float | None,
    minutos_espera: float | None,
    tipo_tarifa: str | None,
    valor_cobrado: float | None,
) -> tuple[list[str], dict]:
    """Valida los 8 campos obligatorios de la sección 8 del Reglamento."""
    faltantes: list[str] = []

    if not pasajero or not str(pasajero).strip():
        faltantes.append("pasajero (nombre del pasajero)")
    if not recogida or not str(recogida).strip():
        faltantes.append("recogida (punto de recogida)")
    if not destino or not str(destino).strip():
        faltantes.append("destino")

    if not hora_inicio or not _hora_valida(str(hora_inicio)):
        faltantes.append("hora_inicio (formato HH:MM, ej. 08:30)")

    km_num = None
    if km is None or str(km).strip() == "":
        faltantes.append("km (kilómetros recorridos)")
    else:
        try:
            km_num = float(km)
            if km_num <= 0:
                faltantes.append("km (debe ser mayor a 0)")
        except (TypeError, ValueError):
            faltantes.append("km (valor numérico)")

    espera_num = None
    if minutos_espera is None or str(minutos_espera).strip() == "":
        faltantes.append("minutos_espera (0 o mayor)")
    else:
        try:
            espera_num = float(minutos_espera)
            if espera_num < 0:
                faltantes.append("minutos_espera (no puede ser negativo)")
        except (TypeError, ValueError):
            faltantes.append("minutos_espera (valor numérico)")

    tarifa_norm = str(tipo_tarifa).strip().lower() if tipo_tarifa else ""
    if tarifa_norm not in TIPOS_TARIFA_VALIDOS:
        faltantes.append("tipo_tarifa (debe ser 'diurna', 'nocturna' o 'fija')")

    valor_num = None
    if valor_cobrado is None or str(valor_cobrado).strip() == "":
        faltantes.append("valor_cobrado (USD)")
    else:
        try:
            valor_num = float(valor_cobrado)
            if valor_num <= 0:
                faltantes.append("valor_cobrado (debe ser mayor a 0)")
        except (TypeError, ValueError):
            faltantes.append("valor_cobrado (valor numérico)")

    normalizados = {
        "pasajero": str(pasajero).strip() if pasajero else "",
        "recogida": str(recogida).strip() if recogida else "",
        "destino": str(destino).strip() if destino else "",
        "hora_inicio": str(hora_inicio).strip().zfill(5) if hora_inicio else "",
        "km": km_num,
        "minutos_espera": espera_num,
        "tipo_tarifa": tarifa_norm,
        "valor_cobrado": valor_num,
    }
    return faltantes, normalizados


def registrar_carrera_detalle(
    pasajero: str = "",
    recogida: str = "",
    destino: str = "",
    hora_inicio: str = "",
    km: float | None = None,
    minutos_espera: float | None = None,
    tipo_tarifa: str = "",
    valor_cobrado: float | None = None,
    ruta_registro: Path | str | None = None,
) -> dict:
    """Valida los 8 datos obligatorios y escribe la carrera en registro_carreras.txt."""
    faltantes, datos = _validar_datos(
        pasajero, recogida, destino, hora_inicio, km, minutos_espera, tipo_tarifa, valor_cobrado
    )
    if faltantes:
        return {
            "estado": "datos_incompletos",
            "cita": "Reglamento, sección 8",
            "faltantes": faltantes,
            "mensaje": (
                "No se registró la carrera (Reglamento, sección 8). "
                "Faltan o son inválidos: " + ", ".join(faltantes) + "."
            ),
        }

    ruta = Path(ruta_registro) if ruta_registro else REGISTRO_DEFAULT
    ruta.parent.mkdir(parents=True, exist_ok=True)

    cid = _siguiente_id(ruta)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    linea = (
        f"{cid} | {ts} | {datos['pasajero']} | {datos['recogida']} -> {datos['destino']} | "
        f"inicio {datos['hora_inicio']} | {datos['km']:.2f} km | "
        f"espera {datos['minutos_espera']:.0f} min | tarifa {datos['tipo_tarifa']} | "
        f"USD {datos['valor_cobrado']:.2f}"
    )
    with ruta.open("a", encoding="utf-8") as f:
        f.write(linea + "\n")

    return {
        "estado": "registrado",
        "id": cid,
        "archivo": str(ruta),
        "linea": linea,
        "cita": "Reglamento, sección 8",
        "mensaje": f"Carrera registrada con ID {cid}.",
    }


@tool
def registrar_carrera(
    pasajero: str = "",
    recogida: str = "",
    destino: str = "",
    hora_inicio: str = "",
    km: float | None = None,
    minutos_espera: float | None = None,
    tipo_tarifa: str = "",
    valor_cobrado: float | None = None,
) -> str:
    """Registra una carrera en salidas/registro_carreras.txt.
    Requiere TODOS los datos obligatorios de la sección 8 del Reglamento:
    - pasajero: nombre del pasajero
    - recogida: punto de recogida
    - destino: destino
    - hora_inicio: hora de inicio ("HH:MM")
    - km: kilómetros recorridos (> 0)
    - minutos_espera: minutos de espera (>= 0)
    - tipo_tarifa: "diurna", "nocturna" o "fija"
    - valor_cobrado: valor final cobrado en USD (> 0)
    Si falta alguno o es inválido, NO registra y devuelve exactamente qué falta."""
    return json.dumps(
        registrar_carrera_detalle(
            pasajero=pasajero,
            recogida=recogida,
            destino=destino,
            hora_inicio=hora_inicio,
            km=km,
            minutos_espera=minutos_espera,
            tipo_tarifa=tipo_tarifa,
            valor_cobrado=valor_cobrado,
        ),
        ensure_ascii=False,
    )
