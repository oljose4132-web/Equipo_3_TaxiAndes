"""Pruebas sin API key de la tool de rutas y del cobro (Integrante 2).

    python -m unittest tests.test_rutas_cobro -v

Las de rutas cargan el grafo de calles (~10-20 s la primera vez).
"""
from __future__ import annotations

import itertools
import json
import unittest
from decimal import Decimal
from pathlib import Path

from taxiandes.rutas import calculo as rutas, comparar as comparar_rutas
from taxiandes.rutas.reglas import a_minutos, reglas


class TestReglas(unittest.TestCase):
    """Los valores se leen de base_conocimiento/; si el texto cambia, esto avisa."""

    def test_tarifario(self):
        R = reglas()
        self.assertEqual((R.arranque, R.valor_km_diurno, R.valor_km_nocturno, R.valor_minuto_espera),
                         (0.50, 0.40, 0.45, 0.10))
        self.assertEqual((R.minima_diurna, R.minima_nocturna), (1.45, 1.75))
        self.assertEqual((R.inicio_diurno, R.inicio_nocturno), (a_minutos("06:00"), a_minutos("19:00")))
        self.assertEqual((R.tarifa_aeropuerto, R.recargo_terminal, R.recargo_maleta_extra), (26.0, 1.0, 0.5))
        self.assertEqual((R.descuento, R.edad_descuento, R.redondeo, R.costo_km_vacio), (0.5, 65, 0.05, 0.18))

    def test_reglamento(self):
        R = reglas()
        self.assertEqual((R.max_carreras_agendadas, R.tolerancia_recogida_min, R.espera_max_min), (6, 5, 10))
        self.assertEqual((R.velocidad_centro, R.velocidad_centro_pico, R.velocidad_sur_valles,
                          R.velocidad_vias_rapidas), (22, 14, 30, 55))
        self.assertEqual(R.franjas_pico, ((420, 540), (1020, 1170)))
        self.assertEqual((R.max_pasajeros, R.max_maletas_grandes), (4, 2))


def cobro(**kw):
    base = {"km": 5, "minutos_espera": 0, "hora_inicio": "10:00"}
    return rutas.calcular_cobro_detalle(**{**base, **kw})


class TestCobro(unittest.TestCase):
    def test_formula_diurna(self):
        r = cobro(km=5, minutos_espera=3)          # 0,50 + 2,00 + 0,30
        self.assertEqual(r["total"], 2.80)
        self.assertEqual(r["tarifa"], "diurna")

    def test_control_4_misma_distancia_tarifas_distintas(self):
        # Enunciado, caso de control 4: 18:50 y 19:05 con la misma distancia.
        a, b = cobro(km=10, hora_inicio="18:50"), cobro(km=10, hora_inicio="19:05")
        self.assertEqual((a["tarifa"], b["tarifa"]), ("diurna", "nocturna"))
        self.assertEqual((a["total"], b["total"]), (4.50, 5.00))   # 0,50+4,00 vs 0,50+4,50

    def test_control_5_aeropuerto_adulto_mayor(self):
        r = cobro(km=30, hora_inicio="21:00", descuento=True, tarifa_fija="aeropuerto")
        self.assertEqual(r["total"], 26.00)
        self.assertTrue(any("no se aplica sobre las tarifas fijas" in n for n in r["notas"]))

    def test_carrera_minima(self):
        self.assertEqual(cobro(km=1)["total"], 1.45)                       # 0,90 -> mínima diurna
        self.assertEqual(cobro(km=1, hora_inicio="23:00")["total"], 1.75)  # 0,95 -> mínima nocturna

    def test_descuento_y_tope(self):
        self.assertEqual(cobro(km=10, descuento=True)["total"], 2.25)       # 4,50 × 50 %
        # 0 km de noche: mínima 1,75 -> 50 % = 0,875 = mitad de la mínima -> redondeo 0,90
        self.assertEqual(cobro(km=0, hora_inicio="22:00", descuento=True)["total"], 0.90)

    def test_recargos(self):
        r = cobro(km=10, recargo_terminal=True, maletas_grandes=2)          # 4,50 + 1,00 + 0,50
        self.assertEqual(r["total"], 6.00)
        self.assertEqual(cobro(km=10, maletas_grandes=1)["total"], 4.50)    # la primera no paga

    def test_redondeo(self):
        self.assertEqual(rutas.redondear(Decimal("3.12")), Decimal("3.10"))  # ejemplo del tarifario
        self.assertEqual(rutas.redondear(Decimal("3.13")), Decimal("3.15"))

    def test_control_datos_invalidos(self):
        self.assertEqual(cobro(maletas_grandes=3)["estado"], "datos_invalidos")
        self.assertEqual(cobro(hora_inicio="25:00")["estado"], "datos_invalidos")
        self.assertEqual(cobro(km=-2)["estado"], "datos_invalidos")
        self.assertEqual(cobro(tarifa_fija="terminal")["estado"], "datos_invalidos")

    def test_tool_devuelve_json(self):
        r = json.loads(rutas.calcular_cobro.invoke({"km": 5, "minutos_espera": 0, "hora_inicio": "10:00"}))
        self.assertEqual(r["total_texto"], "USD 2,50")


