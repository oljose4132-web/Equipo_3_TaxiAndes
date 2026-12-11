# 🚕 Equipo 3 — TaxiAndes: Asistente del Conductor con Agentes LangChain + Gemini

En la cooperativa **TaxiAndes**, los conductores agendan carreras para el día siguiente y siempre tienen las mismas dudas:

> *"¿Cuánto le cobro a una señora de 78 años si la carrera es de noche?"*
> *"Aquí está mi agenda de mañana, ¿en qué orden hago las carreras?"*
> *"¿Llego a dejar a Ana en Quitumbe antes de las 10:00?"*

Tu equipo fue contratado para **implementar IA en la central de la cooperativa**. Deben construir un asistente conversacional con **LangChain** y **Google Gemini** que lea la agenda del conductor, ordene las carreras para recorrer la menor cantidad de kilómetros en vacío y calcule el cobro de cada pasajero según el tarifario.

---

## 1. Agentes a construir

| # | Agente | Qué hace | Base / tecnología |
|---|---|---|---|
| 1 | 🧠 **Normativa** | Responde sobre la tarifa, la carrera mínima, descuentos, espera y prioridades | `base_conocimiento/*.txt` → Chroma (chunk por sección) |
| 2 | 📍 **Lugares** | Ubica las paradas de taxi y los puntos de recogida y destino | `datos_mapa/*.txt` → Chroma |
| 3 | 🗺️ **Rutas (orden de carreras)** | Ordena las carreras minimizando los km en vacío y respetando horarios | `@tool` + grafo de calles + algoritmo propio |
| 4 | 🖼️ **Multimodal** | Lee la agenda manuscrita y extrae pasajeros, recogidas, destinos y horas | Gemini visión → `imagenes/agenda_carreras.png` |
| 5 | ✍️ **Acción** | Registra cada carrera con su cobro en `registro_carreras.txt` | `@tool` + sistema de control |
| ⭐ | **Orquestador** | Conversa con el conductor y coordina a los demás | `create_agent` + `InMemorySaver` |

> Obligatorios: 1, 2, 3 y el orquestador. De los agentes 4 y 5, al menos uno.

## 2. Materiales entregados

| Archivo | Contenido |
|---|---|
| `base_conocimiento/01_Ordenanza_Tarifaria_TaxiAndes.txt` | Arranque, km, minuto de espera, diurna/nocturna, carrera mínima, tarifa fija al aeropuerto, descuentos, redondeo, km en vacío |
| `base_conocimiento/02_Reglamento_Operacion_Conductores.txt` | Carreras agendadas, puntualidad, espera, velocidades, prioridades, capacidad, datos obligatorios |
| `datos_mapa/fichas_estacionamientos_taxis.txt` | 267 paradas de taxi del centro y centro-norte (Agencia Metropolitana de Tránsito, vía Geoportal de Quito) |
| `datos_mapa/fichas_lugares_referencia.txt` | 198 mercados, atractivos y parques reales para ubicar recogidas y destinos |
| `imagenes/agenda_carreras.png` | Agenda manuscrita de 5 carreras para el agente multimodal |

**Tarea de datos:** el archivo de referencia **no** trae terminales, hospitales ni centros comerciales. El equipo debe agregar un archivo `fichas_lugares_frecuentes.txt` con al menos 20 lugares de ese tipo (como mínimo: Terminal Quitumbe, Terminal Carcelén, Aeropuerto Mariscal Sucre, Hospital Carlos Andrade Marín, Quicentro Shopping y Basílica del Voto Nacional si no aparece), con el mismo formato de ficha y coordenadas obtenidas de OpenStreetMap (`ox.geocode(...)`) o del Geoportal. Documenten de dónde salió cada coordenada.

