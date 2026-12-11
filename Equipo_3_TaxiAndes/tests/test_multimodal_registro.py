"""Pruebas unitarias para Agente 4 (Multimodal de imagen) y Agente 5 (Acción / Registro).

No requieren llamadas reales a la API de Gemini ni modifican archivos reales del
repositorio (usan un LLM simulado y directorios temporales).
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from taxiandes import agente_multimodal, agente_registro


class _FakeLLM:
    def __init__(self, content):
        self._content = content
        self.ultimo_mensaje = None

    def invoke(self, messages):
        self.ultimo_mensaje = messages
        return SimpleNamespace(content=self._content)


class TestAgenteMultimodal(unittest.TestCase):
    def test_imagen_inexistente(self):
        r = agente_multimodal.leer_agenda_detalle("imagenes/no_existe_xyz.png")
        self.assertEqual(r["estado"], "no_encontrado")

    def test_extrae_agenda_desde_bloques_y_cercas(self):
        respuesta_json = {
            "legible": True,
            "fecha": "martes 15/12",
            "origen": "parada de la Av. Amazonas",
            "hora_salida": "07:45",
            "carreras": [
                {
                    "pasajero": "Ana",
                    "recogida": "Parque La Carolina",
                    "destino": "Terminal Quitumbe",
                    "hora_recogida": None,
                    "llegar_antes_de": "10:00",
                    "edad": None,
                    "maletas_grandes": 3,
                    "observaciones": "lleva 3 maletas",
                }
            ],
        }
        fake = _FakeLLM([
            {"type": "thinking", "thinking": "leyendo imagen..."},
            {"type": "text", "text": f"```json\n{json.dumps(respuesta_json, ensure_ascii=False)}\n```"},
        ])
        r = agente_multimodal.leer_agenda_detalle("imagenes/agenda_carreras.png", llm_cliente=fake)
        self.assertEqual(r["estado"], "ok")
        self.assertEqual(r["hora_salida"], "07:45")
        self.assertEqual(r["origen"], "parada de la Av. Amazonas")
        self.assertEqual(r["carreras"][0]["pasajero"], "Ana")
        self.assertEqual(r["carreras"][0]["maletas_grandes"], 3)
        # Verifica que se envió la imagen en base64 en el HumanMessage
        contenido = fake.ultimo_mensaje[0].content
        self.assertEqual(contenido[1]["type"], "image_url")
        self.assertTrue(contenido[1]["image_url"].startswith("data:image/png;base64,"))

    def test_imagen_ilegible(self):
        fake = _FakeLLM(json.dumps({"legible": False, "carreras": []}))
        r = agente_multimodal.leer_agenda_detalle("imagenes/agenda_carreras.png", llm_cliente=fake)
        self.assertEqual(r["estado"], "ilegible")

    def test_error_formato_si_no_es_json(self):
        fake = _FakeLLM("Esto no es JSON válido")
        r = agente_multimodal.leer_agenda_detalle("imagenes/agenda_carreras.png", llm_cliente=fake)
        self.assertEqual(r["estado"], "error_formato")


class TestAgenteRegistro(unittest.TestCase):
    def test_rechaza_si_faltan_datos_obligatorios(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "registro_carreras.txt"
            r = agente_registro.registrar_carrera_detalle(
                pasajero="Ana",
                recogida="Parque La Carolina",
                ruta_registro=ruta,
            )
            self.assertEqual(r["estado"], "datos_incompletos")
            self.assertIn("Reglamento, sección 8", r["cita"])
            self.assertFalse(ruta.exists())

    def test_rechaza_tarifa_o_hora_invalida(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "registro_carreras.txt"
            r = agente_registro.registrar_carrera_detalle(
                pasajero="Luis",
                recogida="La Floresta",
                destino="Mercado Central",
                hora_inicio="25:99",
                km=3.5,
                minutos_espera=0,
                tipo_tarifa="especial",
                valor_cobrado=2.0,
                ruta_registro=ruta,
            )
            self.assertEqual(r["estado"], "datos_incompletos")
            self.assertTrue(any("hora_inicio" in f for f in r["faltantes"]))
            self.assertTrue(any("tipo_tarifa" in f for f in r["faltantes"]))
            self.assertFalse(ruta.exists())

    def test_registra_con_cero_minutos_espera_e_ids_secuenciales(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "registro_carreras.txt"
            r1 = agente_registro.registrar_carrera_detalle(
                pasajero="Luis",
                recogida="La Floresta",
                destino="Mercado Central",
                hora_inicio="08:30",
                km=3.8,
                minutos_espera=0,
                tipo_tarifa="diurna",
                valor_cobrado=2.0,
                ruta_registro=ruta,
            )
            r2 = agente_registro.registrar_carrera_detalle(
                pasajero="Ana",
                recogida="Parque La Carolina",
                destino="Terminal Quitumbe",
                hora_inicio="09:05",
                km=14.2,
                minutos_espera=2,
                tipo_tarifa="Fija",
                valor_cobrado=7.20,
                ruta_registro=ruta,
            )
            self.assertEqual(r1["estado"], "registrado")
            self.assertEqual(r1["id"], "CAR-0001")
            self.assertEqual(r2["estado"], "registrado")
            self.assertEqual(r2["id"], "CAR-0002")
            lineas = ruta.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lineas), 2)
            self.assertIn("CAR-0001", lineas[0])
            self.assertIn("USD 2.00", lineas[0])
            self.assertIn("CAR-0002", lineas[1])
            self.assertIn("tarifa fija", lineas[1])

    def test_tool_registrar_devuelve_json(self):
        res = json.loads(agente_registro.registrar_carrera.invoke({"pasajero": "Ana"}))
        self.assertEqual(res["estado"], "datos_incompletos")


if __name__ == "__main__":
    unittest.main()
