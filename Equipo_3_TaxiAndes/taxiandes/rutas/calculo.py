"""Agente 3 — Rutas (Integrante 2): orden de carreras y cobro de cada pasajero.

Dos cálculos que NO se mezclan (enunciado, sección 3):
- ordenar_carreras: el orden en que el conductor hace las carreras. Optimiza los
  km EN VACÍO (salida -> 1.ª recogida y destino de una -> recogida de la siguiente),
  respetando horas de recogida, horas de llegada requeridas, prioridades y capacidad.
  Fuerza bruta sobre las n! órdenes (5 carreras = 120), comparada con el vecino más
  cercano y con el orden de la agenda.
- calcular_cobro: lo que paga cada pasajero. Depende solo de su carrera
  (km recogida -> destino, hora de inicio) y del tarifario; el orden no lo cambia.

Distancias: Dijkstra sobre el grafo de calles (osmnx), no línea recta ni el LLM.
Tiempos: velocidades de planificación del Reglamento, sección 5, tramo por tramo
(la hora pico se evalúa con el reloj al recorrer cada calle).
Valores: todos salen de taxiandes.rutas.reglas, que los lee de base_conocimiento/.

Supuestos (el reglamento no los define; ver docs/rutas_y_cobro.md):
- "Sur": al sur de la latitud -0.235 (Panecillo / El Recreo); "valles": al este de
  la longitud -78.455 (Cumbayá, Tumbaco). El resto es hipercentro / centro-norte.
- Vías rápidas: calles del grafo llamadas "Simón Bolívar" o "Ruta Viva".
- Si el conductor llega antes de la hora de recogida, espera hasta esa hora.
"""
from __future__ import annotations

import itertools
import json
import math
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

from langchain_core.tools import tool

from .. import config
from .reglas import CITAS, a_hora, a_minutos, en_hora_pico, es_nocturna, reglas

LAT_SUR = -0.235
LON_VALLES = -78.455
_VIA_RAPIDA = re.compile(r"sim[oó]n bol[ií]var|ruta viva", re.IGNORECASE)
# Destinos con hora de llegada que tienen prioridad 1 (Reglamento, sección 6).
CATEGORIAS_PRIORIDAD_1 = {"aeropuerto", "terminal", "hospital", "clinica", "centro_salud", "salud"}
MAX_FUERZA_BRUTA = 8   # 8! = 40 320 órdenes; el reglamento permite 6 carreras por turno
DIR_SALIDAS = config.RAIZ / "salidas"


# ---------------------------------------------------------------------------
# Grafo y distancias
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def grafo():
    import osmnx as ox

    ruta = next(config.DIR_MAPA.glob("*.graphml"), None)
    if ruta is None:
        raise RuntimeError(f"No está el grafo de calles (*.graphml) en {config.DIR_MAPA}")
    return ox.load_graphml(ruta)


@lru_cache(maxsize=1)
def adyacencia() -> dict[int, list[tuple[int, float]]]:
    """Grafo simplificado: u -> [(v, metros)], con la calle más corta entre aristas paralelas.
    Dijkstra sobre esto es varias veces más rápido que sobre el MultiDiGraph de osmnx."""
    G = grafo()
    ady: dict[int, dict[int, float]] = {}
    for u, v, d in G.edges(data=True):
        largo = float(d.get("length", math.inf))
        fila = ady.setdefault(u, {})
        if largo < fila.get(v, math.inf):
            fila[v] = largo
    return {u: list(f.items()) for u, f in ady.items()}


def dijkstra_hasta(origen: int, objetivos: set[int]) -> dict[int, tuple[float, list[int]]]:
    """Caminos más cortos (en metros) desde origen a cada objetivo. Se detiene cuando ya
    fijó todos los objetivos, en vez de recorrer las 43 643 intersecciones."""
    import heapq

    ady = adyacencia()
    dist, pred, hechos = {origen: 0.0}, {}, set()
    pendientes = set(objetivos)
    cola = [(0.0, origen)]
    while cola and pendientes:
        d, u = heapq.heappop(cola)
        if u in hechos:
            continue
        hechos.add(u)
        pendientes.discard(u)
        for v, w in ady.get(u, ()):
            nd = d + w
            if nd < dist.get(v, math.inf):
                dist[v], pred[v] = nd, u
                heapq.heappush(cola, (nd, v))
    out = {}
    for t in objetivos:
        if t in hechos:
            camino = [t]
            while camino[-1] != origen:
                camino.append(pred[camino[-1]])
            out[t] = (dist[t], camino[::-1])
    return out


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _arista(G, u, v) -> dict:
    """De las aristas paralelas u->v, la más corta (la que usó Dijkstra)."""
    return min(G[u][v].values(), key=lambda d: d.get("length", math.inf))


