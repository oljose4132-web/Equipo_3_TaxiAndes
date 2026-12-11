# Agente 3 — Rutas y cobro (Integrante 2)

Dos tools de cálculo que **no se mezclan** (enunciado, sección 3):

| Tool | Qué calcula | Depende de |
|---|---|---|
| `ordenar_carreras` | El orden en que el conductor hace las carreras, minimizando los **km en vacío** | Grafo de calles + horarios + reglamento |
| `calcular_cobro` | Lo que paga **cada pasajero** | Solo su carrera (km, hora de subida) + tarifario |
| `cotizar_viaje` | "¿Cuánto cuesta y cuánto tardo de A a B?" para una sola carrera: km por calles, tiempo y cobro | Las dos anteriores |

Para probar desde la terminal (los lugares se buscan con el agente de Lugares, que usa la API):

```bash
python -m taxiandes.probar viaje "Plaza Grande" "Quicentro Shopping" 10:00
python -m taxiandes.probar viaje "el seguro" "Terminal Quitumbe" 20:30 descuento maletas=2
python -m taxiandes.probar cobro 10 0 19:05 descuento terminal maletas=2
python -m taxiandes.probar ruta 09:00
```

## Archivos

| Archivo | Contenido |
|---|---|
| `taxiandes/rutas/reglas.py` | Lee del tarifario y del reglamento los 25 valores que usan las tools (tarifas, horarios, velocidades, capacidad), cada uno con su cita |
| `taxiandes/rutas/calculo.py` | Las tools: `ordenar_carreras`, `calcular_cobro` y `cotizar_viaje` |
| `taxiandes/rutas/mapa.py` | Mapa `folium` de la ruta (requisito 7 de los lineamientos) |
| `taxiandes/rutas/comparar.py` | Escenario de la agenda y comparación obligatoria → `docs/resultados_rutas.md` |
| `tests/test_rutas_cobro.py` | 20 pruebas sin API key: casos de control 4 y 5, sistema de control, óptimo de fuerza bruta |

## Cómo ejecutarlo

Desde `Equipo_3_TaxiAndes/` (no necesita API key):

```bash
python -m taxiandes.rutas.comparar            # escenario de la agenda + comparación + mapa
python -m unittest tests.test_rutas_cobro -v  # 20 pruebas (~35 s: carga el grafo)
```

El mapa queda en `salidas/ruta_carreras.html` (se abre con el navegador).

## Los valores vienen de la normativa, no del código ni del modelo

`reglas.py` **no tiene ninguna tarifa escrita a mano**: las busca en los `.txt` de
`base_conocimiento/` con expresiones regulares ("Arranque (bandera): USD 0,50", "Nocturna: USD 1,75", …).
Si un valor cambia en el documento, las tools lo usan sin tocar el código. Si la redacción cambia y un
valor ya no se encuentra, se lanza un error que nombra el valor, en vez de usar un número viejo.
`tests/test_rutas_cobro.py::TestReglas` comprueba los 25 valores.

## Cómo lo usa el orquestador (Integrante 4)

```python
from taxiandes.agente_lugares import buscar_lugar
from taxiandes.agente_normativa import consultar_normativa
from taxiandes.rutas import ordenar_carreras, calcular_cobro, cotizar_viaje

tools = [consultar_normativa, buscar_lugar, ordenar_carreras, calcular_cobro, cotizar_viaje]
```

Flujo esperado:
1. `buscar_lugar` para el punto de salida y para cada recogida y destino. Si alguno sale `ambiguo`,
   preguntar al conductor cuál es.
2. `ordenar_carreras(origen, carreras, hora_salida)` con los lugares tal como los devolvió `buscar_lugar`
   (acepta el dict `lugar` o la respuesta completa).
3. Para cada pasajero, `calcular_cobro(**datos_para_cobro)`: `ordenar_carreras` ya devuelve esos datos
   (km con pasajero, hora de subida, descuento, tarifa fija, recargo de terminal y maletas).

### Entrada de `ordenar_carreras`

