# Equipo 3 — TaxiAndes: Asistente Conversacional para Conductores

Sistema multi-agente para la gestión de carreras, consulta normativa, optimización de rutas y cálculo tarifario de la cooperativa **TaxiAndes (Quito)**. Desarrollado con **LangChain 1.x** (`create_agent` + `InMemorySaver`), **Google Gemini** (`gemini-3.1-flash-lite` y `gemini-embedding-2-preview`), **ChromaDB**, **OSMnx / NetworkX** y **Folium**.

---

## Equipo de Trabajo

| Módulo                                          | Responsable             | Componentes Principales                                                                                              |
| ----------------------------------------------- | ----------------------- | -------------------------------------------------------------------------------------------------------------------- |
| **Parte 1 — Normativa (RAG) y Lugares**         | Lema Salazar Edgar      | `taxiandes/fichas.py`, `vectorstore.py`, `indexar.py`, `experimentos.py`, `agente_normativa.py`, `agente_lugares.py` |
| **Parte 2 — Rutas y Cálculo Tarifario**         | Chilan Menendez Oswaldo | `taxiandes/rutas/reglas.py`, `calculo.py`, `mapa.py`, `comparar.py`                                                  |
| **Parte 3 — Multimodal y Registro**             | Cevallos Guzman Juan    | `taxiandes/agente_multimodal.py`, `agente_registro.py`                                                               |
| **Parte 4 — Orquestación, Seguridad y Pruebas** | Santos Parrales Eiser   | `taxiandes/orquestador.py`, `evaluacion.py`, `probar.py`, `tests/test_orquestador.py`, `README.md`                   |

---

## Video de Presentacion