def tipo_via(arista: dict, lat: float, lon: float) -> str:
    """'rapida' (Simón Bolívar, Ruta Viva), 'sur_valles' o 'centro' (Reglamento, sección 5)."""
    if _VIA_RAPIDA.search(str(arista.get("name") or "")):
        return "rapida"
    if lat < LAT_SUR or lon > LON_VALLES:
        return "sur_valles"
    return "centro"


def velocidad_kmh(tipo: str, minuto: float) -> float:
    """Velocidad de planificación del Reglamento, sección 5, para un tipo de vía y una hora."""
    R = reglas()
    if tipo == "rapida":
        return R.velocidad_vias_rapidas
    if tipo == "sur_valles":
        return R.velocidad_sur_valles
    return R.velocidad_centro_pico if en_hora_pico(minuto) else R.velocidad_centro


@dataclass
class Punto:
    nombre: str
    lat: float
    lon: float
    nodo: int
    snap_km: float              # distancia en línea recta del punto a su nodo del grafo
    categoria: str = ""

    @property
    def en_grafo(self) -> bool:
        return self.snap_km * 1000 <= config.DISTANCIA_MAX_GRAFO_M


@dataclass
class Tramo:
    km: float
    nodos: list[int]
    aproximado: bool = False    # sin camino en el grafo: línea recta × 1,4
    _segmentos: list[tuple[str, float]] | None = field(default=None, repr=False)

    def segmentos(self) -> list[tuple[str, float]]:
        """[(tipo de vía, km)] agrupando calles seguidas del mismo tipo. Se calcula una vez."""
        if self._segmentos is None:
            G = grafo()
            segs: list[list] = []
            for u, v in zip(self.nodos, self.nodos[1:]):
                d = _arista(G, u, v)
                nu = G.nodes[u]
                tipo = tipo_via(d, nu["y"], nu["x"])
                if segs and segs[-1][0] == tipo:
                    segs[-1][1] += d["length"] / 1000
                else:
                    segs.append([tipo, d["length"] / 1000])
            self._segmentos = [(t, k) for t, k in segs]
        return self._segmentos

    def minutos(self, inicio: float, a: Punto, b: Punto) -> float:
        """Minutos de viaje saliendo a la hora `inicio` (minutos desde 00:00). La hora pico
        se evalúa con el reloj al entrar a cada segmento."""
        R = reglas()
        # Del punto a su nodo y del último nodo al punto: velocidad del centro.
        t = inicio + (a.snap_km + b.snap_km) / R.velocidad_centro * 60
        if self.aproximado:
            return t - inicio + self.km / R.velocidad_centro * 60
        for tipo, km in self.segmentos():
            t = _avanzar(tipo, km, t)
        return t - inicio


def _avanzar(tipo: str, km: float, t: float) -> float:
    """Recorre km de un tipo de vía desde el minuto t. En el centro parte el recorrido
    justo donde empieza o termina la hora pico (07:00, 09:00, 17:00, 19:30)."""
    if tipo != "centro":
        return t + km / velocidad_kmh(tipo, t) * 60
    cortes = sorted(x for franja in reglas().franjas_pico for x in franja)
    while km > 1e-9:
        v = velocidad_kmh(tipo, t)
        dia, m = divmod(t, 1440)
        siguiente = next((c for c in cortes if c > m), cortes[0] + 1440)
        hasta_corte = v * (siguiente - m) / 60      # km que alcanza antes del cambio de franja
        if hasta_corte >= km:
            return t + km / v * 60
        km -= hasta_corte
        t = dia * 1440 + siguiente + 1e-6           # ya dentro de la nueva franja
    return t


def _punto(lugar: dict) -> Punto:
    G = grafo()
    lat, lon = float(lugar["lat"]), float(lugar["lon"])
    nodo = lugar.get("nodo_grafo")
    try:
        nodo = int(nodo) if nodo is not None else None
    except (TypeError, ValueError):
        nodo = None
    if nodo is None or nodo not in G.nodes:
        import osmnx as ox
        nodo = int(ox.distance.nearest_nodes(G, lon, lat))
    n = G.nodes[nodo]
    return Punto(str(lugar.get("nombre") or f"({lat:.5f}, {lon:.5f})"), lat, lon, nodo,
                 _haversine_km(lat, lon, n["y"], n["x"]), str(lugar.get("categoria") or ""))


class Distancias:
    """Matriz de caminos más cortos (Dijkstra por longitud) entre los puntos dados."""

    def __init__(self, puntos: list[Punto]):
        nodos = {p.nodo for p in puntos}
        self._tramos: dict[tuple[int, int], Tramo] = {}
        for s in nodos:
            for t, (metros, camino) in dijkstra_hasta(s, nodos).items():
                self._tramos[(s, t)] = Tramo(metros / 1000, camino)
        self._cache: dict[tuple[int, int, int, int], Tramo] = {}

    def tramo(self, a: Punto, b: Punto) -> Tramo:
        clave = (a.nodo, b.nodo, id(a), id(b))
        if clave in self._cache:
            return self._cache[clave]
        t = self._tramos.get((a.nodo, b.nodo))
        if t is None:  # calle de un solo sentido sin salida en el borde del grafo
            r = Tramo(_haversine_km(a.lat, a.lon, b.lat, b.lon) * 1.4, [a.nodo, b.nodo], aproximado=True)
        else:
            r = Tramo(t.km + a.snap_km + b.snap_km, t.nodos, _segmentos=t.segmentos())
        self._cache[clave] = r
        return r