```json
{
  "origen": {"nombre": "Parada …Av. Amazonas…", "lat": -0.1806, "lon": -78.4867, "nodo_grafo": 4222903576},
  "carreras": [
    {"pasajero": "Ana", "recogida": {…lugar…}, "destino": {…lugar…},
     "hora_recogida": null, "llegar_antes_de": "10:00", "maletas_grandes": 2},
    {"pasajero": "Sra. Carmen", "recogida": {…}, "destino": {…},
     "hora_recogida": "12:00", "edad": 78}
  ],
  "hora_salida": "07:45"
}
```

Campos opcionales de cada carrera: `hora_recogida`, `llegar_antes_de`, `pasajeros` (1), `maletas_grandes` (0),
`edad`, `adulto_mayor`, `discapacidad`.

### Estados que devuelve (sistema de control)

| `estado` | Cuándo | Qué hace el orquestador |
|---|---|---|
| `ok` | Hay un orden que cumple todos los horarios | Muestra el orden, los km y llama a `calcular_cobro` |
| `no_factible` | Ningún orden cumple todos los horarios | **Primero** avisa qué horario no se cumple (Reglamento 3), después muestra el orden sugerido |
| `capacidad_excedida` | Más de 4 pasajeros o más de 2 maletas grandes (Reglamento 7) | Pregunta si alguna maleta es de mano o si pasa a camioneta; vuelve a llamar |
| `datos_incompletos` | Falta pasajero, lugar sin coordenadas, lugar ambiguo, hora mal escrita | Pide al conductor lo que lista `faltan` |
| `demasiadas_carreras` | Más de 6 carreras (Reglamento 2) | Pregunta cuáles deja para otro turno |

`calcular_cobro` devuelve `datos_invalidos` si los km o la hora no son válidos, o si hay más de 2 maletas.

## Algoritmo de `ordenar_carreras`

1. **Puntos al grafo.** Cada lugar trae `nodo_grafo` (calculado al indexar). Si no lo trae, se busca con
   `ox.distance.nearest_nodes`.
2. **Matriz de caminos.** Dijkstra por longitud desde cada punto (11 en el escenario) sobre el grafo
   simplificado (la calle más corta entre aristas paralelas). Se detiene en cuanto encuentra los 11
   puntos, en vez de recorrer las 43 643 intersecciones: así se pasó de ~18 s a ~3,5 s.
3. **Tiempos.** Cada camino se divide en segmentos por tipo de vía, con las velocidades del Reglamento,
   sección 5: Simón Bolívar y Ruta Viva 55 km/h; sur y valles 30 km/h; centro 22 km/h, o 14 km/h en hora
   pico (07:00–09:00 y 17:00–19:30). La hora pico se evalúa con el reloj **mientras** se recorre: si un
   tramo empieza a las 08:55, sus primeros 5 minutos van a 14 km/h y el resto a 22 km/h.
4. **Simulación de un orden.** Desde la salida: va a la recogida (km en vacío); si llega antes de la
   hora agendada, espera; lleva al pasajero al destino (km con pasajero). Registra un incumplimiento si
   llega a recoger más de 5 minutos tarde (Reglamento 3) o si llega al destino después de
   `llegar_antes_de`.
5. **Fuerza bruta.** Evalúa los n! órdenes (5 carreras = 120) y elige con este criterio, en orden:
   menos incumplimientos de prioridad 1, de prioridad 2 y de prioridad 3 (Reglamento 6); menos minutos
   de atraso; menos km en vacío. Si hay órdenes que cumplen todo, gana el de menos km entre ellos.

**Prioridades (Reglamento 6):** 1 = llegada requerida a aeropuerto, terminal u hospital; 2 = adulto mayor
(65 años o más) o persona con discapacidad; 3 = el resto.

## Comparación obligatoria (escenario de la agenda)

Resultados completos en [`resultados_rutas.md`](resultados_rutas.md). Resumen:

| Método | Km en vacío | ¿Cumple horarios? |
|---|---:|---|
| **Fuerza bruta con horarios (sugerido)**: Luis → Marta → Ana → Jorge → Sra. Carmen | **26,01** | ✅ todos |
| Vecino más cercano | 21,95 | ❌ Marta llega 1 min tarde al hospital; Luis es recogido con 3 h 46 min de retraso |
| Orden de la agenda | 23,41 | ❌ Luis recogido 49 min tarde; Marta llega 22 min tarde a su cita |
| Referencia: fuerza bruta sin horarios | 10,14 | ❌ Ana llega a Quitumbe a las 13:11 (límite 10:00) |

