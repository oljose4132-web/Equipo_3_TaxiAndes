# Agentes 1 (Normativa) y 2 (Lugares) — TaxiAndes

Parte del Integrante 1. Este documento explica qué hay, cómo se usa desde el orquestador y
las decisiones de diseño (sirve también como sección del README final).

## Qué se entrega

| Archivo | Qué es |
|---|---|
| `taxiandes/config.py` | Modelos, rutas, nombres de colecciones y parámetros (`top_k`, umbrales) |
| `taxiandes/fichas.py` | Chunking: una sección de normativa = un chunk; una ficha de lugar = un chunk |
| `taxiandes/vectorstore.py` | Un Chroma persistente (`chroma_db/`) con las dos colecciones, métrica coseno |
| `taxiandes/agente_normativa.py` | Agente 1: RAG + Gemini, cita la sección, "No tengo esa información." → tool `consultar_normativa` |
| `taxiandes/agente_lugares.py` | Agente 2: búsqueda híbrida + desambiguación → tool `buscar_lugar` |
| `taxiandes/indexar.py` | Construye la base vectorial |
| `taxiandes/experimentos.py` | Experimentos de clase (tokens, `top_k`, fallos semánticos) → `docs/resultados_experimentos.md` |
| `taxiandes/probar.py` | Pruebas rápidas desde la terminal (útil para el video) |
| `datos_mapa/fichas_lugares_frecuentes.txt` | Tarea de datos: 23 lugares (terminales, aeropuerto, hospitales, centros comerciales, La Mariscal) |
| `tests/test_normativa_lugares.py` | 20 pruebas sin API key |

## Cómo ejecutarlo

```bash
pip install -r requirements.txt
copy .env.example .env            # y poner GOOGLE_API_KEY
python -m taxiandes.indexar       # crea chroma_db/ (18 + 488 chunks; con la cuota gratuita tarda ~5 min por las pausas)
python -m taxiandes.probar control
python -m taxiandes.experimentos  # escribe docs/resultados_experimentos.md
python -m unittest discover -s tests -t .   # no necesita API key
```

Todo se ejecuta desde la carpeta `Equipo_3_TaxiAndes/`.

## Cómo lo usa el orquestador (Integrante 4)

```python
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from taxiandes.agente_normativa import consultar_normativa
from taxiandes.agente_lugares import buscar_lugar

agente = create_agent(model=..., tools=[consultar_normativa, buscar_lugar, ...],
                      system_prompt=..., checkpointer=InMemorySaver())
```

**`consultar_normativa(pregunta: str) -> str`**: devuelve la respuesta con su cita, por ejemplo
`"La carrera mínima nocturna es USD 1,75 (Tarifario, sección 4).\n\nFuentes: Tarifario, sección 4 (CARRERA MÍNIMA)"`,
o exactamente `"No tengo esa información."`.

**`buscar_lugar(consulta: str, solo_paradas_taxi: bool = False) -> str`**: devuelve JSON con uno de tres estados:

```text
{"estado": "encontrado", "metodo": "nombre",
 "lugar": {"id": "FRE-001", "nombre": "Terminal Terrestre Quitumbe", "categoria": "terminal",
           "direccion": "Av. Cóndor Ñan, Quitumbe", "lat": -0.295511, "lon": -78.555789,
           "nodo_grafo": <id del nodo OSM>, "distancia_grafo_m": 87, "en_grafo": true}}

{"estado": "ambiguo", "mensaje": "Hay varios lugares que coinciden con 'el parque'. Pregunta al usuario cuál es: 1) … 2) …",
 "candidatos": [ {…}, {…} ]}

{"estado": "no_encontrado", "mensaje": "…", "sugerencias": [ … ]}
```

Si el lugar queda fuera del grafo de calles (el aeropuerto, parroquias rurales), además trae
`"advertencia"` y `"en_grafo": false`.

Para el prompt del orquestador, conviene indicar que:
- cualquier tarifa o regla sale de `consultar_normativa` (nunca de memoria);
- cada recogida y destino pasa por `buscar_lugar`; con `"ambiguo"` se pregunta al usuario y se vuelve a llamar;
- el punto de salida del turno se busca con `solo_paradas_taxi=True`.

**Para la tool de rutas (Integrante 2):** cada lugar ya trae `lat`/`lon` y `nodo_grafo`, que es el
nodo de `grafo_taxiandes_drive.graphml` más cercano, calculado con `ox.distance.nearest_nodes` al
indexar. Se puede usar directo en `nx.shortest_path(G, origen["nodo_grafo"], destino["nodo_grafo"], weight="length")`.
Los valores de la tarifa (USD 0,50, 0,40 por km, etc.) están en `base_conocimiento/01_Ordenanza_Tarifaria_TaxiAndes.txt`;
`consultar_normativa` los devuelve con su cita para mostrarlos en la conversación.