class TestRutas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.origen, cls.carreras, cls.salida = comparar_rutas.escenario()
        cls.r = rutas.ordenar_carreras_detalle(cls.origen, cls.carreras, cls.salida, generar_mapa=False)

    def test_escenario_cumple_horarios(self):
        r = self.r
        self.assertEqual(r["estado"], "ok")
        self.assertEqual(r["ordenes_evaluados"], 120)
        self.assertEqual(len(r["orden_sugerido"]), 5)
        for f in r["orden_sugerido"]:
            self.assertTrue(f["cumple_horario"], f)
            if f["llegar_antes_de"]:
                self.assertLessEqual(a_minutos(f["llegada_a_destino"]), a_minutos(f["llegar_antes_de"]))

    def test_fuerza_bruta_es_el_minimo_entre_los_que_cumplen(self):
        err, cs, o, salida = rutas._validar(self.origen, self.carreras, self.salida)
        self.assertIsNone(err)
        D = rutas.Distancias([o, *[c.recogida for c in cs], *[c.destino for c in cs]])
        factibles = [s.km_vacio for orden in itertools.permutations(range(5))
                     if not (s := rutas.simular(orden, cs, o, salida, D)).incumplimientos]
        self.assertAlmostEqual(self.r["km_vacio_orden_sugerido"], round(min(factibles), 2), places=2)

    def test_datos_para_cobro(self):
        ana = next(f for f in self.r["orden_sugerido"] if f["pasajero"] == "Ana")
        self.assertTrue(ana["datos_para_cobro"]["recargo_terminal"])
        carmen = next(f for f in self.r["orden_sugerido"] if f["pasajero"] == "Sra. Carmen")
        self.assertTrue(carmen["datos_para_cobro"]["descuento"])
        self.assertEqual(carmen["prioridad"], 2)
        marta = next(f for f in self.r["orden_sugerido"] if f["pasajero"] == "Marta")
        self.assertEqual(marta["prioridad"], 1)   # llegada requerida a un hospital

    def test_control_capacidad(self):
        o, cs, s = comparar_rutas.escenario(maletas_ana=3)
        r = rutas.ordenar_carreras_detalle(o, cs, s, generar_mapa=False)
        self.assertEqual(r["estado"], "capacidad_excedida")
        self.assertIn("Ana", r["mensaje"])

    def test_control_datos_faltantes(self):
        o, cs, s = comparar_rutas.escenario()
        cs = [dict(c) for c in cs]
        del cs[1]["destino"]
        cs[2]["recogida"] = {"estado": "ambiguo", "candidatos": []}
        r = rutas.ordenar_carreras_detalle(o, cs, "7:45", generar_mapa=False)
        self.assertEqual(r["estado"], "datos_incompletos")
        self.assertTrue(any("Luis" in x and "destino" in x for x in r["faltan"]))
        self.assertTrue(any("Marta" in x and "ambiguo" in x for x in r["faltan"]))
        self.assertEqual(rutas.ordenar_carreras_detalle(o, cs[:1], "siete", generar_mapa=False)["estado"],
                         "datos_incompletos")

    def test_control_maximo_carreras(self):
        o, cs, s = comparar_rutas.escenario()
        r = rutas.ordenar_carreras_detalle(o, cs + cs[:2], s, generar_mapa=False)
        self.assertEqual(r["estado"], "demasiadas_carreras")

    def test_control_horario_imposible_se_informa(self):
        o, cs, _ = comparar_rutas.escenario()
        cs = [dict(c) for c in cs]
        cs[0]["llegar_antes_de"] = "08:00"     # Ana a Quitumbe en 15 min desde las 07:45
        r = rutas.ordenar_carreras_detalle(o, cs, "07:45", generar_mapa=False)
        self.assertEqual(r["estado"], "no_factible")
        self.assertIn("ANTES de proponer la ruta", r["mensaje"])

    def test_tiempos_hora_pico(self):
        # 14 km en el centro desde las 08:30: 7 km a 14 km/h (hasta 09:00) + 7 km a 22 km/h.
        self.assertAlmostEqual(rutas._avanzar("centro", 14, a_minutos("08:30")) - a_minutos("08:30"),
                               30 + 7 / 22 * 60, places=3)
        self.assertAlmostEqual(rutas._avanzar("rapida", 55, 600) - 600, 60, places=6)

    def test_cotizar_viaje(self):
        L = comparar_rutas.lugar
        r = rutas.cotizar_viaje_detalle(L("ATR-148"), L("FRE-016"), "10:00")   # Plaza Grande -> Quicentro
        self.assertEqual(r["estado"], "ok")
        self.assertGreater(r["km_por_calles"], r["km_linea_recta"])           # por calles nunca es menos
        self.assertAlmostEqual(r["minutos_estimados"], r["km_por_calles"] / 22 * 60, delta=2)  # 22 km/h
        aero = rutas.cotizar_viaje_detalle(L("FRE-023"), L("FRE-003"), "06:00", descuento=True)
        self.assertEqual(aero["cobro"]["total"], 26.0)
        self.assertIn("advertencias", aero)                                    # aeropuerto fuera del grafo
        self.assertEqual(rutas.cotizar_viaje_detalle({"estado": "ambiguo"}, L("FRE-003"), "06:00")["estado"],
                         "datos_incompletos")

    def test_mapa(self):
        o, cs, s = comparar_rutas.escenario()
        r = rutas.ordenar_carreras_detalle(o, cs, s, generar_mapa=True)
        html = Path(r["mapa"]).read_text(encoding="utf-8")
        self.assertGreaterEqual(html.count("L.polyline("), 10)   # 5 tramos en vacío + 5 con pasajero
        self.assertIn("Recoger a Ana", html)


if __name__ == "__main__":
    unittest.main()
