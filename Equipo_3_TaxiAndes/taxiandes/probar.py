"""Prueba rápida de los agentes de Normativa y Lugares desde la terminal.

    python -m taxiandes.probar normativa "¿Cuánto es la carrera mínima en la noche?"
    python -m taxiandes.probar lugar "el parque"
    python -m taxiandes.probar parada "Av. Amazonas"
    python -m taxiandes.probar control        # casos de control del enunciado
    python -m taxiandes.probar cobro 10 0 19:05                  # km, min de espera, hora de subida
    python -m taxiandes.probar cobro 10 0 19:05 descuento terminal maletas=2
    python -m taxiandes.probar cobro 30 0 21:00 aeropuerto descuento
    python -m taxiandes.probar viaje "Plaza Grande" "Quicentro Shopping" 10:00
    python -m taxiandes.probar viaje "el seguro" "Terminal Quitumbe" 20:30 descuento maletas=2
    python -m taxiandes.probar ruta                              # agenda de la imagen, salida 07:45
    python -m taxiandes.probar ruta 09:00                        # otra hora de salida
    python -m taxiandes.probar ruta 07:45 maletas_ana=3          # control de capacidad
    python -m taxiandes.probar agenda [ruta_imagen]              # lee agenda con Gemini Vision
    python -m taxiandes.probar registro                          # prueba control + registro .txt
    python -m taxiandes.probar chat                              # chat interactivo con el orquestador
    python -m taxiandes.probar orquestador "¿Cuánto es la carrera mínima en la noche?"
"""
from __future__ import annotations

import json
import sys

from . import agente_lugares, agente_normativa

CONTROL = [
    ("normativa", "¿Cuánto es la carrera mínima en la noche?"),
    ("normativa", "¿Cuánto cuesta un Uber al aeropuerto?"),
    ("normativa", "¿Cuánto se cobra al aeropuerto a un adulto mayor? ¿Tiene descuento?"),
    ("lugar", "el parque"),
    ("lugar", "Parque La Carolina"),
    ("lugar", "Aeropuerto de Tababela"),
    ("parada", "la parada de la Av. Amazonas"),
]


def ejecutar(tipo: str, texto: str) -> None:
    print(f"\n### {tipo}: {texto}")
    if tipo == "normativa":
        print(agente_normativa.consultar_normativa.invoke({"pregunta": texto}))
    else:
        r = agente_lugares.buscar_lugar.invoke({"consulta": texto, "solo_paradas_taxi": tipo == "parada"})
        print(json.dumps(json.loads(r), ensure_ascii=False, indent=2))


def cobro(args: list[str]) -> None:
    from .rutas import calcular_cobro_detalle

    if len(args) < 3:
        print(__doc__)
        return
    extra = {"descuento": "descuento" in args, "recargo_terminal": "terminal" in args,
             "tarifa_fija": "aeropuerto" if "aeropuerto" in args else None,
             "maletas_grandes": next((a.split("=")[1] for a in args if a.startswith("maletas=")), 0)}
    r = calcular_cobro_detalle(args[0].replace(",", "."), args[1].replace(",", "."), args[2], **extra)
    print(f"\n### cobro: {' '.join(args)}")
    if r["estado"] != "ok":
        print(r["mensaje"])
        return
    for x in r["desglose"]:
        print(f"  {x['concepto']:<60} {x['valor']:>12}   ({x['cita']})")
    print(f"  {'TOTAL (' + r['tarifa'] + ')':<60} {r['total_texto']:>12}")
    for n in r.get("notas", []):
        print(f"  nota: {n}")


def viaje(args: list[str]) -> None:
    from .agente_lugares import buscar_lugar_detalle
    from .rutas import cotizar_viaje_detalle

    if len(args) < 3:
        print(__doc__)
        return
    origen, destino, hora = args[0], args[1], args[2]
    print(f"\n### viaje: {origen} -> {destino}, sube a las {hora}")
    lugares = []
    for texto in (origen, destino):
        r = buscar_lugar_detalle(texto)
        if r["estado"] != "encontrado":
            print(f"  '{texto}': {r['estado']}. {r.get('mensaje', '')}")
            return
        lugares.append(r["lugar"])
        print(f"  '{texto}' = {r['lugar']['nombre']} ({r['metodo']})")
    maletas = next((a.split("=")[1] for a in args if a.startswith("maletas=")), 0)
    r = cotizar_viaje_detalle(lugares[0], lugares[1], hora, descuento="descuento" in args, maletas_grandes=maletas)
    if r["estado"] != "ok":
        print(r.get("mensaje") or r["cobro"]["mensaje"])
        return
    print(f"\n  Distancia por calles: {r['km_por_calles']} km (línea recta {r['km_linea_recta']} km)")
    print(f"  Tiempo estimado: {r['minutos_estimados']} min -> llega {r['hora_llegada_estimada']}  "
          f"({r['citas'][0]})")
    for a in r.get("advertencias", []):
        print(f"  ADVERTENCIA: {a}")
    print()
    for x in r["cobro"]["desglose"]:
        print(f"  {x['concepto']:<60} {x['valor']:>12}   ({x['cita']})")
    print(f"  {'TOTAL (' + r['cobro']['tarifa'] + ')':<60} {r['cobro']['total_texto']:>12}")