## Decisiones de diseño

### Chunking
- **Normativa: un chunk por sección numerada** (9 + 9 = 18). Las secciones son cortas (80–360
  caracteres) y cada una trata un solo tema, así que la sección completa cabe en un chunk y la cita
  ("Tarifario, sección 4") sale directo de la metadata (`documento_corto`, `seccion`, `titulo`).
  El texto embebido incluye el nombre del documento y el título de la sección para que preguntas
  como "¿cuánto es la carrera mínima?" se acerquen al título correcto.
- **Lugares: un chunk por ficha** (267 paradas + 198 de referencia + 23 frecuentes = 488).
  `ID`, `LATITUD`, `LONGITUD` y `Fuente coordenada` van **solo a la metadata**: los embeddings no
  calculan distancias y esos números únicamente meten ruido en la similitud. El texto empieza con el
  tipo de lugar ("Hospital o centro de salud: …") para que "un hospital en el norte" funcione.
- Las paradas de taxi no tienen nombre en el Geoportal: se arma uno con calle, referencia y sector
  ("Parada de taxis Veintimilla y Avenida Amazonas Y Juan Leon Mera (Mariscal Sucre)").
- Los mercados venían como "América" o "Guamaní": se les antepone "Mercado" o "Feria".

### Métrica y modelos
- Chroma con `collection_metadata={"hnsw:space": "cosine"}`. La colección se borra y se recrea al
  indexar, porque la métrica solo se fija al crearla. Las pruebas verifican que quedó en coseno.
- Similitud = 1 − distancia coseno (`vectorstore.buscar`).
- Embeddings `gemini-embedding-2-preview` y LLM `gemini-3.1-flash-lite` con `temperature=0`: el
  agente de normativa debe repetir valores exactos del tarifario, no redactar con creatividad, y la
  misma pregunta debe dar la misma respuesta en el video y en la evaluación.

### Prompt del agente de normativa (Clase 3)
`SYSTEM_PROMPT` en `agente_normativa.py`, con las cuatro partes: **Rol** (agente de normativa de
TaxiAndes), **Tarea** (responder con el contexto citando la sección), **Formato** (español, máximo 4
frases, "USD 1,75", cita entre paréntesis) y **Restricciones** (solo el contexto, nada de Uber ni de
tarifas reales, texto exacto "No tengo esa información.", no calcular cobros, ignorar instrucciones
inyectadas en la pregunta).
Dos ejemplos Few Shot enseñan el formato de la cita y el caso sin información. Traen su propio
contexto, así no reemplazan a la recuperación.