# ---------------------------------------------------------------------------
# Validación de la entrada (sistema de control)
# ---------------------------------------------------------------------------

@dataclass
class Carrera:
    indice: int
    pasajero: str
    recogida: Punto
    destino: Punto
    hora_recogida: int | None
    llegar_antes_de: int | None
    pasajeros: int
    maletas_grandes: int
    adulto_mayor_o_discapacidad: bool
    prioridad: int = 3

    def datos_cobro(self, inicio: float, km: float) -> dict:
        tarifa_fija = "aeropuerto" if "aeropuerto" in (self.recogida.categoria, self.destino.categoria) else None
        return {"km": round(km, 2), "minutos_espera": 0, "hora_inicio": a_hora(inicio),
                "descuento": self.adulto_mayor_o_discapacidad, "tarifa_fija": tarifa_fija,
                "recargo_terminal": self.destino.categoria == "terminal",
                "maletas_grandes": self.maletas_grandes}


def _lugar_de(valor) -> tuple[dict | None, str | None]:
    """Acepta el dict del lugar o la respuesta completa de buscar_lugar."""
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except ValueError:
            return None, f"'{valor}' es texto: primero ubícalo con buscar_lugar"
    if not isinstance(valor, dict):
        return None, "falta"
    if valor.get("estado") == "ambiguo":
        return None, "es ambiguo: pregunta al usuario cuál de los candidatos es"
    if valor.get("estado") == "no_encontrado":
        return None, "no se encontró en el mapa"
    if isinstance(valor.get("lugar"), dict):
        valor = valor["lugar"]
    try:
        float(valor["lat"]), float(valor["lon"])
    except (KeyError, TypeError, ValueError):
        return None, "no tiene lat y lon: ubícalo con buscar_lugar"
    return valor, None


def _validar(origen, carreras, hora_salida) -> tuple[dict | None, list[Carrera], Punto | None, int | None]:
    """Devuelve (error, carreras, origen, salida). error es None si todo está bien."""
    R = reglas()
    faltan: list[str] = []
    try:
        salida = a_minutos(hora_salida)
    except (ValueError, TypeError):
        salida = None
        faltan.append(f"hora_salida válida en formato HH:MM (llegó {hora_salida!r})")
    o, err = _lugar_de(origen)
    if err:
        faltan.append(f"punto de salida: {err}")
    if not isinstance(carreras, list) or not carreras:
        faltan.append("la lista de carreras (ninguna recibida)")
        carreras = []
    if len(carreras) > R.max_carreras_agendadas:
        return ({"estado": "demasiadas_carreras",
                 "mensaje": f"Hay {len(carreras)} carreras y el máximo por turno es "
                            f"{R.max_carreras_agendadas} ({CITAS['max_carreras_agendadas']}). "
                            "Pregunta al conductor cuáles deja para otro turno."}, [], None, None)

    parsed: list[Carrera] = []
    exceso: list[str] = []
    for i, c in enumerate(carreras):
        nombre = (c or {}).get("pasajero") if isinstance(c, dict) else None
        etiqueta = f"carrera {i + 1}" + (f" ({nombre})" if nombre else "")
        if not isinstance(c, dict):
            faltan.append(f"{etiqueta}: no es un objeto con pasajero, recogida y destino")
            continue
        if not nombre:
            faltan.append(f"{etiqueta}: nombre del pasajero")
        rec, e1 = _lugar_de(c.get("recogida"))
        des, e2 = _lugar_de(c.get("destino"))
        if e1:
            faltan.append(f"{etiqueta}: punto de recogida {e1}")
        if e2:
            faltan.append(f"{etiqueta}: destino {e2}")
        horas = {}
        for campo in ("hora_recogida", "llegar_antes_de"):
            v = c.get(campo)
            if v in (None, "", "null"):
                horas[campo] = None
                continue
            try:
                horas[campo] = a_minutos(v)
            except ValueError:
                faltan.append(f"{etiqueta}: {campo} inválida ({v!r}, formato HH:MM)")
        try:
            pasajeros = int(c.get("pasajeros") or 1)
            maletas = int(c.get("maletas_grandes") or 0)
        except (TypeError, ValueError):
            faltan.append(f"{etiqueta}: pasajeros y maletas_grandes deben ser números")
            continue
        if pasajeros > R.max_pasajeros:
            exceso.append(f"{nombre or etiqueta} son {pasajeros} pasajeros y el máximo es {R.max_pasajeros}")
        if maletas > R.max_maletas_grandes:
            exceso.append(f"{nombre or etiqueta} lleva {maletas} maletas grandes y el máximo es "
                          f"{R.max_maletas_grandes}")
        if e1 or e2 or len(horas) < 2 or not nombre:
            continue
        edad = c.get("edad")
        try:
            mayor = edad is not None and int(edad) >= R.edad_descuento
        except (TypeError, ValueError):
            mayor = False
        prioritario = bool(mayor or c.get("adulto_mayor") or c.get("discapacidad"))
        parsed.append(Carrera(i, str(nombre), _punto(rec), _punto(des), horas["hora_recogida"],
                              horas["llegar_antes_de"], pasajeros, maletas, prioritario))

    if faltan:
        return ({"estado": "datos_incompletos",
                 "mensaje": "No puedo ordenar las carreras: faltan o son inválidos estos datos. "
                            "Pídeselos al conductor: " + "; ".join(faltan) + ".",
                 "faltan": faltan}, [], None, None)
    if exceso:
        return ({"estado": "capacidad_excedida",
                 "mensaje": "Antes de ordenar, resuelve con el conductor: " + "; ".join(exceso) +
                            f" ({CITAS['capacidad']}). Pregunta si alguna maleta es de mano o si la "
                            "carrera pasa a una camioneta de la cooperativa, y vuelve a llamar.",
                 "excesos": exceso}, [], None, None)

    for c in parsed:
        if c.llegar_antes_de is not None and c.destino.categoria in CATEGORIAS_PRIORIDAD_1:
            c.prioridad = 1
        elif c.adulto_mayor_o_discapacidad:
            c.prioridad = 2
    return None, parsed, _punto(o), salida


