"""Escenario de prueba del enunciado (agenda_carreras.png) y comparación obligatoria:
fuerza bruta vs vecino más cercano vs orden de la agenda. No necesita API key.

    python -m taxiandes.rutas.comparar

Escribe docs/resultados_rutas.md y el mapa salidas/ruta_carreras.html.

Los lugares se toman de las fichas por su ID (los mismos que devuelve buscar_lugar),
para que el resultado sea reproducible sin llamar a Gemini. La "parada de la Av.
Amazonas" es ambigua (hay varias); se usa la de Juan Pablo Sáenz y Av. Amazonas
(TAX-170, La Carolina), la de mayor coincidencia de nombre.
"""
from __future__ import annotations

import time
from functools import lru_cache

from .. import config
from . import calculo as rutas
from ..fichas import leer_todas_las_fichas


@lru_cache(maxsize=1)
def _fichas() -> dict:
    return {f.id: f for f in leer_todas_las_fichas(config.ARCHIVOS_FICHAS)}


def lugar(id_ficha: str) -> dict:
    return _fichas()[id_ficha].metadata()


def escenario(maletas_ana: int = 2) -> tuple[dict, list[dict], str]:
    """Agenda manuscrita: 5 carreras, salida 07:45 de la parada de la Av. Amazonas.
    Ana lleva 3 maletas; en el escenario del enunciado una es de mano -> 2 grandes."""
    carreras = [
        {"pasajero": "Ana", "recogida": lugar("PS-01"), "destino": lugar("FRE-001"),
         "hora_recogida": None, "llegar_antes_de": "10:00", "maletas_grandes": maletas_ana},
        {"pasajero": "Luis", "recogida": lugar("MER-029"), "destino": lugar("MER-012"),
         "hora_recogida": "08:30", "llegar_antes_de": None},
        {"pasajero": "Marta", "recogida": lugar("ATR-148"), "destino": lugar("FRE-007"),
         "hora_recogida": None, "llegar_antes_de": "09:15"},
        {"pasajero": "Jorge", "recogida": lugar("PS-15"), "destino": lugar("FRE-016"),
         "hora_recogida": "11:00", "llegar_antes_de": None},
        {"pasajero": "Sra. Carmen", "recogida": lugar("FRE-023"), "destino": lugar("ATR-051"),
         "hora_recogida": "12:00", "llegar_antes_de": None, "edad": 78},
    ]
    return lugar("TAX-170"), carreras, "07:45"


def _tabla_orden(filas: list[dict]) -> list[str]:
    out = ["| # | Pasajero | Recogida → Destino | Llega a recoger | Sube | Llega | Límite | km vacío | km con pasajero |",
           "|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    for f in filas:
        limite = f["llegar_antes_de"] or (f"recoger {f['hora_recogida_agendada']}" if f["hora_recogida_agendada"] else "—")
        out.append(f"| {f['paso']} | {f['pasajero']} | {f['recogida']} → {f['destino']} | {f['llegada_a_recogida']} | "
                   f"{f['inicio_carrera']} | {f['llegada_a_destino']} | {limite} | {f['km_vacio_hasta_recogida']:.2f} | "
                   f"{f['km_con_pasajero']:.2f} |")
    return out


def main() -> None:
    origen, carreras, salida = escenario()
    t0 = time.time()
    r = rutas.ordenar_carreras_detalle(origen, carreras, salida)
    seg = time.time() - t0
    if r["estado"] not in ("ok", "no_factible"):
        print(r)
        return

    lineas = [
        "# Resultados de la tool de rutas (escenario de la agenda)",
        "",
        "Generado con `python -m taxiandes.rutas.comparar`. Distancias por calles (Dijkstra sobre "
        "`grafo_taxiandes_drive.graphml`), tiempos con las velocidades del Reglamento, sección 5.",
        f"Salida: **{r['salida']['lugar']}** a las {r['salida']['hora']}. Tiempo de cálculo: {seg:.1f} s "
        f"(incluye cargar el grafo).",
        "",
        f"## Orden sugerido ({r['metodo']}, {r['ordenes_evaluados']} órdenes evaluados, "
        f"{r['ordenes_que_cumplen_horarios']} cumplen todos los horarios) — estado: `{r['estado']}`",
        "",
        *_tabla_orden(r["orden_sugerido"]),
        "",
    ]
    if r.get("mensaje"):
        lineas += [f"> {r['mensaje']}", ""]
    c = r["comparacion"]
    lineas += [
        "## Comparación obligatoria",
        "",
        "| Método | Orden | Km en vacío | Horarios incumplidos |",
        "|---|---|---:|---|",
    ]
    for nombre, clave in (("**Fuerza bruta con horarios (sugerido)**", "fuerza_bruta"),
                          ("Vecino más cercano", "vecino_mas_cercano"),
                          ("Orden de la agenda", "orden_agenda"),
                          ("Referencia: fuerza bruta sin horarios", "minimo_km_sin_horarios")):
        x = c.get(clave)
        if not x:
            continue
        inc = "; ".join(x["incumplimientos"]) or "ninguno"
        lineas.append(f"| {nombre} | {' → '.join(x['orden'])} | {x['km_vacio']:.2f} | {inc} |")
    lineas += [
        "",
        f"**Lectura:** {r['lectura_comparacion']}",
        "",
        "La fuerza bruta evalúa los 120 órdenes y se queda con el de menos km en vacío **entre los que cumplen "
        "todos los horarios** (si ninguno cumple, el que sacrifica primero las carreras de menor prioridad, "
        "Reglamento, sección 6). El vecino más cercano solo mira la recogida más próxima: es rápido pero "
        "ignora los horarios. La fila de referencia muestra cuántos km cuestan las restricciones.",
        "",
        f"Costo de los km en vacío del orden sugerido para el conductor: USD {r['costo_km_vacio_usd']:.2f} "
        "(USD 0,18/km, Tarifario, sección 9).",
        "",
        "## Cobro de cada pasajero",
        "",
        "| Pasajero | km | Sube | Tarifa | Total | Detalle |",
        "|---|---:|---:|---|---:|---|",
    ]
    for f in r["orden_sugerido"]:
        d = f["datos_para_cobro"]
        cobro = rutas.calcular_cobro_detalle(**d)
        detalle = "; ".join(f"{x['concepto']}: {x['valor']}" for x in cobro["desglose"])
        lineas.append(f"| {f['pasajero']} | {d['km']:.2f} | {d['hora_inicio']} | {cobro['tarifa']} | "
                      f"**{cobro['total_texto']}** | {detalle} |")
    lineas += ["", f"Mapa: `{r.get('mapa', '')}` (azul = con pasajero, gris punteado = en vacío).", ""]

    salida_md = config.RAIZ / "docs" / "resultados_rutas.md"
    salida_md.write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas))
    print(f"\nEscrito {salida_md}")


if __name__ == "__main__":
    main()