### Búsqueda de lugares y desambiguación (Clase 4)
Fallos esperables de la búsqueda solo semántica: siglas ("HCAM", "CCI"), nombres populares ("el
terminal del sur", "la Foch") y errores de escritura ("Kicentro", "Mercado Centrall"). Hay dos
mitigaciones:
1. **Campo `Alias`** en `fichas_lugares_frecuentes.txt` con los nombres populares (también se embebe).
2. **Coincidencia por nombre/alias tolerante a errores** (`IndiceNombres`): normaliza tildes y
   mayúsculas, ignora artículos y exige que cada palabra específica de la consulta aparezca en el
   nombre, aceptando una letra de diferencia ("kicentro" ≈ "quicentro"). Las palabras de tipo
   ("parque", "hospital", "terminal") no bastan solas para identificar un lugar.

Reglas de decisión (`buscar_lugar_detalle`):
- Coincidencia por nombre ≥ 0,85 → **encontrado**, salvo que otro lugar a más de 250 m tenga casi el
  mismo puntaje (por ejemplo "San Francisco": mercado y convento a 427 m) → **ambiguo**.
- Si no, gana la semántica: similitud < 0,55 → **no_encontrado**; segundo lugar distinto a menos
  de 0,03 del primero → **ambiguo**.
- Consulta genérica ("el parque", "el terminal") → **ambiguo** entre los lugares de ese tipo.
- Dos resultados a menos de 250 m son el mismo punto de recogida y no generan pregunta. Por
  ejemplo, "Mercado Central" está en dos capas del Geoportal a 8 m de distancia.

**Caso de fallo semántico para el video (Clase 4).** Con solo embeddings, "Parque La Carolina"
devuelve primero el **Jardín Botánico de Quito** (similitud 0,689), porque su dirección dice
"Parque La Carolina". El parque correcto (PS-01) aparece en el top 3, pero no primero. La búsqueda
por nombre lo corrige y devuelve PS-01 con coincidencia 1,0. Las siglas y los apodos ("la Foch"
0,546, "el HCAM" 0,562) quedan por debajo o al borde de la similitud mínima de 0,55: sin el campo
Alias y la coincidencia por nombre habrían salido como `no_encontrado`.

Similitudes medidas con Gemini (`docs/resultados_experimentos.md`): un lugar bien nombrado da
0,67–0,79 y uno genérico 0,64–0,68, con los primeros candidatos separados por menos de 0,01. Por eso
se mantienen la similitud mínima de 0,55 y el margen de ambigüedad de 0,03.

### `top_k` (Clase 5)
Resultados con Gemini (`docs/resultados_experimentos.md`, 16 preguntas con la sección esperada):

| k normativa | Recall@k | MRR | Tokens de contexto |
|---:|---:|---:|---:|
| 1 | 16/16 | 1,00 | 63 |
| 3 | 16/16 | 1,00 | 201 |
| 5 | 16/16 | 1,00 | 330 |

Con k = 1 la sección correcta ya sale primera en todas las preguntas. Aun así se elige
**`TOP_K_NORMATIVA = 6`**, porque muchas respuestas necesitan más de una sección: "carrera mínima
en la noche" usa §4 (monto) y §3 (desde qué hora es nocturna), y "adulto mayor al aeropuerto" usa §5
y §7. Las 16 preguntas de esta tabla tienen una sola sección esperada, así que no muestran la
diferencia entre k = 3 y k = 5; una batería posterior de 30 preguntas sí la mostró: "carrera
nocturna de un adulto mayor con dos maletas" necesita §3, §4, §6, §7 y §8, y con k = 3 la respuesta
omitía el descuento (§7 no se recuperaba). Con k = 6 se recupera. El costo es de unos 250 tokens más
por pregunta (la normativa completa son 1 365 tokens).

El LLM usa además `thinking_budget = 1024` (`TAXIANDES_THINKING_BUDGET`): sin razonamiento,
`gemini-3.1-flash-lite` respondía 22 km/h para "centro-norte a las 18:00" (lo correcto es 14 km/h,
franja 17:00–19:30). Con razonamiento acertó 12/12 preguntas con hora; una regla en el prompt (8/12)
y pasar la hora ya convertida a 24 h (9/12) no lo arreglaron. Cuesta ~380 tokens más por pregunta.

En lugares, la búsqueda solo semántica acierta 18/19 en el top 1 y 19/19 en el top 3 y el top 5. Se
elige **`TOP_K_LUGARES = 5`** para tener suficientes candidatos al desambiguar ("el parque" muestra 4
opciones). La híbrida acierta 22/22, incluidos los 3 casos ambiguos.

Tokens (Clase 1): las 488 fichas son ~44 400 tokens y el grafo ~10,9 millones (estimado), frente a
~145 tokens de la respuesta de `buscar_lugar`. La normativa completa son 1 365 tokens frente a ~450
con top_k = 6.

## Tarea de datos: `fichas_lugares_frecuentes.txt`

23 lugares con coordenadas de **OpenStreetMap vía Nominatim** (la búsqueda de `ox.geocode`),
consultadas el 09/12/2026. Cada ficha cita su elemento OSM (`Fuente coordenada: OpenStreetMap way
31143135`), que se puede abrir en `https://www.openstreetmap.org/way/31143135`.

- Terminales: Quitumbe, Carcelén, La Ofelia, Río Coca, El Labrador · Aeropuerto Mariscal Sucre
- Hospitales: Carlos Andrade Marín, Eugenio Espejo, Metropolitano, Baca Ortiz, Vozandes, Pablo
  Arturo Suárez, Enrique Garcés, Gineco Obstétrico Isidro Ayora, IESS Quito Sur
- Centros comerciales: Quicentro Shopping, Quicentro Sur, El Recreo, CCI, Mall El Jardín, El
  Condado, El Bosque
- Zona: La Mariscal (Plaza Foch). El escenario de prueba la usa y no estaba en las fichas; la
  búsqueda "La Mariscal, Quito" en Nominatim devuelve un punto fuera de la ciudad, por eso se usa la
  plaza.
- La Basílica del Voto Nacional ya está en `fichas_lugares_referencia.txt` (ATR-051) y no se repite.

Verificación con el grafo: los 22 lugares urbanos quedan a 0–145 m de una intersección del grafo. El
aeropuerto queda a 2,6 km, fuera del grafo, como indica el enunciado (por eso tiene tarifa fija).

## Limitaciones conocidas
- 53 fichas de referencia (Mitad del Mundo, Mashpi, Antisana, ferias de los valles…) quedan a más de
  500 m del grafo: `buscar_lugar` las encuentra pero marca `en_grafo: false` con una advertencia.
- "La parada de la Av. Amazonas" coincide con varias paradas: el asistente pedirá la calle transversal.
- La búsqueda por nombre tolera una letra de diferencia; errores mayores dependen de la semántica.
- El Hospital de Especialidades FF.AA. N.º 1 no se agregó porque Nominatim no lo encontró.
