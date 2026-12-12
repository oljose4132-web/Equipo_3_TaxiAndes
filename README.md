# 🚕 Equipo 3 — TaxiAndes: Asistente Conversacional para Conductores

Asistente conversacional multi-agente construido con **LangChain 1.x** (`create_agent` + `InMemorySaver`), **Google Gemini** (`gemini-3.1-flash-lite` y `gemini-embedding-2-preview`), **ChromaDB**, **OSMnx / NetworkX** y **Folium** para la cooperativa **TaxiAndes (Quito)**.

## Distribución del equipo

| Parte | Responsable | Módulos principales |
|---|---|---|
| **Parte 1** | Integrante Lema Salazar Edgar — Agente 1 (Normativa RAG) + Agente 2 (Lugares) | `taxiandes/fichas.py`, `vectorstore.py`, `indexar.py`, `experimentos.py`, `agente_normativa.py`, `agente_lugares.py` |
| **Parte 2** | Integrante Chilan Menendez Oswaldo — Agente 3 (Rutas y cobro) | `taxiandes/rutas/reglas.py`, `calculo.py`, `mapa.py`, `comparar.py` |
| **Parte 3** | Integrante Cevallos Guzman Juan — Agente 4 (Multimodal) + Agente 5 (Registro) | `taxiandes/agente_multimodal.py`, `agente_registro.py` |
| **Parte 4** | Integrante Santos Parrales Eiser — Orquestación, Integración, Seguridad y Pruebas | `taxiandes/orquestador.py`, `evaluacion.py`, `probar.py`, `tests/test_orquestador.py`, `README.md` |

---

## Arquitectura

```text
                       ┌──────────────────────────────────────┐
   Conductor (chat) ──►│               ORQUESTADOR            │
                       │  create_agent + InMemorySaver        │
                       │  + Capa 1 validar_input + Hardening  │
                       └──────────────────┬───────────────────┘
        ┌────────────────┬────────────────┼────────────────┬────────────────┐
        ▼                ▼                ▼                ▼                ▼
 🧠 Normativa       📍 Lugares         🗺️ Rutas        🖼️ Multimodal    ✍️ Acción
 consultar_normativa  buscar_lugar    ordenar_carreras  leer_agenda_imagen  registrar_carrera
 (Chroma coseno)    (Híbrida + alias) calcular_cobro    (Gemini Vision)   (registro .txt
                                      cotizar_viaje                        con 8 campos)
                                      (Dijkstra+Folium)
```

### Herramientas conectadas al orquestador (`taxiandes/orquestador.py`)

| Tool | Agente | Función |
|---|---|---|
| `consultar_normativa` | Agente 1 (Normativa) | Responde reglas del Tarifario y Reglamento citando `(Tarifario, sección N)` o `(Reglamento, sección N)`. Si no está en el contexto, responde `"No tengo esa información."`. |
| `buscar_lugar` | Agente 2 (Lugares) | Búsqueda híbrida (Chroma coseno + coincidencia por nombre/alias tolerante a errores) con desambiguación. `solo_paradas_taxi=True` filtra paradas de taxi. |
| `ordenar_carreras` | Agente 3 (Rutas) | Evalúa órdenes por fuerza bruta minimizando km en vacío sobre el grafo de calles (Dijkstra), respetando horarios, prioridades, velocidades por zona/hora pico y capacidad. Genera `salidas/ruta_carreras.html`. |
| `calcular_cobro` | Agente 3 (Rutas) | Calcula el cobro de un pasajero (arranque, km diurno/nocturno, espera, mínima, descuento 50 % adulto mayor/discapacidad, recargos de terminal y maletas, redondeo a 5 centavos, tarifa fija aeropuerto). |
| `cotizar_viaje` | Agente 3 (Rutas) | Cotiza km por calles, tiempo estimado y cobro de una sola carrera de A a B. |
| `leer_agenda_imagen` | Agente 4 (Multimodal) | Extrae en JSON origen, hora de salida, carreras, horas, edad y maletas desde una imagen (ej. `imagenes/agenda_carreras.png`). |
| `registrar_carrera` | Agente 5 (Acción) | Valida los 8 datos obligatorios (Reglamento, sección 8) y registra la carrera con ID secuencial en `salidas/registro_carreras.txt`. |

---

## Instalación y ejecución

> **Importante:** Todos los comandos se ejecutan desde la carpeta `Equipo_3_TaxiAndes/` usando **Python 3.12 o superior** dentro de un entorno virtual (`.venv`).

```powershell
cd Equipo_3_TaxiAndes
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> Si PowerShell bloquea `Activate.ps1` por permisos de ejecución, ejecuta antes: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` y vuelve a activar el entorno.

Configurar la API key en `.env` (en la raíz de `Equipo_3_TaxiAndes/`):

```env
GOOGLE_API_KEY=tu_clave_de_google_ai_studio
```

### 1. Indexar la base vectorial (solo si `chroma_db/` no existe o cambian los `.txt`)

```powershell
python -m taxiandes.indexar
```

### 2. Iniciar el chat del orquestador

```powershell
# Chat interactivo con memoria multi-turno
python -m taxiandes.orquestador

# Chat con observabilidad en Arize Phoenix (localhost:6006)
python -m taxiandes.orquestador --phoenix

# Consulta puntual desde CLI
python -m taxiandes.orquestador -q "¿Cuánto es la carrera mínima en la noche?"

# Atajo desde taxiandes.probar
python -m taxiandes.probar chat
```