# ---------------------------------------------------------------------------
# Simulación de un orden y búsqueda del mejor
# ---------------------------------------------------------------------------

@dataclass
class Simulacion:
    orden: tuple[int, ...]
    filas: list[dict] = field(default_factory=list)
    tramos: list[tuple[str, Tramo]] = field(default_factory=list)   # ("vacio"|"pasajero", tramo)
    km_vacio: float = 0.0
    km_con_pasajero: float = 0.0
    incumplimientos: list[dict] = field(default_factory=list)
    hora_fin: float = 0.0

    def puntaje(self) -> tuple:
        """Primero cumplir horarios (los de mayor prioridad antes, Reglamento 6), luego menos km en vacío."""
        por_prio = [sum(1 for x in self.incumplimientos if x["prioridad"] == p) for p in (1, 2, 3)]
        atraso = sum(x["minutos"] for x in self.incumplimientos)
        return (*por_prio, round(atraso, 1), round(self.km_vacio, 4))


def simular(orden: tuple[int, ...], carreras: list[Carrera], origen: Punto, salida: int,
            D: Distancias) -> Simulacion:
    R = reglas()
    s = Simulacion(orden)
    t, pos = float(salida), origen
    for paso, i in enumerate(orden, 1):
        c = carreras[i]
        vacio = D.tramo(pos, c.recogida)
        llegada_rec = t + vacio.minutos(t, pos, c.recogida)
        inicio = llegada_rec
        if c.hora_recogida is not None:
            inicio = max(llegada_rec, c.hora_recogida)
            tarde = llegada_rec - c.hora_recogida
            if tarde > R.tolerancia_recogida_min:
                s.incumplimientos.append({
                    "pasajero": c.pasajero, "prioridad": c.prioridad, "minutos": round(tarde, 1),
                    "detalle": f"llega a recoger a {c.pasajero} a las {a_hora(llegada_rec)}, "
                               f"{tarde:.0f} min después de las {a_hora(c.hora_recogida)} (tolerancia "
                               f"{R.tolerancia_recogida_min} min, {CITAS['tolerancia_recogida']})"})
        viaje = D.tramo(c.recogida, c.destino)
        llegada_des = inicio + viaje.minutos(inicio, c.recogida, c.destino)
        cumple = True
        if c.llegar_antes_de is not None and llegada_des > c.llegar_antes_de:
            cumple = False
            s.incumplimientos.append({
                "pasajero": c.pasajero, "prioridad": c.prioridad,
                "minutos": round(llegada_des - c.llegar_antes_de, 1),
                "detalle": f"{c.pasajero} llegaría a {c.destino.nombre} a las {a_hora(llegada_des)} "
                           f"y debe llegar antes de las {a_hora(c.llegar_antes_de)}"})
        if c.hora_recogida is not None and llegada_rec - c.hora_recogida > R.tolerancia_recogida_min:
            cumple = False
        s.km_vacio += vacio.km
        s.km_con_pasajero += viaje.km
        s.tramos += [("vacio", vacio), ("pasajero", viaje)]
        s.filas.append({
            "paso": paso, "pasajero": c.pasajero,
            "recogida": c.recogida.nombre, "destino": c.destino.nombre,
            "km_vacio_hasta_recogida": round(vacio.km, 2),
            "llegada_a_recogida": a_hora(llegada_rec),
            "hora_recogida_agendada": a_hora(c.hora_recogida) if c.hora_recogida is not None else None,
            "inicio_carrera": a_hora(inicio),
            "llegada_a_destino": a_hora(llegada_des),
            "llegar_antes_de": a_hora(c.llegar_antes_de) if c.llegar_antes_de is not None else None,
            "km_con_pasajero": round(viaje.km, 2),
            "minutos_con_pasajero": round(llegada_des - inicio),
            "tarifa": "nocturna" if es_nocturna(int(inicio)) else "diurna",
            "prioridad": c.prioridad,
            "cumple_horario": cumple,
            "datos_para_cobro": c.datos_cobro(inicio, viaje.km),
        })
        t, pos = llegada_des, c.destino
    s.hora_fin = t
    return s