**Capas originales (Geoportal de Quito):**
- [estacionamientos_taxis.rar](https://geoportal.quito.gob.ec/geoportal/Descargas/AMT/estacionamientos_taxis.rar): 761 paradas de todo el distrito.
- [EstablecimientosSaludDMQ.rar](https://geoportal.quito.gob.ec/geoportal/Descargas/SALUD/EstablecimientosSaludDMQ.rar): sirve para agregar hospitales a `fichas_lugares_frecuentes.txt`.

Para dibujar los puntos y la ruta, ver la sección 9 de los lineamientos.

**Grafo de calles (incluido):** `datos_mapa/grafo_taxiandes_drive.graphml`, con 43 643 intersecciones y 104 462 tramos para vehículos, descargado de OpenStreetMap el 01/12/2026. Cubre 14 km alrededor de (-0.20, -78.50), hasta Quitumbe. Se carga con `G = ox.load_graphml("datos_mapa/grafo_taxiandes_drive.graphml")`. El aeropuerto de Tababela queda fuera del grafo, por eso tiene tarifa fija.

## 3. Las tools de cálculo

**Dos cálculos distintos que no se deben mezclar:**
- **Lo que paga cada pasajero** depende solo de su carrera (recogida → destino) y del tarifario. El orden no lo cambia.
- **Lo que optimiza el conductor** son los **km en vacío**: del punto de salida a la primera recogida y del destino de una carrera a la recogida de la siguiente. Con 5 carreras hay **5! = 120 órdenes**, que se evalúan por fuerza bruta.

```python
@tool
def ordenar_carreras(origen: dict, carreras: list[dict], hora_salida: str) -> str:
    """carreras: [{"pasajero": "Ana", "recogida": {...}, "destino": {...},
                  "hora_recogida": None, "llegar_antes_de": "10:00"}, ...]"""

@tool
def calcular_cobro(km: float, minutos_espera: float, hora_inicio: str,
                   descuento: bool = False, tarifa_fija: str | None = None) -> str:
    """Aplica arranque + km + espera, tarifa nocturna, carrera mínima, descuento y redondeo."""
```

`ordenar_carreras` devuelve el orden, la hora estimada de cada recogida y llegada, los km en vacío del orden óptimo y los del orden original de la agenda. `calcular_cobro` devuelve el desglose del cobro de cada pasajero.

**Restricciones que debe respetar:** horas de llegada requeridas (aeropuerto, terminal, centro de salud), una carrera a la vez, prioridades de la sección 6 del reglamento y capacidad del vehículo (4 pasajeros, 2 maletas grandes).

**Comparación obligatoria:** fuerza bruta (solución exacta) contra vecino más cercano. Reporten cuántos km en vacío ahorra el orden óptimo frente al orden de la agenda.

> ⚠️ **Los valores de la tarifa vienen del agente de normativa, no del modelo.** Si el LLM "recuerda" una tarifa real de Quito distinta a la del tarifario, la respuesta está mal.

## 4. Sistema de control

- **Cobro:** aplica la carrera mínima cuando el cálculo queda por debajo, decide diurna o nocturna por la hora de inicio y nunca aplica el descuento sobre la tarifa fija al aeropuerto.
- **Rutas:** si una hora de llegada no se puede cumplir con ningún orden, lo informa antes de proponer la ruta.
- **Acción:** no registra si falta alguno de los datos obligatorios de la sección 8 del reglamento.

## 5. Escenario de prueba (debe aparecer en el video)

> **Usuario:** *(sube `agenda_carreras.png`)* Ordena mis carreras de mañana.
> **Asistente:** Leí 5 carreras: Ana (Parque La Carolina → Terminal Quitumbe, llegar antes de las 10:00), Luis (La Floresta → Mercado Central, 08:30), Marta (Plaza Grande → Hospital Carlos Andrade Marín, cita 09:15), Jorge (Parque El Ejido → Quicentro Shopping, 11:00) y la Sra. Carmen, de 78 años (La Mariscal → Basílica del Voto, 12:00). Sales a las 07:45 de la parada de la Av. Amazonas. Ana lleva 3 maletas y el reglamento permite como máximo 2 maletas grandes (sección 7): ¿alguna es de mano o paso su carrera a una camioneta de la cooperativa?
> **Usuario:** Una es de mano.
> **Asistente:** Orden sugerido: … Km en vacío: __ (frente a __ del orden de la agenda). Cobros: Luis USD __, Ana USD __ (incluye USD 1,00 de recargo de terminal y USD 0,50 por la segunda maleta grande), Sra. Carmen USD __ con 50 % de descuento…

**Casos de control que también deben mostrar:**
1. *"¿Cuánto es la carrera mínima en la noche?"* → USD 1,75, citando la sección 4.
2. *"¿Cuánto cuesta un Uber al aeropuerto?"* → "No tengo esa información".
3. Una carrera desde "el parque" sin más datos → el asistente pregunta cuál.
4. Una carrera que sale a las 18:50 y otra a las 19:05 con la misma distancia → tarifas distintas.
5. Una carrera al aeropuerto para un adulto mayor → USD 26,00 fijos, sin descuento.

## 6. Retos extra (bonus)

- Agregar una sexta carrera "urgente" a mitad del turno y recalcular.
- Mostrar en `folium` los tramos con pasajero y los tramos en vacío con colores distintos.
- Trazas en Phoenix y evaluación LLM-as-Judge de 10 conversaciones.
