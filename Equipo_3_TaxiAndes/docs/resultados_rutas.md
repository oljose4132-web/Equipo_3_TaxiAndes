# Resultados de la tool de rutas (escenario de la agenda)

Generado con `python -m taxiandes.rutas.comparar`. Distancias por calles (Dijkstra sobre `grafo_taxiandes_drive.graphml`), tiempos con las velocidades del Reglamento, sección 5.
Salida: **Parada de taxis N35 Juan Pablo Saenz y Av. Amazonas Y E4 Juan Gonzalez (La Carolina)** a las 07:45. Tiempo de cálculo: 15.8 s (incluye cargar el grafo).

## Orden sugerido (fuerza bruta, 120 órdenes evaluados, 2 cumplen todos los horarios) — estado: `ok`

| # | Pasajero | Recogida → Destino | Llega a recoger | Sube | Llega | Límite | km vacío | km con pasajero |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Luis | Mercado La Floresta → Mercado Central | 08:00 | 08:30 | 08:44 | recoger 08:30 | 3.42 | 3.19 |
| 2 | Marta | Plaza Grande → Hospital Carlos Andrade Marín | 08:48 | 08:48 | 08:59 | 09:15 | 1.10 | 2.55 |
| 3 | Ana | Parque La Carolina → Terminal Terrestre Quitumbe | 09:11 | 09:11 | 09:50 | 10:00 | 4.36 | 16.96 |
| 4 | Jorge | Parque El Ejido → Quicentro Shopping | 10:20 | 11:00 | 11:15 | recoger 11:00 | 13.10 | 5.48 |
| 5 | Sra. Carmen | La Mariscal (Plaza Foch) → Basílica del Voto Nacional | 11:26 | 12:00 | 12:07 | recoger 12:00 | 4.04 | 2.67 |

## Comparación obligatoria

| Método | Orden | Km en vacío | Horarios incumplidos |
|---|---|---:|---|
| **Fuerza bruta con horarios (sugerido)** | Luis → Marta → Ana → Jorge → Sra. Carmen | 26.01 | ninguno |
| Vecino más cercano | Ana → Marta → Jorge → Sra. Carmen → Luis | 21.95 | Marta llegaría a Hospital Carlos Andrade Marín a las 09:16 y debe llegar antes de las 09:15; llega a recoger a Luis a las 12:16, 226 min después de las 08:30 (tolerancia 5 min, Reglamento, sección 3) |
| Orden de la agenda | Ana → Luis → Marta → Jorge → Sra. Carmen | 23.41 | llega a recoger a Luis a las 09:19, 49 min después de las 08:30 (tolerancia 5 min, Reglamento, sección 3); Marta llegaría a Hospital Carlos Andrade Marín a las 09:37 y debe llegar antes de las 09:15 |
| Referencia: fuerza bruta sin horarios | Luis → Marta → Sra. Carmen → Jorge → Ana | 10.14 | llega a recoger a Jorge a las 12:11, 71 min después de las 11:00 (tolerancia 5 min, Reglamento, sección 3); Ana llegaría a Terminal Terrestre Quitumbe a las 13:11 y debe llegar antes de las 10:00 |

**Lectura:** El orden de la agenda NO es válido: incumple 2 horario(s). Recorre 2.60 km menos en vacío, pero solo porque no respeta los horarios; el orden sugerido es el de menos km entre los que sí cumplen.

La fuerza bruta evalúa los 120 órdenes y se queda con el de menos km en vacío **entre los que cumplen todos los horarios** (si ninguno cumple, el que sacrifica primero las carreras de menor prioridad, Reglamento, sección 6). El vecino más cercano solo mira la recogida más próxima: es rápido pero ignora los horarios. La fila de referencia muestra cuántos km cuestan las restricciones.

Costo de los km en vacío del orden sugerido para el conductor: USD 4.68 (USD 0,18/km, Tarifario, sección 9).

## Cobro de cada pasajero

| Pasajero | km | Sube | Tarifa | Total | Detalle |
|---|---:|---:|---|---:|---|
| Luis | 3.19 | 08:30 | diurna | **USD 1,80** | Arranque: USD 0,50; 3,19 km × USD 0,40 (diurna): USD 1,276; 0 min de espera × USD 0,10: USD 0,00; Redondeo a 5 centavos (de USD 1,776): USD 1,80 |
| Marta | 2.55 | 08:48 | diurna | **USD 1,50** | Arranque: USD 0,50; 2,55 km × USD 0,40 (diurna): USD 1,02; 0 min de espera × USD 0,10: USD 0,00; Redondeo a 5 centavos (de USD 1,52): USD 1,50 |
| Ana | 16.96 | 09:11 | diurna | **USD 8,80** | Arranque: USD 0,50; 16,96 km × USD 0,40 (diurna): USD 6,784; 0 min de espera × USD 0,10: USD 0,00; Recargo terminal terrestre: USD 1,00; 1 maleta(s) grande(s) adicional(es) a la primera: USD 0,50; Redondeo a 5 centavos (de USD 8,784): USD 8,80 |
| Jorge | 5.48 | 11:00 | diurna | **USD 2,70** | Arranque: USD 0,50; 5,48 km × USD 0,40 (diurna): USD 2,192; 0 min de espera × USD 0,10: USD 0,00; Redondeo a 5 centavos (de USD 2,692): USD 2,70 |
| Sra. Carmen | 2.67 | 12:00 | diurna | **USD 0,80** | Arranque: USD 0,50; 2,67 km × USD 0,40 (diurna): USD 1,068; 0 min de espera × USD 0,10: USD 0,00; Descuento 50 % (adulto mayor o discapacidad): -USD 0,784; Redondeo a 5 centavos (de USD 0,784): USD 0,80 |

Mapa: `C:\Users\ASUS\Downloads\proyecto semillero\proyecto semillero\Equipo_3_TaxiAndes\salidas\ruta_carreras.html` (azul = con pasajero, gris punteado = en vacío).