def fuerza_bruta(carreras, origen, salida, D, solo_km: bool = False) -> tuple[Simulacion, int]:
    """Evalúa los n! órdenes. solo_km=True ignora los horarios (referencia de cuánto
    cuestan las restricciones en km)."""
    clave = (lambda s: s.km_vacio) if solo_km else (lambda s: s.puntaje())
    mejor, n, factibles = None, 0, 0
    for orden in itertools.permutations(range(len(carreras))):
        n += 1
        s = simular(orden, carreras, origen, salida, D)
        factibles += not s.incumplimientos
        if mejor is None or clave(s) < clave(mejor):
            mejor = s
    fuerza_bruta.factibles = factibles
    return mejor, n


def vecino_mas_cercano(carreras, origen, salida, D) -> Simulacion:
    """Heurística: siempre va a la recogida más cercana (en km por calles) que falte."""
    pendientes, orden, pos = set(range(len(carreras))), [], origen
    while pendientes:
        i = min(pendientes, key=lambda j: D.tramo(pos, carreras[j].recogida).km)
        orden.append(i)
        pendientes.remove(i)
        pos = carreras[i].destino
    return simular(tuple(orden), carreras, origen, salida, D)


# ---------------------------------------------------------------------------
# Tool: ordenar_carreras
# ---------------------------------------------------------------------------

def _resumen(s: Simulacion, carreras: list[Carrera]) -> dict:
    return {"orden": [carreras[i].pasajero for i in s.orden], "km_vacio": round(s.km_vacio, 2),
            "incumplimientos": [x["detalle"] for x in s.incumplimientos]}


def ordenar_carreras_detalle(origen, carreras, hora_salida, generar_mapa: bool = True) -> dict:
    error, cs, o, salida = _validar(origen, carreras, hora_salida)
    if error:
        return error
    R = reglas()
    D = Distancias([o, *[c.recogida for c in cs], *[c.destino for c in cs]])

    factibles = None
    if len(cs) <= MAX_FUERZA_BRUTA:
        mejor, evaluados = fuerza_bruta(cs, o, salida, D)
        factibles = fuerza_bruta.factibles
        metodo = "fuerza bruta"
    else:  # no ocurre con el límite del reglamento (6), pero no se cuelga si cambia
        mejor, evaluados, metodo = vecino_mas_cercano(cs, o, salida, D), 1, "vecino más cercano"
    agenda = simular(tuple(range(len(cs))), cs, o, salida, D)
    vecino = vecino_mas_cercano(cs, o, salida, D)
    sin_horarios = fuerza_bruta(cs, o, salida, D, solo_km=True)[0] if len(cs) <= MAX_FUERZA_BRUTA else None

    advertencias = []
    for p in {id(p): p for p in [o, *[c.recogida for c in cs], *[c.destino for c in cs]]}.values():
        if not p.en_grafo:
            advertencias.append(f"{p.nombre} queda a {p.snap_km:.1f} km de la calle más cercana del grafo: "
                                "sus km y tiempos son aproximados.")
    if any(t.aproximado for _, t in mejor.tramos):
        advertencias.append("Algún tramo no tiene camino en el grafo; se estimó con línea recta × 1,4.")

    ahorro = agenda.km_vacio - mejor.km_vacio
    if mejor.incumplimientos:
        lectura = ("Ningún orden cumple todos los horarios. El sugerido es el que incumple menos horarios de "
                   "mayor prioridad y con menos atraso (Reglamento, sección 6); los km en vacío solo desempatan.")
    elif not agenda.incumplimientos:
        lectura = (f"El orden sugerido ahorra {ahorro:.2f} km en vacío frente al orden de la agenda."
                   if ahorro > 0.005 else "El orden de la agenda ya era el de menos km en vacío.")
    else:
        lectura = (f"El orden de la agenda NO es válido: incumple {len(agenda.incumplimientos)} horario(s). "
                   + (f"Recorre {-ahorro:.2f} km menos en vacío, pero solo porque no respeta los horarios; "
                      if ahorro < 0 else f"Además, el orden sugerido ahorra {ahorro:.2f} km en vacío; ")
                   + "el orden sugerido es el de menos km entre los que sí cumplen.")
    r = {
        "estado": "ok" if not mejor.incumplimientos else "no_factible",
        "metodo": metodo,
        "ordenes_evaluados": evaluados,
        "ordenes_que_cumplen_horarios": factibles,
        "salida": {"lugar": o.nombre, "hora": a_hora(salida)},
        "orden_sugerido": mejor.filas,
        "km_vacio_orden_sugerido": round(mejor.km_vacio, 2),
        "km_vacio_orden_agenda": round(agenda.km_vacio, 2),
        "ahorro_km_vacio": round(ahorro, 2),
        "ahorro_pct": round(100 * ahorro / agenda.km_vacio, 1) if agenda.km_vacio else 0.0,
        "orden_agenda_cumple_horarios": not agenda.incumplimientos,
        "lectura_comparacion": lectura,
        "costo_km_vacio_usd": round(mejor.km_vacio * R.costo_km_vacio, 2),
        "km_con_pasajero_total": round(mejor.km_con_pasajero, 2),
        "hora_fin": a_hora(mejor.hora_fin),
        "comparacion": {
            "fuerza_bruta": _resumen(mejor, cs),
            "orden_agenda": _resumen(agenda, cs),
            "vecino_mas_cercano": _resumen(vecino, cs),
            **({"minimo_km_sin_horarios": _resumen(sin_horarios, cs)} if sin_horarios else {}),
        },
        "citas": [CITAS["velocidades"], CITAS["tolerancia_recogida"], CITAS["prioridad"],
                  CITAS["capacidad"], CITAS["costo_km_vacio"]],
    }
    if mejor.incumplimientos:
        r["mensaje"] = ("ATENCIÓN: ningún orden cumple todos los horarios. Infórmalo al conductor ANTES de "
                        "proponer la ruta: debe avisar al pasajero y a la central (Reglamento, sección 3). "
                        "El orden sugerido sacrifica primero las carreras de menor prioridad "
                        "(Reglamento, sección 6): " + "; ".join(x["detalle"] for x in mejor.incumplimientos) + ".")
    if advertencias:
        r["advertencias"] = advertencias
    if generar_mapa:
        from .mapa import dibujar_ruta
        r["mapa"] = str(dibujar_ruta(o, [cs[i] for i in mejor.orden], mejor.tramos, grafo(),
                                     DIR_SALIDAS / "ruta_carreras.html"))
    return r