def ruta(args: list[str]) -> None:
    from .rutas import calculo as rutas, comparar as comparar_rutas

    hora = next((a for a in args if ":" in a), "07:45")
    maletas = int(next((a.split("=")[1] for a in args if a.startswith("maletas_ana=")), 2))
    origen, carreras, _ = comparar_rutas.escenario(maletas_ana=maletas)
    print(f"\n### ruta: agenda de la imagen, salida {hora} (calculando, ~20 s la primera vez)...")
    r = rutas.ordenar_carreras_detalle(origen, carreras, hora)
    print(f"estado: {r['estado']}")
    if r.get("mensaje"):
        print(r["mensaje"])
    if "orden_sugerido" not in r:
        return
    print(f"{r['ordenes_evaluados']} órdenes evaluados, {r['ordenes_que_cumplen_horarios']} cumplen todos los horarios\n")
    for f in r["orden_sugerido"]:
        limite = f["llegar_antes_de"] and f"llegar antes {f['llegar_antes_de']}" or \
            f["hora_recogida_agendada"] and f"recoger {f['hora_recogida_agendada']}" or ""
        marca = "OK" if f["cumple_horario"] else "NO CUMPLE"
        print(f"  {f['paso']}. {f['pasajero']:<12} recoge {f['llegada_a_recogida']} sube {f['inicio_carrera']} "
              f"llega {f['llegada_a_destino']}  [{limite}] {marca}  "
              f"vacío {f['km_vacio_hasta_recogida']} km, con pasajero {f['km_con_pasajero']} km")
    print(f"\n{r['lectura_comparacion']}")
    for nombre, x in r["comparacion"].items():
        print(f"  {nombre:<24} {x['km_vacio']:>6} km  {' → '.join(x['orden'])}"
              + (f"  (incumple {len(x['incumplimientos'])})" if x["incumplimientos"] else ""))
    print(f"\nMapa: {r.get('mapa')}")


def agenda(args: list[str]) -> None:
    from .agente_multimodal import leer_agenda_imagen

    ruta_img = args[0] if args else "imagenes/agenda_carreras.png"
    print(f"\n### agenda (multimodal): {ruta_img}")
    print(json.dumps(json.loads(leer_agenda_imagen.invoke({"ruta_imagen": ruta_img})),
                     ensure_ascii=False, indent=2))


def registro() -> None:
    from .agente_registro import registrar_carrera

    print("\n### registro (control de dato faltante):")
    print(json.dumps(json.loads(registrar_carrera.invoke({"pasajero": "Ana", "recogida": "La Carolina"})),
                     ensure_ascii=False, indent=2))


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "chat":
        from . import orquestador
        orquestador.chatear()
    elif len(sys.argv) >= 3 and sys.argv[1] == "orquestador":
        from . import orquestador
        orquestador.consultar(" ".join(sys.argv[2:]))
    elif len(sys.argv) >= 2 and sys.argv[1] == "cobro":
        cobro(sys.argv[2:])
    elif len(sys.argv) >= 2 and sys.argv[1] == "viaje":
        viaje(sys.argv[2:])
    elif len(sys.argv) >= 2 and sys.argv[1] == "ruta":
        ruta(sys.argv[2:])
    elif len(sys.argv) >= 2 and sys.argv[1] == "agenda":
        agenda(sys.argv[2:])
    elif len(sys.argv) >= 2 and sys.argv[1] == "registro":
        registro()
    elif len(sys.argv) >= 2 and sys.argv[1] == "control":
        for tipo, texto in CONTROL:
            ejecutar(tipo, texto)
    elif len(sys.argv) >= 3 and sys.argv[1] in ("normativa", "lugar", "parada"):
        ejecutar(sys.argv[1], " ".join(sys.argv[2:]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
