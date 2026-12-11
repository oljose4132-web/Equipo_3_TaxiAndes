"""Base vectorial compartida: un Chroma persistente con dos colecciones.

    taxiandes_normativa -> un chunk por sección de base_conocimiento/*.txt
    taxiandes_lugares   -> un chunk por ficha de datos_mapa/fichas_*.txt

Las dos usan los mismos embeddings de Gemini y la métrica coseno.
Se construyen una vez con:  python -m taxiandes.indexar
"""
from __future__ import annotations

import time
from functools import lru_cache
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document

from . import config
from .fichas import Ficha, Seccion, leer_normativa, leer_todas_las_fichas

_METRICA = {"hnsw:space": "cosine"}

# Permite a las pruebas usar otros embeddings u otra carpeta sin tocar config.
_ajustes: dict = {"embeddings": None, "directorio": None}


def configurar(embeddings=None, directorio: Path | str | None = None) -> None:
    _ajustes["embeddings"] = embeddings
    _ajustes["directorio"] = str(directorio) if directorio else None
    coleccion_normativa.cache_clear()
    coleccion_lugares.cache_clear()
    from . import agente_lugares  # el índice por nombre depende de los mismos datos
    agente_lugares.indice_nombres.cache_clear()


def _embeddings():
    return _ajustes["embeddings"] or config.embeddings()


def _directorio() -> str:
    return _ajustes["directorio"] or str(config.DIR_CHROMA)


def _abrir(nombre: str) -> Chroma:
    return Chroma(
        collection_name=nombre,
        embedding_function=_embeddings(),
        persist_directory=_directorio(),
        collection_metadata=_METRICA,
    )


@lru_cache(maxsize=1)
def coleccion_normativa() -> Chroma:
    return _abrir(config.COLECCION_NORMATIVA)


@lru_cache(maxsize=1)
def coleccion_lugares() -> Chroma:
    return _abrir(config.COLECCION_LUGARES)


# ---------------------------------------------------------------------------
# Documentos
# ---------------------------------------------------------------------------

def documentos_normativa() -> tuple[list[Document], list[str]]:
    secciones: list[Seccion] = leer_normativa(config.DIR_NORMATIVA)
    docs = [Document(page_content=s.texto, metadata=s.metadata()) for s in secciones]
    return docs, [s.id for s in secciones]


def _datos_grafo(fichas: list[Ficha]) -> list[dict]:
    """Nodo más cercano del grafo de calles para cada ficha (se calcula una vez al indexar).

    Así la tool de rutas recibe el nodo listo y el agente de lugares puede avisar
    cuando un lugar queda fuera del grafo (p. ej. el aeropuerto de Tababela)."""
    ruta = next(config.DIR_MAPA.glob("*.graphml"), None)
    if ruta is None:
        return [{} for _ in fichas]
    import osmnx as ox

    print(f"  cargando {ruta.name} para ubicar cada lugar en el grafo…")
    G = ox.load_graphml(ruta)
    nodos, dist = ox.distance.nearest_nodes(G, [f.lon for f in fichas], [f.lat for f in fichas],
                                            return_dist=True)
    return [{"nodo_grafo": int(n), "distancia_grafo_m": round(float(d)),
             "en_grafo": float(d) <= config.DISTANCIA_MAX_GRAFO_M} for n, d in zip(nodos, dist)]


def documentos_lugares(con_grafo: bool = True) -> tuple[list[Document], list[str]]:
    fichas: list[Ficha] = leer_todas_las_fichas(config.ARCHIVOS_FICHAS)
    extra = _datos_grafo(fichas) if con_grafo else [{} for _ in fichas]
    docs = [Document(page_content=f.texto, metadata={**f.metadata(), **e})
            for f, e in zip(fichas, extra)]
    return docs, [f.id for f in fichas]


# ---------------------------------------------------------------------------
# Indexación
# ---------------------------------------------------------------------------

def _agregar_por_lotes(vs: Chroma, docs: list[Document], ids: list[str],
                       lote: int = 50, reintentos: int = 4) -> None:
    """Agrega en lotes y espera si la API responde 429 (cuota gratuita por minuto)."""
    for i in range(0, len(docs), lote):
        for intento in range(reintentos + 1):
            try:
                vs.add_documents(docs[i:i + lote], ids=ids[i:i + lote])
                break
            except Exception as e:  # noqa: BLE001 — se re-lanza si no es de cuota
                cuota = "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)
                if not cuota or intento == reintentos:
                    raise
                espera = 30 * (intento + 1)
                print(f"  cuota de la API agotada; reintento en {espera} s…")
                time.sleep(espera)


def _reconstruir(nombre: str, docs: list[Document], ids: list[str]) -> int:
    vs = _abrir(nombre)
    vs.delete_collection()  # se borra y se recrea para garantizar la métrica coseno
    vs = _abrir(nombre)
    _agregar_por_lotes(vs, docs, ids)
    return vs._collection.count()


def indexar(solo: str | None = None, con_grafo: bool = True) -> dict[str, int]:
    """Construye (o reconstruye) las colecciones. solo='normativa' | 'lugares'.
    con_grafo=False omite el cálculo del nodo más cercano (más rápido, para pruebas)."""
    resultado: dict[str, int] = {}
    if solo in (None, "normativa"):
        docs, ids = documentos_normativa()
        resultado[config.COLECCION_NORMATIVA] = _reconstruir(config.COLECCION_NORMATIVA, docs, ids)
        coleccion_normativa.cache_clear()
    if solo in (None, "lugares"):
        docs, ids = documentos_lugares(con_grafo)
        resultado[config.COLECCION_LUGARES] = _reconstruir(config.COLECCION_LUGARES, docs, ids)
        coleccion_lugares.cache_clear()
    return resultado


def metrica(vs: Chroma) -> str:
    """Devuelve la métrica de distancia con que quedó creada la colección."""
    col = vs._collection
    md = col.metadata or {}
    if "hnsw:space" in md:
        return md["hnsw:space"]
    cfg = getattr(col, "configuration", None) or {}
    hnsw = cfg.get("hnsw") if isinstance(cfg, dict) else None
    return (hnsw or {}).get("space", "desconocida")


def buscar(vs: Chroma, consulta: str, k: int, filtro: dict | None = None) -> list[tuple[Document, float]]:
    """Búsqueda con similitud coseno explícita (1 - distancia coseno)."""
    pares = vs.similarity_search_with_score(consulta, k=k, filter=filtro)
    return [(doc, 1.0 - distancia) for doc, distancia in pares]