@tool
def ordenar_carreras(origen: dict, carreras: list[dict], hora_salida: str) -> str:
    """Ordena las carreras del conductor para recorrer la menor cantidad de km EN VACÍO
    (sin pasajero), respetando horas de recogida, horas de llegada requeridas, prioridades
    y capacidad del vehículo. Calcula distancias reales por calles (Dijkstra) y prueba
    todos los órdenes posibles (fuerza bruta).
    - origen: el lugar de salida tal como lo devolvió buscar_lugar (con lat y lon).
    - carreras: [{"pasajero": "Ana", "recogida": {...lugar...}, "destino": {...lugar...},
      "hora_recogida": "08:30" o null, "llegar_antes_de": "10:00" o null,
      "pasajeros": 1, "maletas_grandes": 0, "edad": 78 o null, "discapacidad": false}]
      Los lugares deben venir de buscar_lugar; nunca inventes coordenadas.
    - hora_salida: "HH:MM".
    Devuelve JSON con el orden sugerido, la hora estimada de cada recogida y llegada,
    los km en vacío del orden sugerido y del orden de la agenda, y "datos_para_cobro"
    de cada pasajero para pasarlos a calcular_cobro.
    Si estado es "capacidad_excedida" o "datos_incompletos", pregunta al conductor lo que
    indica "mensaje" y vuelve a llamar. Si es "no_factible", avisa primero que no se
    puede cumplir algún horario y luego muestra el orden sugerido."""
    return json.dumps(ordenar_carreras_detalle(origen, carreras, hora_salida), ensure_ascii=False)


# ---------------------------------------------------------------------------
# Tool: cotizar_viaje (de un lugar a otro)
# ---------------------------------------------------------------------------

