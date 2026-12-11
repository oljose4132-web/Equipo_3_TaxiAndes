"""Construye la base vectorial (las dos colecciones de Chroma).

    python -m taxiandes.indexar                 # normativa + lugares
    python -m taxiandes.indexar --solo lugares  # solo una colección

Se vuelve a ejecutar cuando cambian los .txt (por ejemplo, al agregar fichas).
"""
from __future__ import annotations

import argparse

from . import config, vectorstore


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--solo", choices=["normativa", "lugares"])
    args = p.parse_args()
    config.requerir_api_key()
    print(f"Embeddings: {config.MODELO_EMBEDDINGS}  ·  Chroma: {config.DIR_CHROMA}")
    conteos = vectorstore.indexar(args.solo)
    for nombre, n in conteos.items():
        vs = vectorstore.coleccion_normativa() if nombre == config.COLECCION_NORMATIVA \
            else vectorstore.coleccion_lugares()
        print(f"  {nombre}: {n} chunks · métrica {vectorstore.metrica(vs)}")


if __name__ == "__main__":
    main()
