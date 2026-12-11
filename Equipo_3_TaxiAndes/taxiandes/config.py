"""Configuración compartida del asistente TaxiAndes.

Rutas de los datos, nombres de modelos, colecciones de Chroma y parámetros de
recuperación. Los demás módulos importan desde aquí para no repetir valores.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

# --- Datos -------------------------------------------------------------------
DIR_NORMATIVA = RAIZ / "base_conocimiento"
DIR_MAPA = RAIZ / "datos_mapa"
ARCHIVOS_FICHAS = [
    DIR_MAPA / "fichas_estacionamientos_taxis.txt",
    DIR_MAPA / "fichas_lugares_referencia.txt",
    DIR_MAPA / "fichas_lugares_frecuentes.txt",
]

# --- Modelos (valores de las prácticas; se pueden cambiar en .env) -----------
MODELO_LLM = os.getenv("TAXIANDES_MODELO_LLM", "gemini-3.1-flash-lite")
MODELO_EMBEDDINGS = os.getenv("TAXIANDES_MODELO_EMBEDDINGS", "gemini-embedding-2-preview")
# Tokens que el LLM puede usar para razonar antes de responder (0 = sin razonamiento).
# Sin razonamiento, flash-lite fallaba al comparar horas con franjas (p. ej. decía que
# las 18:00 no están en "17:00 a 19:30"); con 1024 acertó 12/12 casos de hora (~+380 tokens).
THINKING_BUDGET = int(os.getenv("TAXIANDES_THINKING_BUDGET", "1024"))

# --- Chroma: una sola base persistente con dos colecciones ---------------------
DIR_CHROMA = Path(os.getenv("TAXIANDES_CHROMA_DIR", str(RAIZ / "chroma_db")))
COLECCION_NORMATIVA = "taxiandes_normativa"
COLECCION_LUGARES = "taxiandes_lugares"

# --- Recuperación (valores elegidos con taxiandes.experimentos) ---------------
# 6 y no 3: las preguntas que combinan varias reglas (noche + adulto mayor + maletas)
# perdían la sección de descuentos con k = 3. Son 18 secciones; k = 6 cuesta ~250 tokens más.
TOP_K_NORMATIVA = 6
TOP_K_LUGARES = 5
# Dos lugares distintos cuya similitud coseno difiere en menos de este margen
# se consideran ambiguos y el asistente debe preguntar cuál es.
MARGEN_AMBIGUEDAD = 0.03
# Por debajo de esta similitud no se acepta ningún lugar.
SIMILITUD_MINIMA_LUGAR = 0.55
# Coincidencia por nombre o alias (0-1) que se acepta sin mirar los embeddings.
UMBRAL_NOMBRE = 0.85
# Dos candidatos a menos de esta distancia se tratan como el mismo punto de recogida.
RADIO_MISMO_LUGAR_KM = 0.25
# Un lugar a más de esta distancia de la intersección más cercana queda fuera del
# grafo de calles (cubre unos 14 km alrededor de -0.20, -78.50).
DISTANCIA_MAX_GRAFO_M = 500


def requerir_api_key() -> None:
    if not os.getenv("GOOGLE_API_KEY"):
        raise RuntimeError(
            "Falta GOOGLE_API_KEY. Cópiala en un archivo .env en la raíz del proyecto "
            "(ver .env.example) o defínela como variable de entorno."
        )


@lru_cache(maxsize=1)
def embeddings():
    """Embeddings de Gemini compartidos por las dos colecciones."""
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    requerir_api_key()
    return GoogleGenerativeAIEmbeddings(model=MODELO_EMBEDDINGS)


@lru_cache(maxsize=1)
def llm():
    """LLM de los agentes de lectura. temperature=0: respuestas reproducibles y
    pegadas al contexto recuperado (no se busca creatividad al citar un tarifario)."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    requerir_api_key()
    return ChatGoogleGenerativeAI(model=MODELO_LLM, temperature=0,
                                  thinking_budget=THINKING_BUDGET)