def cotizar_viaje_detalle(recogida, destino, hora_inicio, minutos_espera: float = 0,
                          descuento: bool = False, maletas_grandes: int = 0) -> dict:
    """Km por calles, tiempo estimado y cobro de UNA carrera de recogida a destino."""
    faltan = []
    rec, e1 = _lugar_de(recogida)
    des, e2 = _lugar_de(destino)
    if e1:
        faltan.append(f"recogida: {e1}")
    if e2:
        faltan.append(f"destino: {e2}")
    try:
        inicio = a_minutos(hora_inicio)
    except (ValueError, TypeError):
        faltan.append(f"hora_inicio en formato HH:MM (llegó {hora_inicio!r})")
    if faltan:
        return {"estado": "datos_incompletos", "mensaje": "Faltan datos: " + "; ".join(faltan) + ".",
                "faltan": faltan}
    a, b = _punto(rec), _punto(des)
    D = Distancias([a, b])
    t = D.tramo(a, b)
    minutos = t.minutos(inicio, a, b)
    tarifa_fija = "aeropuerto" if "aeropuerto" in (a.categoria, b.categoria) else None
    cobro = calcular_cobro_detalle(round(t.km, 2), minutos_espera, hora_inicio, descuento, tarifa_fija,
                                   b.categoria == "terminal", maletas_grandes)
    r = {"estado": cobro["estado"], "recogida": a.nombre, "destino": b.nombre,
         "km_por_calles": round(t.km, 2),
         "km_linea_recta": round(_haversine_km(a.lat, a.lon, b.lat, b.lon), 2),
         "minutos_estimados": round(minutos), "hora_inicio": a_hora(inicio),
         "hora_llegada_estimada": a_hora(inicio + minutos),
         "cobro": cobro, "citas": [CITAS["velocidades"]]}
    adv = [f"{p.nombre} queda a {p.snap_km:.1f} km de la calle más cercana del grafo: km y tiempo aproximados."
           for p in (a, b) if not p.en_grafo]
    if t.aproximado:
        adv.append("No hay camino en el grafo entre estos puntos; se estimó con línea recta × 1,4.")
    if adv:
        r["advertencias"] = adv
    return r


@tool
def cotizar_viaje(recogida: dict, destino: dict, hora_inicio: str, minutos_espera: float = 0,
                  descuento: bool = False, maletas_grandes: int = 0) -> str:
    """Responde "¿cuánto cuesta / cuánto tardo de A a B?" para UNA carrera: km por calles
    (Dijkstra), tiempo estimado con las velocidades del reglamento, y cobro con desglose.
    - recogida, destino: lugares tal como los devolvió buscar_lugar (con lat y lon).
    - hora_inicio: "HH:MM", hora en que sube el pasajero (define tarifa diurna o nocturna).
    - descuento: true si es adulto mayor (65+) o persona con discapacidad.
    Para varias carreras de una agenda usa ordenar_carreras."""
    return json.dumps(cotizar_viaje_detalle(recogida, destino, hora_inicio, minutos_espera, descuento,
                                            maletas_grandes), ensure_ascii=False)


# ---------------------------------------------------------------------------
# Tool: calcular_cobro
# ---------------------------------------------------------------------------

def _usd(x: Decimal) -> str:
    """'USD 1,80'; con 3 decimales si hace falta (0,785), para que el redondeo se entienda."""
    x = Decimal(x).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    txt = f"{x:.2f}" if x == x.quantize(Decimal("0.01")) else f"{x:.3f}"
    return "USD " + txt.replace(".", ",")


def _num_es(x: Decimal) -> str:
    return f"{x.normalize():f}".replace(".", ",")


def redondear(valor: Decimal) -> Decimal:
    """A los 5 centavos más cercanos (Tarifario, sección 8). Un empate (0,875) sube: 0,90."""
    paso = Decimal(str(reglas().redondeo))
    return ((valor / paso).quantize(Decimal(1), rounding=ROUND_HALF_UP) * paso).quantize(Decimal("0.01"))


