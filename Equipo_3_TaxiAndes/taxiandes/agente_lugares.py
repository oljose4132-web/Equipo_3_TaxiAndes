"""Agente 2 — Lugares (búsqueda semántica sobre las fichas del mapa).

Convierte "cerca del Mercado Central" o "la parada de la Amazonas" en un punto
(lat, lon) que la tool de rutas puede usar.

Búsqueda híbrida:
1. Semántica: Chroma (coseno) sobre el texto de cada ficha, sin coordenadas.
2. Por nombre: compara la consulta con el nombre y los alias de cada ficha,
   tolerando errores de escritura ("Kicentro", "Mercado Centrall"). Es la
   mitigación de los fallos de la búsqueda semántica con nombres populares,
   siglas (HCAM) y faltas de ortografía.

Decisión:
- "encontrado": un lugar claro (coincidencia por nombre o el mejor por similitud).
- "ambiguo": dos o más lugares distintos con puntaje parecido, o una consulta
  genérica ("el parque"): el orquestador debe preguntar cuál es.
- "no_encontrado": nada supera la similitud mínima.

Uso desde el orquestador:
    from taxiandes.agente_lugares import buscar_lugar   # @tool
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

from langchain_core.tools import tool

from . import config, vectorstore
from .fichas import Ficha, leer_todas_las_fichas

_VACIAS = {"el", "la", "los", "las", "de", "del", "al", "a", "en", "y", "e", "un", "una",
           "por", "para", "cerca", "frente", "junto", "quito", "sr", "sra"}
# Palabras que describen el TIPO de lugar y no identifican a uno en particular.
GENERICAS = {"parque", "mercado", "feria", "hospital", "terminal", "terrestre", "centro",
             "comercial", "plaza", "av", "avenida", "calle", "parada", "taxis", "taxi",
             "iglesia", "museo", "mall", "shopping", "estacion", "clinica", "lugar",
             "sitio", "aeropuerto", "barrio", "zona", "estacionamiento"}


def normalizar(texto: str) -> list[str]:
    s = unicodedata.normalize("NFKD", texto.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9ñ]+", " ", s)
    return [t for t in s.split() if t not in _VACIAS]


def _iguales(a: str, b: str) -> bool:
    if a == b:
        return True
    # Error de escritura = como mucho una letra de más o de menos ("kicentro",
    # "centrall"). Sin el límite de longitud, "quicentro" ≈ "centro" y "floresta" ≈ "forest".
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def puntaje_nombre(consulta: list[str], nombre: list[str]) -> float:
    """0-1. Cero si alguna palabra específica de la consulta no está en el nombre."""
    if not consulta or not nombre:
        return 0.0
    especificas = [t for t in consulta if t not in GENERICAS]
    if not especificas:
        return 0.0
    if not all(any(_iguales(t, u) for u in nombre) for t in especificas):
        return 0.0
    hechas = sum(any(_iguales(t, u) for u in nombre) for t in consulta)
    cubiertas = sum(any(_iguales(t, u) for t in consulta) for u in nombre)
    return 0.7 * hechas / len(consulta) + 0.3 * cubiertas / len(nombre)


def es_generica(consulta: str) -> bool:
    tokens = normalizar(consulta)
    return bool(tokens) and all(t in GENERICAS for t in tokens)


class IndiceNombres:
    def __init__(self, fichas: list[Ficha]):
        self.fichas = fichas
        self._nombres = [
            (f, [list(dict.fromkeys(normalizar(n))) for n in [f.nombre, *f.alias]])
            for f in fichas
        ]

    def buscar(self, consulta: str, categoria: str | None = None, n: int = 5) -> list[tuple[Ficha, float]]:
        q = normalizar(consulta)
        puntajes = []
        for ficha, nombres in self._nombres:
            if categoria and ficha.categoria != categoria:
                continue
            p = max(puntaje_nombre(q, nom) for nom in nombres)
            if p > 0:
                puntajes.append((ficha, round(p, 3)))
        puntajes.sort(key=lambda x: -x[1])
        return puntajes[:n]


@lru_cache(maxsize=1)
def indice_nombres() -> IndiceNombres:
    return IndiceNombres(leer_todas_las_fichas(config.ARCHIVOS_FICHAS))


def distancia_km(a: dict, b: dict) -> float:
    """Distancia en línea recta (haversine). Solo para comparar candidatos, no para rutas."""
    r = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


_CAMPOS_LUGAR = ("id", "nombre", "categoria", "direccion", "lat", "lon",
                 "nodo_grafo", "distancia_grafo_m", "en_grafo")


def _lugar(md: dict) -> dict:
    return {k: md[k] for k in _CAMPOS_LUGAR if k in md}


def _encontrado(lugar: dict, metodo: str) -> dict:
    r = {"estado": "encontrado", "metodo": metodo, "lugar": lugar}
    if lugar.get("en_grafo") is False:
        r["advertencia"] = (f"{lugar['nombre']} queda fuera del grafo de calles "
                            f"({lugar['distancia_grafo_m']} m de la calle más cercana del grafo): "
                            "no se puede calcular la ruta por calles hasta ahí. "
                            "Si es el aeropuerto, aplica la tarifa fija del tarifario.")
    return r


def _distintos(base: dict, otros: list[dict]) -> list[dict]:
    """Otros candidatos que NO son prácticamente el mismo punto que base."""
    elegidos: list[dict] = []
    for c in otros:
        if all(distancia_km(c, x) > config.RADIO_MISMO_LUGAR_KM for x in [base, *elegidos]):
            elegidos.append(c)
    return elegidos


def _ambiguo(consulta: str, candidatos: list[dict]) -> dict:
    opciones = "; ".join(f"{i}) {c['nombre']} — {c['direccion']}" for i, c in enumerate(candidatos, 1))
    return {
        "estado": "ambiguo",
        "consulta": consulta,
        "mensaje": f"Hay varios lugares que coinciden con '{consulta}'. "
                   f"Pregunta al usuario cuál es: {opciones}",
        "candidatos": candidatos,
    }


def buscar_lugar_detalle(consulta: str, k: int | None = None, categoria: str | None = None) -> dict:
    k = k or config.TOP_K_LUGARES
    filtro = {"categoria": categoria} if categoria else None

    candidatos: dict[str, dict] = {}
    for doc, sim in vectorstore.buscar(vectorstore.coleccion_lugares(), consulta, k, filtro):
        c = _lugar(doc.metadata)
        c["similitud"], c["coincidencia_nombre"] = round(sim, 3), 0.0
        candidatos[c["id"]] = c
    por_nombre_raw = indice_nombres().buscar(consulta, categoria)
    faltan = [f.id for f, _ in por_nombre_raw if f.id not in candidatos]
    # Metadata completa (con el nodo del grafo) de los que solo salieron por nombre.
    guardada = {}
    if faltan:
        got = vectorstore.coleccion_lugares().get(ids=faltan, include=["metadatas"])
        guardada = dict(zip(got["ids"], got["metadatas"]))
    for ficha, p in por_nombre_raw:
        if ficha.id not in candidatos:
            md = guardada.get(ficha.id) or ficha.metadata()
            candidatos[ficha.id] = {**_lugar(md), "similitud": None}
        candidatos[ficha.id]["coincidencia_nombre"] = p

    # 1) Coincidencia clara por nombre o alias.
    por_nombre = sorted((c for c in candidatos.values()
                         if c["coincidencia_nombre"] >= config.UMBRAL_NOMBRE),
                        key=lambda c: -c["coincidencia_nombre"])
    if por_nombre:
        mejor = por_nombre[0]
        empatados = [c for c in por_nombre[1:]
                     if mejor["coincidencia_nombre"] - c["coincidencia_nombre"] < 0.1]
        rivales = _distintos(mejor, empatados)
        if rivales:
            return _ambiguo(consulta, [mejor, *rivales[:3]])
        return _encontrado(mejor, "nombre")

    # 2) Búsqueda semántica.
    semanticos = sorted((c for c in candidatos.values() if c["similitud"] is not None),
                        key=lambda c: -c["similitud"])
    # "el parque" no debe ofrecer la parada de taxis de la "Av. del Parque": en una
    # consulta genérica las paradas solo cuentan si el usuario habla de una parada.
    tokens = set(normalizar(consulta))
    if categoria is None and es_generica(consulta) and not tokens & {"parada", "taxi", "taxis",
                                                                      "estacionamiento"}:
        semanticos = [c for c in semanticos if c["categoria"] != "parada_taxi"] or semanticos
    if not semanticos or semanticos[0]["similitud"] < config.SIMILITUD_MINIMA_LUGAR:
        return {
            "estado": "no_encontrado",
            "consulta": consulta,
            "mensaje": f"No encontré un lugar que corresponda a '{consulta}'. "
                       "Pide al usuario una referencia más precisa (nombre, calle o barrio).",
            "sugerencias": semanticos[:3],
        }
    mejor = semanticos[0]
    if es_generica(consulta):
        # "el parque", "el terminal": cualquier otro lugar de ese tipo es un rival,
        # aunque su similitud sea algo menor. "el aeropuerto" solo tiene uno.
        tipo = set(normalizar(consulta))
        rivales = _distintos(mejor, [c for c in semanticos[1:]
                                     if tipo & set(normalizar(c["nombre"]))])
    else:
        rivales = _distintos(mejor, [c for c in semanticos[1:]
                                     if mejor["similitud"] - c["similitud"] < config.MARGEN_AMBIGUEDAD])
    if rivales:
        return _ambiguo(consulta, [mejor, *rivales[:3]])
    return _encontrado(mejor, "semantico")


@tool
def buscar_lugar(consulta: str, solo_paradas_taxi: bool = False) -> str:
    """Ubica en el mapa de Quito un lugar mencionado por el usuario (recogida, destino
    o parada de taxi) y devuelve JSON con estado, nombre, dirección, lat y lon.
    - consulta: el lugar tal como lo dijo el usuario, p. ej. "Parque La Carolina",
      "el Quicentro", "Terminal Quitumbe", "La Mariscal".
    - solo_paradas_taxi: True para buscar solo estacionamientos de taxis (punto de
      salida del turno, p. ej. "la parada de la Av. Amazonas").
    Si estado == "ambiguo", pregunta al usuario cuál de los candidatos es y vuelve a
    llamar con el nombre elegido. Si estado == "no_encontrado", pide más detalles.
    Usa las coordenadas devueltas; nunca las inventes."""
    categoria = "parada_taxi" if solo_paradas_taxi else None
    return json.dumps(buscar_lugar_detalle(consulta, categoria=categoria), ensure_ascii=False)
