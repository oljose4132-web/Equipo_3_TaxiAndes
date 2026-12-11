"""Pruebas sin API key de los agentes de Normativa y Lugares.

    python -m unittest discover -s tests -v

La parte de Chroma usa embeddings falsos (DeterministicFakeEmbedding): verifica el
chunking, la metadata, la métrica coseno y la lógica de nombres/desambiguación,
no la calidad semántica (eso lo mide taxiandes.experimentos con Gemini).
"""
from __future__ import annotations

import json
import tempfile
import unittest

from langchain_core.embeddings import DeterministicFakeEmbedding

from taxiandes import agente_lugares, agente_normativa, config, vectorstore
from taxiandes.fichas import leer_normativa, leer_todas_las_fichas


class TestNormativa(unittest.TestCase):
    def setUp(self):
        self.secciones = leer_normativa(config.DIR_NORMATIVA)

    def test_un_chunk_por_seccion(self):
        self.assertEqual(len(self.secciones), 18)  # 9 del tarifario + 9 del reglamento
        self.assertEqual(len({s.id for s in self.secciones}), 18)

    def test_metadata_permite_citar(self):
        s4 = next(s for s in self.secciones if s.cita == "Tarifario, sección 4")
        self.assertEqual(s4.titulo, "CARRERA MÍNIMA")
        self.assertIn("USD 1,75", s4.cuerpo)
        r7 = next(s for s in self.secciones if s.cita == "Reglamento, sección 7")
        self.assertIn("2 maletas grandes", r7.cuerpo)

    def test_cabecera_no_es_chunk(self):
        self.assertFalse(any("Documento ficticio" in s.texto for s in self.secciones))


class TestFichas(unittest.TestCase):
    def setUp(self):
        self.fichas = leer_todas_las_fichas(config.ARCHIVOS_FICHAS)
        self.por_id = {f.id: f for f in self.fichas}

    def test_un_chunk_por_ficha_ids_unicos(self):
        self.assertEqual(len(self.fichas), 267 + 198 + 23)
        self.assertEqual(len(self.por_id), len(self.fichas))

    def test_coordenadas_en_metadata_no_en_texto(self):
        for f in self.fichas:
            self.assertNotIn("LATITUD", f.texto)
            self.assertNotIn(str(f.lat), f.texto)
            md = f.metadata()
            self.assertIsInstance(md["lat"], float)
            # Todas dentro del Distrito Metropolitano de Quito (incluye parroquias rurales)
            self.assertTrue(-0.6 < md["lat"] < 0.25 and -79.0 < md["lon"] < -77.8, f.id)

    def test_lugares_frecuentes(self):
        frecuentes = [f for f in self.fichas if f.archivo == "fichas_lugares_frecuentes.txt"]
        self.assertGreaterEqual(len(frecuentes), 20)
        nombres = " | ".join(f.nombre for f in self.fichas)
        for requerido in ("Terminal Terrestre Quitumbe", "Terminal Terrestre Carcelén",
                          "Aeropuerto Internacional Mariscal Sucre", "Hospital Carlos Andrade Marín",
                          "Quicentro Shopping", "Basílica del Voto Nacional"):
            self.assertIn(requerido, nombres)
        for f in frecuentes:
            self.assertIn("OpenStreetMap", f.metadata()["fuente_coordenada"])


class TestNombres(unittest.TestCase):
    """Búsqueda por nombre/alias: mitigación de nombres populares y errores de escritura."""

    def mejor(self, consulta):
        r = agente_lugares.indice_nombres().buscar(consulta, n=1)
        return r[0][0].id if r else None

    def test_nombres_exactos_y_populares(self):
        casos = {"Parque La Carolina": "PS-01", "Terminal Quitumbe": "FRE-001", "HCAM": "FRE-007",
                 "la Foch": "FRE-023", "el terminal del sur": "FRE-001", "La Mariscal": "FRE-023"}
        for consulta, esperado in casos.items():
            self.assertEqual(self.mejor(consulta), esperado, consulta)

    def test_errores_de_escritura(self):
        casos = {"Kicentro Shoping": "FRE-016", "Basilca del Voto": "ATR-051",
                 "Parque el Egido": "PS-15", "Terminal Kitumbe": "FRE-001"}
        for consulta, esperado in casos.items():
            self.assertEqual(self.mejor(consulta), esperado, consulta)

    def test_sin_falsos_parecidos(self):
        r = agente_lugares.indice_nombres().buscar("Quicentro", n=10)
        self.assertNotIn("Centro Cultural Itchimbía", [f.nombre for f, _ in r])

    def test_consulta_generica_no_coincide_por_nombre(self):
        self.assertEqual(agente_lugares.indice_nombres().buscar("el parque"), [])
        self.assertTrue(agente_lugares.es_generica("el parque"))


