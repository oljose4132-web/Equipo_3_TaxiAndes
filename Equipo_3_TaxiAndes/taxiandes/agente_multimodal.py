"""Agente 4 — Multimodal de imagen (lectura de agenda manuscrita con Gemini Vision).

Recibe la ruta de una imagen (por ejemplo `imagenes/agenda_carreras.png`), la envía
a Gemini en base64 y extrae en JSON estructurado: punto de salida, hora de salida
y la lista de carreras (pasajero, recogida, destino, horas, edad y observaciones).

Uso desde el orquestador:
    from taxiandes.agente_multimodal import leer_agenda_imagen   # @tool
"""
from __future__ import annotations

import base64
import json
import mimetypes
import re
from pathlib import Path

from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

from . import config

EXTENSIONES_IMAGEN = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

PROMPT_AGENDA = """# Rol
Eres el agente Multimodal de la cooperativa de taxis TaxiAndes (Quito). Tu tarea es leer
agendas manuscritas o fotografías de notas de carreras de los conductores.

# Tarea
Analiza la imagen adjunta y extrae TODA la información de la agenda de carreras en un
único objeto JSON válido.

# Formato de salida (devuelve SOLO el JSON, sin texto adicional)
{
  "legible": true,
  "fecha": "martes 15/12 o null si no aparece",
  "origen": "nombre del lugar o parada de salida, o null si no aparece",
  "hora_salida": "HH:MM en formato 24 horas o null si no aparece",
  "carreras": [
    {
      "pasajero": "nombre del pasajero",
      "recogida": "nombre del punto de recogida",
      "destino": "nombre del destino",
      "hora_recogida": "HH:MM si es hora de recogida (no cita médica ni llegada requerida) o null",
      "llegar_antes_de": "HH:MM si dice 'llegar antes de', 'cita' (p. ej. cita médica) o vuelo, o null",
      "edad": 78,
      "maletas_grandes": 0,
      "observaciones": "texto breve con notas adicionales o null"
    }
  ]
}

# Restricciones
- Extrae únicamente lo que es visible en la imagen; si un campo no aparece, usa null
  (o 0 en maletas_grandes si no se mencionan maletas).
- Convierte las horas al formato "HH:MM" de 24 horas (por ejemplo, "7:45" -> "07:45").
- Si una nota al pie menciona maletas o detalles de un pasajero (ej. "Ana lleva 3 maletas"),
  asigna ese dato en la carrera correspondiente (maletas_grandes: 3 y observaciones).
- Si la imagen no es legible o no corresponde a una agenda de carreras, devuelve
  {"legible": false, "fecha": null, "origen": null, "hora_salida": null, "carreras": []}.
"""


def extraer_texto(content) -> str:
    """Devuelve texto plano aunque Gemini devuelva bloques (texto + thinking)."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        partes = []
        for bloque in content:
            if isinstance(bloque, dict) and bloque.get("type", "text") == "text":
                partes.append(bloque.get("text", ""))
            elif isinstance(bloque, str):
                partes.append(bloque)
        return "".join(partes).strip()
    return str(content).strip()


def _resolver_ruta_imagen(ruta_imagen: str) -> Path | None:
    """Busca la imagen tal como se pasó o relativa a la raíz del proyecto."""
    p = Path(ruta_imagen)
    if p.is_file():
        return p
    if not p.is_absolute():
        en_raiz = config.RAIZ / p
        if en_raiz.is_file():
            return en_raiz
    return None


def _limpiar_json(texto: str) -> str:
    """Quita cercas markdown ```json ... ``` si el modelo las incluyó."""
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", texto, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else texto.strip()


def leer_agenda_detalle(ruta_imagen: str, llm_cliente=None) -> dict:
    """Lee una imagen de agenda de carreras con Gemini Vision y devuelve un dict."""
    ruta = _resolver_ruta_imagen(ruta_imagen)
    if ruta is None:
        return {
            "estado": "no_encontrado",
            "mensaje": f"No se encontró la imagen '{ruta_imagen}'.",
        }

    ext = ruta.suffix.lower()
    mime = EXTENSIONES_IMAGEN.get(ext) or mimetypes.guess_type(str(ruta))[0] or "image/png"
    b64 = base64.b64encode(ruta.read_bytes()).decode("ascii")

    msg = HumanMessage(
        content=[
            {"type": "text", "text": PROMPT_AGENDA},
            {"type": "image_url", "image_url": f"data:{mime};base64,{b64}"},
        ]
    )
    modelo = llm_cliente or config.llm()
    crudo = extraer_texto(modelo.invoke([msg]).content)
    limpio = _limpiar_json(crudo)

    try:
        datos = json.loads(limpio)
    except json.JSONDecodeError:
        return {
            "estado": "error_formato",
            "mensaje": "No se pudo interpretar la respuesta de visión como JSON.",
            "texto_crudo": crudo,
        }

    if not isinstance(datos, dict):
        return {
            "estado": "error_formato",
            "mensaje": "La respuesta de visión no es un objeto JSON.",
            "texto_crudo": crudo,
        }

    if datos.get("legible") is False:
        return {
            "estado": "ilegible",
            "mensaje": "La imagen no es legible o no contiene una agenda de carreras.",
            **datos,
        }

    return {"estado": "ok", "archivo": str(ruta), **datos}


@tool
def leer_agenda_imagen(ruta_imagen: str) -> str:
    """Lee la imagen de una agenda manuscrita de carreras (por ejemplo
    'imagenes/agenda_carreras.png') usando visión de Gemini y devuelve JSON con
    origen, hora_salida y la lista de carreras (pasajero, recogida, destino,
    hora_recogida, llegar_antes_de, edad, maletas_grandes, observaciones).
    Recibe la RUTA del archivo de imagen."""
    return json.dumps(leer_agenda_detalle(ruta_imagen), ensure_ascii=False)
