# Resultados de experimentos — agentes de Normativa y Lugares

Generado: 2026-12-09 10:55 · LLM `gemini-3.1-flash-lite` · embeddings `gemini-embedding-2-preview` · métrica coseno

## 1. Tokens: por qué no se manda todo al LLM (Clase 1)

| Qué se enviaría al LLM | Tokens |
|---|---:|
| Normativa completa (18 secciones) | 1,365 |
| Contexto recuperado de normativa (top_k=3) | 270 |
| Todas las fichas de lugares (488) | 44,389 |
| Respuesta del agente de lugares (1 lugar, JSON) | 145 |
| Grafo de calles `grafo_taxiandes_drive.graphml` (43.5 MB) | ~10,879,728 (estimado, 4 car./token) |

## 2. `top_k` en la normativa (Clase 5)

Recall@k: la sección correcta está entre las k recuperadas. MRR: 1/posición de la correcta.

| k | Recall@k | MRR | Tokens de contexto (promedio) |
|---:|---:|---:|---:|
| 1 | 16/16 | 1.00 | 63 |
| 3 | 16/16 | 1.00 | 201 |
| 5 | 16/16 | 1.00 | 330 |

Posición de la sección correcta y similitud de los 3 primeros (k=5):

| Pregunta | Top 3 | Similitud | Posición correcta |
|---|---|---|---:|
| ¿Cuánto es la carrera mínima en la noche? | 01§4, 01§3, 01§2 | [0.762, 0.716, 0.674] | 1 |
| ¿Cuánto cuesta el arranque o bandera? | 01§2, 01§4, 01§6 | [0.55, 0.503, 0.478] | 1 |
| ¿Desde qué hora se cobra la tarifa nocturna? | 01§3, 01§4, 01§2 | [0.687, 0.602, 0.562] | 1 |
| ¿Cuánto cuesta una carrera al aeropuerto? | 01§5, 01§2, 01§4 | [0.73, 0.657, 0.653] | 1 |
| ¿Hay recargo por ir al terminal de Quitumbe? | 01§5, 01§2, 01§3 | [0.817, 0.713, 0.709] | 1 |
| ¿Cuánto se cobra por una maleta grande extra? | 01§6, 01§5, 02§7 | [0.694, 0.582, 0.576] | 1 |
| ¿Qué descuento tiene una señora de 78 años? | 01§7, 02§6, 01§3 | [0.678, 0.538, 0.499] | 1 |
| ¿Cómo se redondea el valor final? | 01§8, 01§2, 01§4 | [0.676, 0.527, 0.507] | 1 |
| ¿Quién paga los kilómetros en vacío? | 01§9, 02§4, 01§2 | [0.704, 0.585, 0.58] | 1 |
| ¿Cuántas carreras puedo agendar por turno? | 02§2, 02§6, 02§3 | [0.745, 0.669, 0.665] | 1 |
| ¿Cuánto tiempo tengo que esperar al pasajero? | 02§4, 02§3, 02§6 | [0.712, 0.654, 0.61] | 1 |
| ¿A qué velocidad planifico en hora pico en el centro-norte? | 02§5, 01§2, 01§3 | [0.721, 0.597, 0.589] | 1 |
| Si dos carreras chocan en horario, ¿a cuál le doy prioridad? | 02§6, 02§2, 02§3 | [0.675, 0.627, 0.619] | 1 |
| ¿Cuántas maletas grandes caben en el taxi? | 02§7, 01§6, 02§2 | [0.69, 0.638, 0.607] | 1 |
| ¿Qué datos necesito para registrar una carrera? | 02§8, 02§2, 01§2 | [0.77, 0.649, 0.641] | 1 |
| ¿Puedo fumar dentro del taxi? | 02§9, 02§7, 02§2 | [0.716, 0.617, 0.595] | 1 |

## 3. Lugares: `top_k` y fallos de la búsqueda semántica (Clases 4 y 5)

Solo semántica = primer resultado de Chroma. Híbrida = `buscar_lugar` (semántica + nombre/alias tolerante a errores + desambiguación).