class TestChromaConEmbeddingsFalsos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        vectorstore.configurar(embeddings=DeterministicFakeEmbedding(size=64), directorio=cls.tmp.name)
        cls.conteos = vectorstore.indexar()

    @classmethod
    def tearDownClass(cls):
        vectorstore.configurar()
        cls.tmp.cleanup()

    def test_dos_colecciones_coseno(self):
        self.assertEqual(self.conteos[config.COLECCION_NORMATIVA], 18)
        self.assertEqual(self.conteos[config.COLECCION_LUGARES], 488)
        self.assertEqual(vectorstore.metrica(vectorstore.coleccion_normativa()), "cosine")
        self.assertEqual(vectorstore.metrica(vectorstore.coleccion_lugares()), "cosine")

    def test_reindexar_no_duplica(self):
        vectorstore.indexar("normativa")
        self.assertEqual(vectorstore.coleccion_normativa()._collection.count(), 18)

    def test_recuperacion_normativa_trae_cita(self):
        res = agente_normativa.recuperar("carrera mínima", k=3)
        self.assertEqual(len(res), 3)
        for doc, sim in res:
            self.assertRegex(doc.metadata["cita"], r"^(Tarifario|Reglamento), sección \d$")
            self.assertTrue(-1.0 <= sim <= 1.0)

    def test_lugar_por_nombre(self):
        r = agente_lugares.buscar_lugar_detalle("Parque La Carolina")
        self.assertEqual(r["estado"], "encontrado")
        self.assertEqual(r["lugar"]["id"], "PS-01")
        self.assertAlmostEqual(r["lugar"]["lat"], -0.184, places=2)

    def test_duplicados_cercanos_no_son_ambiguos(self):
        # "Mercado Central" está en dos capas (MER-012 y ATR-130) a 8 m de distancia.
        r = agente_lugares.buscar_lugar_detalle("Mercado Central")
        self.assertEqual(r["estado"], "encontrado")
        self.assertIn(r["lugar"]["id"], {"MER-012", "ATR-130"})

    def test_nombre_repetido_lejos_es_ambiguo(self):
        # Mercado de San Francisco y Convento de San Francisco: 427 m.
        r = agente_lugares.buscar_lugar_detalle("San Francisco")
        self.assertEqual(r["estado"], "ambiguo")
        self.assertGreaterEqual(len(r["candidatos"]), 2)

    def test_filtro_paradas_taxi(self):
        r = json.loads(agente_lugares.buscar_lugar.invoke(
            {"consulta": "Av. Amazonas", "solo_paradas_taxi": True}))
        lugares = r.get("candidatos") or r.get("sugerencias") or [r.get("lugar")]
        self.assertTrue(all(c["categoria"] == "parada_taxi" for c in lugares))

    def test_nodo_del_grafo_en_metadata(self):
        r = agente_lugares.buscar_lugar_detalle("Terminal Quitumbe")
        self.assertTrue(r["lugar"]["en_grafo"])
        self.assertIsInstance(r["lugar"]["nodo_grafo"], int)
        self.assertNotIn("advertencia", r)

    def test_aeropuerto_fuera_del_grafo_avisa(self):
        r = agente_lugares.buscar_lugar_detalle("Aeropuerto Mariscal Sucre")
        self.assertEqual(r["lugar"]["id"], "FRE-003")
        self.assertFalse(r["lugar"]["en_grafo"])
        self.assertIn("tarifa fija", r["advertencia"])

    def test_tool_devuelve_json_con_coordenadas(self):
        r = json.loads(agente_lugares.buscar_lugar.invoke({"consulta": "Terminal Quitumbe"}))
        self.assertEqual(r["estado"], "encontrado")
        self.assertEqual(set(r["lugar"]) >= {"id", "nombre", "lat", "lon"}, True)


if __name__ == "__main__":
    unittest.main()