- **Enlace al video del proyecto:** [Ver video en Google Drive](https://drive.google.com/file/d/1cm1MN7hW2OFt__WDujoV38GirWJYXw4V/view?usp=sharing)

---

## Arquitectura del Sistema

```mermaid
flowchart TD
    U["Conductor (Chat)"] --> O["Orquestador<br/>create_agent + InMemorySaver<br/>Capa 1 validar_input + Hardening"]
    O --> N["Agente 1: Normativa<br/>consultar_normativa<br/>Chroma (coseno)"]
    O --> L["Agente 2: Lugares<br/>buscar_lugar<br/>Búsqueda híbrida + alias"]
    O --> R["Agente 3: Rutas y Cobro<br/>ordenar_carreras · calcular_cobro · cotizar_viaje<br/>Dijkstra + Fuerza bruta + Folium"]
    O --> M["Agente 4: Multimodal<br/>leer_agenda_imagen<br/>Gemini Vision"]
    O --> A["Agente 5: Acción<br/>registrar_carrera<br/>Registro .txt (8 campos)"]
```

### Herramientas Conectadas al Orquestador (`taxiandes/orquestador.py`)

| Herramienta           | Agente                | Responsabilidad                                                                                                                                                                                                 |
| --------------------- | --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `consultar_normativa` | Agente 1 (Normativa)  | Responde reglas del Tarifario y Reglamento citando `(Tarifario, sección N)` o `(Reglamento, sección N)`. Si no está en el contexto, responde `"No tengo esa información."`.                                     |
| `buscar_lugar`        | Agente 2 (Lugares)    | Búsqueda híbrida (Chroma coseno + coincidencia por nombre/alias tolerante a errores) con desambiguación. `solo_paradas_taxi=True` filtra paradas de taxi.                                                       |
| `ordenar_carreras`    | Agente 3 (Rutas)      | Evalúa órdenes por fuerza bruta minimizando km en vacío sobre el grafo de calles (Dijkstra), respetando horarios, prioridades, velocidades por zona/hora pico y capacidad. Genera `salidas/ruta_carreras.html`. |
| `calcular_cobro`      | Agente 3 (Rutas)      | Calcula el cobro de un pasajero (arranque, km diurno/nocturno, espera, mínima, descuento 50 % adulto mayor/discapacidad, recargos de terminal y maletas, redondeo a 5 centavos, tarifa fija aeropuerto).        |
| `cotizar_viaje`       | Agente 3 (Rutas)      | Cotiza km por calles, tiempo estimado y cobro de una sola carrera de origen a destino.                                                                                                                          |
| `leer_agenda_imagen`  | Agente 4 (Multimodal) | Extrae en JSON origen, hora de salida, carreras, horas, edad y maletas desde una imagen (ej. `imagenes/agenda_carreras.png`).                                                                                   |
| `registrar_carrera`   | Agente 5 (Acción)     | Valida los 8 datos obligatorios (Reglamento, sección 8) y registra la carrera con ID secuencial en `salidas/registro_carreras.txt`.                                                                             |

---

## Instalación y Ejecución

> Todos los comandos se ejecutan desde el directorio `Equipo_3_TaxiAndes/` con **Python 3.12 o superior** dentro de un entorno virtual (`.venv`).

```powershell
cd Equipo_3_TaxiAndes
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> Si PowerShell bloquea `Activate.ps1` por política de ejecución, habilita la sesión actual con `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` y vuelve a activar el entorno.

Configura la clave de API en el archivo `.env` ubicado en la raíz de `Equipo_3_TaxiAndes/`:

```env
GOOGLE_API_KEY=tu_clave_de_google_ai_studio
```

### 1. Indexación de la Base Vectorial

Ejecutar únicamente si `chroma_db/` no existe o si se modificaron los archivos `.txt`:

```powershell
python -m taxiandes.indexar
```

### 2. Ejecución del Orquestador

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

### 3. Pruebas Unitarias (sin API key)

```powershell
python -m unittest discover -s tests -t . -v
```

### 4. Evaluación Integral, Seguridad y Trazabilidad

```powershell
# Casos de control, memoria multi-turno y pruebas de prompt injection
python -m taxiandes.evaluacion --guardar

# Flujo completo de agenda_carreras.png con trazas en Phoenix
python -m taxiandes.evaluacion --escenario --phoenix --guardar
```

---

## Decisiones de Diseño

### Chunking, Embeddings y `top_k`

- **Normativa:** 1 chunk por sección numerada (18 secciones entre Tarifario y Reglamento), con metadata `documento_corto`, `seccion` y `titulo` para garantizar citas exactas.
- **Lugares:** 1 chunk por ficha (267 paradas de taxi + 198 lugares de referencia + 23 frecuentes = 488 fichas). Los campos `LATITUD`, `LONGITUD` y `nodo_grafo` se almacenan únicamente en la **metadata**, no en el texto embebido.
- **Métrica:** similitud coseno en Chroma (`hnsw:space: cosine`).
- **Parámetros (`taxiandes/config.py`):** `TOP_K_NORMATIVA = 6` (evita perder la sección de descuentos cuando una consulta combina múltiples reglas), `TOP_K_LUGARES = 5`, `MARGEN_AMBIGUEDAD = 0.03`, `SIMILITUD_MINIMA_LUGAR = 0.55`, `temperature = 0` y `THINKING_BUDGET = 1024`.
- Referencias de experimentación: [`Equipo_3_TaxiAndes/docs/resultados_experimentos.md`](Equipo_3_TaxiAndes/docs/resultados_experimentos.md) y [`Equipo_3_TaxiAndes/docs/agentes_normativa_y_lugares.md`](Equipo_3_TaxiAndes/docs/agentes_normativa_y_lugares.md).

### Algoritmo de Rutas y Comparación

- **Distancias reales:** cálculo mediante **Dijkstra** sobre `datos_mapa/grafo_taxiandes_drive.graphml` (43 643 nodos y 104 462 aristas), aplicando las velocidades del Reglamento (sección 5) evaluadas minuto a minuto según franja horaria pico.
- **Optimización exacta:** **fuerza bruta** sobre las $n!$ permutaciones ($5! = 120$ órdenes para 5 carreras), priorizando el cumplimiento de horarios según prioridad (Reglamento, sección 6) y desempatando por menor kilometraje en vacío.
- **Resultados comparativos en el escenario base** ([`Equipo_3_TaxiAndes/docs/resultados_rutas.md`](Equipo_3_TaxiAndes/docs/resultados_rutas.md)):
  - **Fuerza bruta con horarios (sugerido):** Luis → Marta → Ana → Jorge → Sra. Carmen — **26,01 km en vacío** (cumple todos los horarios).
  - **Vecino más cercano:** 21,95 km en vacío, **inválido** (Marta llega 1 min tarde al hospital y Luis es recogido con 226 min de retraso).
  - **Orden original de la agenda:** 23,41 km en vacío, **inválido** (incumple Luis y Marta).

### Orquestación, Memoria y Seguridad

- **Memoria conversacional:** `InMemorySaver` + `thread_id` para sostener diálogos multi-turno (aclarar lugares ambiguos, resolver exceso de equipaje de Ana o completar datos faltantes al registrar una carrera).
- **Sistema de control:** el prompt prohíbe inventar tarifas o coordenadas y obliga a detenerse ante `estado == "ambiguo"`, `capacidad_excedida`, `no_factible` o `datos_incompletos`.
- **Seguridad en capas:**
  - _Capa 1 (`validar_input`):_ bloquea entradas vacías, mayores a 3 000 caracteres o con patrones de _prompt injection_ antes de invocar al LLM.
  - _Capa 2 (`SYSTEM_PROMPT` endurecido):_ prohíbe cambios de rol, filtración del _system prompt_ y ejecución de instrucciones inyectadas en respuestas de herramientas.
- **Observabilidad y evaluación:** integración opcional con **Arize Phoenix** (`--phoenix`) y evaluador **LLM-as-Judge** (`evaluacion.py`) bajo 6 dimensiones (`completitud`, `factualidad`, `tono`, `longitud`, `claridad`, `uso_correcto_tools`).

---

## Limitaciones Conocidas

- **Cobertura geográfica del grafo:** `grafo_taxiandes_drive.graphml` cubre ~14 km alrededor de `(-0.20, -78.50)`. Puntos fuera del grafo (como el Aeropuerto Internacional Mariscal Sucre en Tababela) se detectan con `en_grafo: false` y aplican tarifa fija o estimación aproximada según corresponda.
- **Límite operativo de carreras:** el Reglamento limita la agenda a un máximo de 6 carreras por turno (y la búsqueda por fuerza bruta está acotada hasta 8 carreras).
- **Dependencia de API externa:** los agentes conversacionales, embeddings y visión requieren conectividad a internet y cuota activa en `GOOGLE_API_KEY`.
- **Persistencia de memoria en RAM:** `InMemorySaver` conserva el historial únicamente mientras el proceso permanece activo; al cerrar la terminal se inicia una nueva sesión.