### 3. Pruebas unitarias (sin API key)

```powershell
python -m unittest discover -s tests -t . -v
```

### 4. Evaluación integral con LLM-as-Judge, seguridad y Phoenix

```powershell
# Casos de control + memoria multi-turno + pruebas de prompt injection
python -m taxiandes.evaluacion --guardar

# Incluye flujo completo de agenda_carreras.png y trazas en Phoenix
python -m taxiandes.evaluacion --escenario --phoenix --guardar
```

---

## Decisiones de diseño

### Chunking, embeddings y `top_k`
- **Normativa:** 1 chunk por sección numerada (18 secciones entre Tarifario y Reglamento), con metadata `documento_corto`, `seccion` y `titulo` para citar exactamente.
- **Lugares:** 1 chunk por ficha (267 paradas de taxi + 198 lugares de referencia + 23 frecuentes = 488 fichas). `LATITUD`, `LONGITUD` y `nodo_grafo` van únicamente a la **metadata**, no al texto embebido.
- **Métrica:** similitud coseno en Chroma (`hnsw:space: cosine`).
- **Parámetros (`taxiandes/config.py`):** `TOP_K_NORMATIVA = 6` (para no perder la sección de descuentos cuando una pregunta combina varias reglas), `TOP_K_LUGARES = 5`, `MARGEN_AMBIGUEDAD = 0.03`, `SIMILITUD_MINIMA_LUGAR = 0.55`, `temperature = 0` y `THINKING_BUDGET = 1024`.
- Ver experimentos detallados en [`Equipo_3_TaxiAndes/docs/resultados_experimentos.md`](Equipo_3_TaxiAndes/docs/resultados_experimentos.md) y [`Equipo_3_TaxiAndes/docs/agentes_normativa_y_lugares.md`](Equipo_3_TaxiAndes/docs/agentes_normativa_y_lugares.md).

### Algoritmo de rutas y comparación
- Distancias reales por calles mediante **Dijkstra** sobre `datos_mapa/grafo_taxiandes_drive.graphml` (43 643 nodos y 104 462 aristas), usando velocidades del Reglamento (sección 5) evaluadas minuto a minuto según franja pico.
- Optimización exacta por **fuerza bruta** sobre las $n!$ permutaciones (para 5 carreras: $5! = 120$ órdenes), priorizando primero el cumplimiento de horarios según prioridad (Reglamento, sección 6) y desempatando por menor kilometraje en vacío.
- **Comparación en el escenario de la agenda** ([`Equipo_3_TaxiAndes/docs/resultados_rutas.md`](Equipo_3_TaxiAndes/docs/resultados_rutas.md)):
  - **Fuerza bruta con horarios (sugerido):** Luis → Marta → Ana → Jorge → Sra. Carmen — **26,01 km en vacío** (cumple todos los horarios).
  - **Vecino más cercano:** 21,95 km en vacío, pero **inválido** (Marta llega 1 min tarde al hospital y Luis es recogido con 226 min de retraso).
  - **Orden de la agenda:** 23,41 km en vacío, pero **inválido** (incumple Luis y Marta).

### Orquestador, memoria y seguridad
- **Memoria:** `InMemorySaver` + `thread_id` permite conversaciones multi-turno (aclarar lugar ambiguo, resolver exceso de maletas de Ana o completar datos faltantes para registrar una carrera).
- **Sistema de control:** el prompt prohíbe inventar tarifas o coordenadas y obliga a detenerse ante `estado == "ambiguo"`, `capacidad_excedida`, `no_factible` o `datos_incompletos`.
- **Seguridad (defensa en capas):**
  - *Capa 1 (`validar_input`):* bloquea entradas vacías, mayores a 3 000 caracteres o con patrones de prompt injection antes de invocar al LLM.
  - *Capa 2 (`SYSTEM_PROMPT` endurecido):* prohíbe cambios de rol, filtración del system prompt y ejecución de instrucciones inyectadas en respuestas de tools.
- **Observabilidad y evaluación:** soporte opcional para **Arize Phoenix** (`--phoenix`) y evaluador **LLM-as-Judge** (`evaluacion.py`) con rúbrica de 6 dimensiones (`completitud`, `factualidad`, `tono`, `longitud`, `claridad`, `uso_correcto_tools`).

---

## Limitaciones conocidas

- **Cobertura del grafo:** `grafo_taxiandes_drive.graphml` cubre ~14 km alrededor de `(-0.20, -78.50)`. Puntos fuera del grafo (como el Aeropuerto Internacional Mariscal Sucre en Tababela) se detectan con `en_grafo: false` y aplican tarifa fija o estimación aproximada según corresponda.
- **Límite de carreras:** el Reglamento limita la agenda a máximo 6 carreras por turno (y la fuerza bruta está acotada hasta 8 carreras).
- **Dependencia de API externa:** los agentes conversacionales, embeddings y visión requieren conectividad y cuota válida en `GOOGLE_API_KEY`.
- **Memoria en RAM:** `InMemorySaver` mantiene el historial mientras el proceso está activo; al cerrar la terminal se inicia una nueva sesión.