**Lectura:** el orden de la agenda y el vecino más cercano recorren menos km en vacío, pero **no son
válidos**: incumplen horarios obligatorios. De los 120 órdenes, **solo 2 cumplen todos los horarios**:
Luis → Marta → Ana → Jorge → Sra. Carmen (26,01 km) y Marta → Luis → Ana → Jorge → Sra. Carmen
(31,73 km). La fuerza bruta elige el primero. Respetar los horarios cuesta ~16 km en vacío más que el
mínimo sin restricciones, sobre todo por la vuelta desde Quitumbe (13 km) después de dejar a Ana. El
vecino más cercano es instantáneo pero no ve los horarios. La fuerza bruta evalúa los 120 órdenes en
~0,04 s (una vez calculada la matriz de caminos), es exacta y sí respeta los horarios.

## Cobro (`calcular_cobro`)

Orden de las operaciones, cada paso con su cita en el desglose:

1. **Tarifa fija** (aeropuerto): USD 26,00 (Tarifario 5). No se aplica descuento (Tarifario 7).
2. Si no hay tarifa fija, **taxímetro:** arranque USD 0,50 + km × (USD 0,40 de día, USD 0,45 de noche)
   + minutos de espera × USD 0,10 (Tarifario 2 y 3). La tarifa depende de la hora en que **sube** el
   pasajero.
3. **Carrera mínima:** si el taxímetro da menos de USD 1,45 de día o USD 1,75 de noche, se cobra la
   mínima (Tarifario 4).
4. **Descuento 50 %** (adultos mayores de 65+ o personas con discapacidad), con tope: nunca menos de la
   mitad de la carrera mínima (Tarifario 7).
5. **Recargos:** terminal USD 1,00 (Tarifario 5); USD 0,50 por cada maleta grande desde la segunda
   (Tarifario 6).
6. **Redondeo** a los 5 centavos más cercanos (Tarifario 8).

Cobros del escenario: Luis USD 1,80 · Marta USD 1,50 · Ana USD 8,80 (incluye USD 1,00 de terminal y
USD 0,50 por la segunda maleta) · Jorge USD 2,70 · Sra. Carmen USD 0,80 (50 % de descuento).

## Supuestos y limitaciones (el reglamento no los define)

- **Zonas de velocidad:** "sur" = al sur de la latitud −0,235 (Panecillo / El Recreo); "valles" = al este
  de la longitud −78,455 (Cumbayá, Tumbaco). El resto es hipercentro / centro-norte.
- **Descuento y recargos:** el descuento se aplica al valor del taxímetro y los recargos (terminal,
  maletas) se suman después, sin descuento. El tarifario dice "sobre el valor calculado", y no aclara
  si incluye los recargos.
- **Empate en el redondeo:** 0,875 sube a 0,90 (redondeo comercial). El tarifario no define los empates.
- **Maletas con tarifa fija:** el recargo de maletas (Tarifario 6) también se suma a la tarifa fija del
  aeropuerto.
- **Tarifa fija del aeropuerto:** se aplica a cualquier carrera que va o viene del aeropuerto. El
  tarifario la define "desde el hipercentro"; desde otras zonas no dice qué hacer.
- **Espera:** la tool de rutas asume 0 minutos de espera en la recogida (planificación). El cobro real
  recibe los minutos que hubo.
- **Fuera del grafo:** el aeropuerto queda a 2,6 km de la calle más cercana del grafo. Sus km y tiempos
  son aproximados y la tool lo advierte (por eso tiene tarifa fija).
- **Planificación, no tráfico real:** los tiempos usan las velocidades del reglamento, no tráfico en
  vivo.
- **Punto de salida del escenario:** "la parada de la Av. Amazonas" es ambigua (hay varias). En
  `taxiandes/rutas/comparar.py` se usa TAX-170 (Juan Pablo Sáenz y Av. Amazonas), la de mayor coincidencia de
  nombre. En la conversación real, el orquestador debe preguntar.
