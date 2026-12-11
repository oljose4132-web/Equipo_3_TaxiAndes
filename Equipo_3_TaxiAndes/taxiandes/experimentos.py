"""Experimentos de los agentes de Normativa y Lugares (requisitos de clase).

    python -m taxiandes.experimentos

Requiere GOOGLE_API_KEY y haber corrido `python -m taxiandes.indexar`.
Escribe los resultados en docs/resultados_experimentos.md.

1. Clase 1 — tokens: cuánto costaría mandar todo al LLM frente a mandar top_k chunks.
2. Clase 5 — top_k: recall@k y MRR de la normativa con k = 1, 3, 5; acierto de lugares con k = 3, 5.
3. Clase 4 — fallos de la búsqueda semántica (nombres populares, siglas, errores de
   escritura) y cómo los corrige la búsqueda por nombre/alias.
4. Casos de control del enunciado (carrera mínima nocturna, Uber, "el parque").
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import agente_lugares, agente_normativa, config, vectorstore
from .fichas import leer_normativa, leer_todas_las_fichas

T = "01_Ordenanza_Tarifaria_TaxiAndes#sec"
R = "02_Reglamento_Operacion_Conductores#sec"

PREGUNTAS_NORMATIVA = [
    ("¿Cuánto es la carrera mínima en la noche?", {T + "4"}),
    ("¿Cuánto cuesta el arranque o bandera?", {T + "2"}),
    ("¿Desde qué hora se cobra la tarifa nocturna?", {T + "3"}),
    ("¿Cuánto cuesta una carrera al aeropuerto?", {T + "5"}),
    ("¿Hay recargo por ir al terminal de Quitumbe?", {T + "5"}),
    ("¿Cuánto se cobra por una maleta grande extra?", {T + "6"}),
    ("¿Qué descuento tiene una señora de 78 años?", {T + "7"}),
    ("¿Cómo se redondea el valor final?", {T + "8"}),
    ("¿Quién paga los kilómetros en vacío?", {T + "9"}),
    ("¿Cuántas carreras puedo agendar por turno?", {R + "2"}),
    ("¿Cuánto tiempo tengo que esperar al pasajero?", {R + "4"}),
    ("¿A qué velocidad planifico en hora pico en el centro-norte?", {R + "5"}),
    ("Si dos carreras chocan en horario, ¿a cuál le doy prioridad?", {R + "6"}),
    ("¿Cuántas maletas grandes caben en el taxi?", {R + "7"}),
    ("¿Qué datos necesito para registrar una carrera?", {R + "8"}),
    ("¿Puedo fumar dentro del taxi?", {R + "9"}),
]

CONTROL_NORMATIVA = [
    ("¿Cuánto es la carrera mínima en la noche?", "1,75"),
    ("¿Cuánto cuesta un Uber al aeropuerto?", agente_normativa.SIN_INFORMACION),
    ("¿Qué día tengo pico y placa?", agente_normativa.SIN_INFORMACION),
]

# (consulta, ids aceptados o "ambiguo", tipo de caso, solo paradas de taxi)
CONSULTAS_LUGARES = [
    ("Parque La Carolina", {"PS-01"}, "nombre exacto", False),
    ("Terminal Quitumbe", {"FRE-001"}, "nombre exacto", False),
    ("Hospital Carlos Andrade Marín", {"FRE-007"}, "nombre exacto", False),
    ("Plaza Grande", {"ATR-148"}, "nombre exacto", False),
    ("Parque El Ejido", {"PS-15"}, "nombre exacto", False),
    ("Mercado Central", {"MER-012", "ATR-130"}, "nombre exacto", False),
    ("Basílica del Voto", {"ATR-051"}, "nombre exacto", False),
    ("La Mariscal", {"FRE-023"}, "nombre exacto", False),
    ("Quicentro Shopping", {"FRE-016"}, "nombre exacto", False),
    ("el HCAM", {"FRE-007"}, "sigla / nombre popular", False),
    ("el terminal del sur", {"FRE-001"}, "sigla / nombre popular", False),
    ("la Foch", {"FRE-023"}, "sigla / nombre popular", False),
    ("el CCI", {"FRE-019"}, "sigla / nombre popular", False),
    ("la Maternidad Isidro Ayora", {"FRE-014"}, "sigla / nombre popular", False),
    ("Kicentro Shoping", {"FRE-016"}, "error de escritura", False),
    ("Mercado Centrall", {"MER-012", "ATR-130"}, "error de escritura", False),
    ("Basilca del Voto", {"ATR-051"}, "error de escritura", False),
    ("Parque el Egido", {"PS-15"}, "error de escritura", False),
    ("Terminal Kitumbe", {"FRE-001"}, "error de escritura", False),
    ("el parque", "ambiguo", "ambigua", False),
    ("San Francisco", "ambiguo", "ambigua", False),
    ("la parada de la Av. Amazonas", "ambiguo", "ambigua", True),
]


def _tokens(texto: str) -> int:
    try:
        return config.llm().get_num_tokens(texto)
    except Exception:  # noqa: BLE001 — sin conteo exacto se estima con 4 caracteres/token
        return len(texto) // 4


def exp_tokens(md: list[str]) -> None:
    md.append("## 1. Tokens: por qué no se manda todo al LLM (Clase 1)\n")
    normativa = "\n\n".join(s.texto for s in leer_normativa(config.DIR_NORMATIVA))
    fichas = "\n\n".join(f.texto for f in leer_todas_las_fichas(config.ARCHIVOS_FICHAS))
    grafo = next(config.DIR_MAPA.glob("*.graphml"), None)
    contexto = agente_normativa.formatear_contexto(
        agente_normativa.recuperar("¿Cuánto es la carrera mínima en la noche?"))
    lugar = agente_lugares.buscar_lugar_detalle("Parque La Carolina")
    filas = [
        ("Normativa completa (18 secciones)", _tokens(normativa)),
        (f"Contexto recuperado de normativa (top_k={config.TOP_K_NORMATIVA})", _tokens(contexto)),
        ("Todas las fichas de lugares (488)", _tokens(fichas)),
        ("Respuesta del agente de lugares (1 lugar, JSON)", _tokens(str(lugar))),
    ]
    md.append("| Qué se enviaría al LLM | Tokens |\n|---|---:|")
    md += [f"| {a} | {b:,} |" for a, b in filas]
    if grafo:
        mb = grafo.stat().st_size / 1e6
        md.append(f"| Grafo de calles `{grafo.name}` ({mb:.1f} MB) | ~{int(grafo.stat().st_size / 4):,} (estimado, 4 car./token) |")
    md.append("")


def exp_normativa(md: list[str]) -> None:
    md.append("## 2. `top_k` en la normativa (Clase 5)\n")
    md.append("Recall@k: la sección correcta está entre las k recuperadas. MRR: 1/posición de la correcta.\n")
    md.append("| k | Recall@k | MRR | Tokens de contexto (promedio) |\n|---:|---:|---:|---:|")
    detalle = []
    for k in (1, 3, 5):
        aciertos, rr, toks = 0, 0.0, 0
        for pregunta, esperadas in PREGUNTAS_NORMATIVA:
            res = agente_normativa.recuperar(pregunta, k)
            ids = [f"{Path(d.metadata['archivo']).stem}#sec{d.metadata['seccion']}" for d, _ in res]
            pos = next((i for i, x in enumerate(ids, 1) if x in esperadas), None)
            aciertos += pos is not None
            rr += 1 / pos if pos else 0
            toks += len(agente_normativa.formatear_contexto(res)) // 4
            if k == 5:
                detalle.append((pregunta, ids[:3], [round(s, 3) for _, s in res[:3]], pos))
        n = len(PREGUNTAS_NORMATIVA)
        md.append(f"| {k} | {aciertos}/{n} | {rr / n:.2f} | {toks // n} |")
    md.append("\nPosición de la sección correcta y similitud de los 3 primeros (k=5):\n")
    md.append("| Pregunta | Top 3 | Similitud | Posición correcta |\n|---|---|---|---:|")
    md += [f"| {p} | {', '.join(i.split('#')[0][:2] + '§' + i.split('sec')[1] for i in ids)} | {s} | {pos or '—'} |"
           for p, ids, s, pos in detalle]
    md.append("")


def _semantico(consulta: str, k: int, categoria: str | None) -> list[tuple[str, float]]:
    filtro = {"categoria": categoria} if categoria else None
    return [(d.metadata["id"], s) for d, s in
            vectorstore.buscar(vectorstore.coleccion_lugares(), consulta, k, filtro)]


def exp_lugares(md: list[str]) -> None:
    md.append("## 3. Lugares: `top_k` y fallos de la búsqueda semántica (Clases 4 y 5)\n")
    md.append("Solo semántica = primer resultado de Chroma. Híbrida = `buscar_lugar` "
              "(semántica + nombre/alias tolerante a errores + desambiguación).\n")
    md.append("| Consulta | Caso | Solo semántica: top 1 (sim.) | ¿Correcto? | En top 3 | En top 5 | Híbrida | ¿Correcto? |")
    md.append("|---|---|---|:-:|:-:|:-:|---|:-:|")
    tot = {"sem": 0, "k3": 0, "k5": 0, "hib": 0}
    for consulta, esperado, caso, paradas in CONSULTAS_LUGARES:
        cat = "parada_taxi" if paradas else None
        top = _semantico(consulta, 5, cat)
        r = agente_lugares.buscar_lugar_detalle(consulta, categoria=cat)
        if esperado == "ambiguo":
            ok_sem = ok3 = ok5 = None
            ok_hib = r["estado"] == "ambiguo"
            hib = f"ambiguo ({len(r.get('candidatos', []))} candidatos)" if ok_hib else \
                f"{r['estado']}: {r.get('lugar', {}).get('id', '')}"
        else:
            ids = [i for i, _ in top]
            ok_sem, ok3, ok5 = ids[0] in esperado, bool(set(ids[:3]) & esperado), bool(set(ids) & esperado)
            ok_hib = r["estado"] == "encontrado" and r["lugar"]["id"] in esperado
            hib = f"{r['estado']}: {r['lugar']['id']} ({r['metodo']})" if r["estado"] == "encontrado" \
                else r["estado"]
            tot["sem"] += ok_sem
            tot["k3"] += ok3
            tot["k5"] += ok5
        tot["hib"] += ok_hib
        marca = lambda v: "—" if v is None else ("✅" if v else "❌")  # noqa: E731
        md.append(f"| {consulta} | {caso} | {top[0][0]} ({top[0][1]:.3f}) | {marca(ok_sem)} | "
                  f"{marca(ok3)} | {marca(ok5)} | {hib} | {marca(ok_hib)} |")
    n_unicas = sum(1 for _, e, _, _ in CONSULTAS_LUGARES if e != "ambiguo")
    md.append(f"\n**Totales** — solo semántica top 1: {tot['sem']}/{n_unicas}; "
              f"en top 3: {tot['k3']}/{n_unicas}; en top 5: {tot['k5']}/{n_unicas}; "
              f"híbrida (incluye los casos ambiguos): {tot['hib']}/{len(CONSULTAS_LUGARES)}.\n")


def exp_control(md: list[str]) -> None:
    md.append("## 4. Casos de control del agente de normativa\n")
    md.append("| Pregunta | Esperado | Respuesta | ¿Correcto? |\n|---|---|---|:-:|")
    for pregunta, esperado in CONTROL_NORMATIVA:
        r = agente_normativa.responder(pregunta)
        ok = esperado in r["respuesta"]
        md.append(f"| {pregunta} | {esperado} | {r['respuesta'].replace(chr(10), ' ')} | {'✅' if ok else '❌'} |")
    md.append("")


def main() -> None:
    config.requerir_api_key()
    md = [f"# Resultados de experimentos — agentes de Normativa y Lugares\n",
          f"Generado: {dt.datetime.now():%Y-%m-%d %H:%M} · LLM `{config.MODELO_LLM}` · "
          f"embeddings `{config.MODELO_EMBEDDINGS}` · métrica coseno\n"]
    for paso in (exp_tokens, exp_normativa, exp_lugares, exp_control):
        print(f"→ {paso.__name__}")
        paso(md)
    salida = config.RAIZ / "docs" / "resultados_experimentos.md"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text("\n".join(md), encoding="utf-8")
    print(f"Resultados en {salida}")


if __name__ == "__main__":
    main()
