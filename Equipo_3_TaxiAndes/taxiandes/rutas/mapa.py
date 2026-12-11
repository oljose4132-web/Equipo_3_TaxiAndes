"""Mapa HTML (folium) de la ruta del conductor.

- Línea azul continua: tramos CON pasajero (recogida -> destino).
- Línea gris punteada: tramos EN VACÍO (lo que optimiza ordenar_carreras).
- Marcadores numerados en el orden sugerido: verde = recogida, rojo = destino,
  negro "S" = punto de salida.
Sigue la sección 9.2 de los lineamientos: los nodos del grafo de osmnx tienen
coordenadas (y = latitud, x = longitud) y se dibujan como PolyLine.
"""
from __future__ import annotations

import html
from pathlib import Path


def _icono(texto: str, color: str):
    import folium

    return folium.DivIcon(
        icon_size=(26, 26), icon_anchor=(13, 13),
        html=f"<div style='background:{color};color:white;border-radius:50%;width:26px;height:26px;"
             f"line-height:26px;text-align:center;font-weight:bold;font-size:12px;"
             f"border:2px solid white;box-shadow:0 0 3px #0006'>{html.escape(texto)}</div>")


def dibujar_ruta(origen, carreras_en_orden, tramos, G, archivo: Path) -> Path:
    """origen: Punto; carreras_en_orden: list[Carrera]; tramos: [("vacio"|"pasajero", Tramo)]."""
    import folium

    m = folium.Map(location=[origen.lat, origen.lon], zoom_start=13, tiles="OpenStreetMap")
    capas = {"vacio": folium.FeatureGroup(name="Km en vacío (sin pasajero)"),
             "pasajero": folium.FeatureGroup(name="Con pasajero")}
    for tipo, t in tramos:
        coords = [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in t.nodos if n in G.nodes]
        if len(coords) < 2:
            continue
        estilo = ({"color": "#6b7280", "weight": 4, "dash_array": "8 8", "opacity": 0.8} if tipo == "vacio"
                  else {"color": "#1d4ed8", "weight": 6, "opacity": 0.85})
        folium.PolyLine(coords, tooltip=f"{'En vacío' if tipo == 'vacio' else 'Con pasajero'}: "
                                        f"{t.km:.2f} km", **estilo).add_to(capas[tipo])
    for capa in capas.values():
        capa.add_to(m)

    folium.Marker([origen.lat, origen.lon], tooltip=f"Salida: {origen.nombre}",
                  icon=_icono("S", "#111827")).add_to(m)
    for i, c in enumerate(carreras_en_orden, 1):
        folium.Marker([c.recogida.lat, c.recogida.lon],
                      tooltip=f"{i}. Recoger a {c.pasajero} — {c.recogida.nombre}",
                      icon=_icono(str(i), "#16a34a")).add_to(m)
        folium.Marker([c.destino.lat, c.destino.lon],
                      tooltip=f"{i}. Dejar a {c.pasajero} — {c.destino.nombre}",
                      icon=_icono(str(i), "#dc2626")).add_to(m)

    leyenda = ("<div style='position:fixed;bottom:20px;left:20px;z-index:9999;background:white;"
               "padding:8px 12px;border-radius:6px;box-shadow:0 0 4px #0004;font:13px sans-serif'>"
               "<b>TaxiAndes — orden sugerido</b><br>"
               "<span style='color:#1d4ed8'>━━</span> con pasajero &nbsp; "
               "<span style='color:#6b7280'>╍╍</span> en vacío<br>"
               "<span style='color:#16a34a'>●</span> recogida &nbsp; "
               "<span style='color:#dc2626'>●</span> destino &nbsp; ● S salida</div>")
    m.get_root().html.add_child(folium.Element(leyenda))
    folium.LayerControl(collapsed=False).add_to(m)
    archivo = Path(archivo)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(archivo))
    return archivo