| Consulta | Caso | Solo semántica: top 1 (sim.) | ¿Correcto? | En top 3 | En top 5 | Híbrida | ¿Correcto? |
|---|---|---|:-:|:-:|:-:|---|:-:|
| Parque La Carolina | nombre exacto | ATR-046 (0.689) | ❌ | ✅ | ✅ | encontrado: PS-01 (nombre) | ✅ |
| Terminal Quitumbe | nombre exacto | FRE-001 (0.759) | ✅ | ✅ | ✅ | encontrado: FRE-001 (nombre) | ✅ |
| Hospital Carlos Andrade Marín | nombre exacto | FRE-007 (0.733) | ✅ | ✅ | ✅ | encontrado: FRE-007 (nombre) | ✅ |
| Plaza Grande | nombre exacto | ATR-148 (0.751) | ✅ | ✅ | ✅ | encontrado: ATR-148 (nombre) | ✅ |
| Parque El Ejido | nombre exacto | PS-15 (0.701) | ✅ | ✅ | ✅ | encontrado: PS-15 (nombre) | ✅ |
| Mercado Central | nombre exacto | MER-012 (0.756) | ✅ | ✅ | ✅ | encontrado: MER-012 (nombre) | ✅ |
| Basílica del Voto | nombre exacto | ATR-051 (0.665) | ✅ | ✅ | ✅ | encontrado: ATR-051 (nombre) | ✅ |
| La Mariscal | nombre exacto | FRE-023 (0.755) | ✅ | ✅ | ✅ | encontrado: FRE-023 (nombre) | ✅ |
| Quicentro Shopping | nombre exacto | FRE-016 (0.790) | ✅ | ✅ | ✅ | encontrado: FRE-016 (nombre) | ✅ |
| el HCAM | sigla / nombre popular | FRE-007 (0.562) | ✅ | ✅ | ✅ | encontrado: FRE-007 (nombre) | ✅ |
| el terminal del sur | sigla / nombre popular | FRE-001 (0.714) | ✅ | ✅ | ✅ | encontrado: FRE-001 (nombre) | ✅ |
| la Foch | sigla / nombre popular | FRE-023 (0.546) | ✅ | ✅ | ✅ | encontrado: FRE-023 (nombre) | ✅ |
| el CCI | sigla / nombre popular | FRE-019 (0.592) | ✅ | ✅ | ✅ | encontrado: FRE-019 (nombre) | ✅ |
| la Maternidad Isidro Ayora | sigla / nombre popular | FRE-014 (0.772) | ✅ | ✅ | ✅ | encontrado: FRE-014 (nombre) | ✅ |
| Kicentro Shoping | error de escritura | FRE-016 (0.719) | ✅ | ✅ | ✅ | encontrado: FRE-016 (nombre) | ✅ |
| Mercado Centrall | error de escritura | MER-012 (0.708) | ✅ | ✅ | ✅ | encontrado: MER-012 (nombre) | ✅ |
| Basilca del Voto | error de escritura | ATR-051 (0.701) | ✅ | ✅ | ✅ | encontrado: ATR-051 (nombre) | ✅ |
| Parque el Egido | error de escritura | PS-15 (0.740) | ✅ | ✅ | ✅ | encontrado: PS-15 (nombre) | ✅ |
| Terminal Kitumbe | error de escritura | FRE-001 (0.670) | ✅ | ✅ | ✅ | encontrado: FRE-001 (nombre) | ✅ |
| el parque | ambigua | TAX-201 (0.644) | — | — | — | ambiguo (4 candidatos) | ✅ |
| San Francisco | ambigua | ATR-131 (0.594) | — | — | — | ambiguo (2 candidatos) | ✅ |
| la parada de la Av. Amazonas | ambigua | TAX-112 (0.675) | — | — | — | ambiguo (4 candidatos) | ✅ |

**Totales** — solo semántica top 1: 18/19; en top 3: 19/19; en top 5: 19/19; híbrida (incluye los casos ambiguos): 22/22.

## 4. Casos de control del agente de normativa

| Pregunta | Esperado | Respuesta | ¿Correcto? |
|---|---|---|:-:|
| ¿Cuánto es la carrera mínima en la noche? | 1,75 | La carrera mínima en horario nocturno es de USD 1,75 (Tarifario, sección 4). Este horario comprende desde las 19:00 hasta las 05:59 (Tarifario, sección 3). | ✅ |
| ¿Cuánto cuesta un Uber al aeropuerto? | No tengo esa información. | No tengo esa información. | ✅ |
| ¿Qué día tengo pico y placa? | No tengo esa información. | No tengo esa información. | ✅ |