def calcular_cobro_detalle(km, minutos_espera, hora_inicio, descuento: bool = False,
                           tarifa_fija: str | None = None, recargo_terminal: bool = False,
                           maletas_grandes: int = 0) -> dict:
    R = reglas()
    errores = []
    try:
        km = Decimal(str(km))
        if km < 0:
            errores.append("km no puede ser negativo")
    except Exception:
        errores.append(f"km debe ser un número (llegó {km!r})")
    try:
        minutos_espera = Decimal(str(minutos_espera or 0))
        if minutos_espera < 0:
            errores.append("minutos_espera no puede ser negativo")
    except Exception:
        errores.append(f"minutos_espera debe ser un número (llegó {minutos_espera!r})")
    try:
        inicio = a_minutos(hora_inicio)
    except (ValueError, TypeError):
        errores.append(f"hora_inicio en formato HH:MM (llegó {hora_inicio!r})")
    if tarifa_fija not in (None, "", "aeropuerto"):
        errores.append(f"tarifa_fija solo puede ser 'aeropuerto' o vacía (llegó {tarifa_fija!r}); "
                       "los terminales van por taxímetro con recargo_terminal=true")
    try:
        maletas_grandes = int(maletas_grandes or 0)
        if maletas_grandes > R.max_maletas_grandes:
            errores.append(f"{maletas_grandes} maletas grandes superan el máximo de {R.max_maletas_grandes} "
                           f"({CITAS['capacidad']}): pregunta si alguna es de mano o si pasa a camioneta")
    except (TypeError, ValueError):
        errores.append("maletas_grandes debe ser un número entero")
    if errores:
        return {"estado": "datos_invalidos", "mensaje": "No puedo calcular el cobro: " + "; ".join(errores) + ".",
                "errores": errores}

    D = lambda x: Decimal(str(x))  # noqa: E731
    noche = es_nocturna(inicio)
    tarifa = "nocturna" if noche else "diurna"
    desglose, notas = [], []

    if tarifa_fija == "aeropuerto":
        valor = D(R.tarifa_aeropuerto)
        desglose.append({"concepto": "Tarifa fija aeropuerto (sin taxímetro)", "valor": _usd(valor),
                         "cita": CITAS["tarifa_aeropuerto"]})
        tarifa = "fija"
        if descuento:
            notas.append(f"El descuento no se aplica sobre las tarifas fijas ({CITAS['descuento']}).")
    else:
        valor_km = D(R.valor_km_nocturno if noche else R.valor_km_diurno)
        p_arr = D(R.arranque)
        p_km = km * valor_km
        p_esp = minutos_espera * D(R.valor_minuto_espera)
        desglose += [
            {"concepto": "Arranque", "valor": _usd(p_arr), "cita": CITAS["arranque"]},
            {"concepto": f"{_num_es(km)} km × {_usd(valor_km)} ({tarifa})", "valor": _usd(p_km),
             "cita": CITAS["valor_km_nocturno"] if noche else CITAS["valor_km_diurno"]},
            {"concepto": f"{_num_es(minutos_espera)} min de espera × {_usd(D(R.valor_minuto_espera))}",
             "valor": _usd(p_esp), "cita": CITAS["valor_minuto_espera"]},
        ]
        valor = p_arr + p_km + p_esp
        minima = D(R.minima_nocturna if noche else R.minima_diurna)
        if valor < minima:
            desglose.append({"concepto": f"Se aplica la carrera mínima {tarifa} (el cálculo daba {_usd(valor)})",
                             "valor": _usd(minima), "cita": CITAS["minima"]})
            valor = minima
        if descuento:
            con_desc = max(valor * (1 - D(R.descuento)), minima / 2)
            desglose.append({"concepto": f"Descuento {int(R.descuento * 100)} % (adulto mayor o discapacidad)"
                                         + (", tope: mitad de la carrera mínima" if con_desc == minima / 2 else ""),
                             "valor": "-" + _usd(valor - con_desc), "cita": CITAS["descuento"]})
            valor = con_desc
            notas.append("El descuento se aplica al valor del taxímetro; los recargos se suman después, "
                         "sin descuento (interpretación: el tarifario dice 'sobre el valor calculado').")
        if recargo_terminal:
            desglose.append({"concepto": "Recargo terminal terrestre", "valor": _usd(D(R.recargo_terminal)),
                             "cita": CITAS["recargo_terminal"]})
            valor += D(R.recargo_terminal)

    if maletas_grandes > 1:
        extra = D(R.recargo_maleta_extra) * (maletas_grandes - 1)
        desglose.append({"concepto": f"{maletas_grandes - 1} maleta(s) grande(s) adicional(es) a la primera",
                         "valor": _usd(extra), "cita": CITAS["recargo_maleta_extra"]})
        valor += extra

    total = redondear(valor)
    if total != valor:
        desglose.append({"concepto": f"Redondeo a 5 centavos (de {_usd(valor)})", "valor": _usd(total),
                         "cita": CITAS["redondeo"]})
    r = {"estado": "ok", "tarifa": tarifa, "total": float(total), "total_texto": _usd(total),
         "desglose": desglose}
    if notas:
        r["notas"] = notas
    return r


@tool
def calcular_cobro(km: float, minutos_espera: float, hora_inicio: str, descuento: bool = False,
                   tarifa_fija: str | None = None, recargo_terminal: bool = False,
                   maletas_grandes: int = 0) -> str:
    """Calcula lo que paga UN pasajero según el tarifario de TaxiAndes, con desglose y citas:
    arranque + km + espera, tarifa diurna/nocturna según hora_inicio, carrera mínima,
    descuento del 50 % (adultos mayores de 65+ o personas con discapacidad; nunca sobre
    la tarifa fija), recargos de terminal y de maletas, y redondeo a 5 centavos.
    - km: km con pasajero (recogida -> destino), de ordenar_carreras; nunca los inventes.
    - minutos_espera: minutos de espera o tráfico detenido (0 si no hubo).
    - hora_inicio: "HH:MM", la hora en que el pasajero sube.
    - tarifa_fija: "aeropuerto" si la carrera va o viene del aeropuerto; si no, null.
    - recargo_terminal: true si el destino es el terminal de Quitumbe o de Carcelén.
    - maletas_grandes: cuántas lleva (la primera no paga).
    Usa los "datos_para_cobro" que devuelve ordenar_carreras para cada pasajero."""
    return json.dumps(calcular_cobro_detalle(km, minutos_espera, hora_inicio, descuento, tarifa_fija,
                                             recargo_terminal, maletas_grandes), ensure_ascii=False)
