"""Pruebas del catálogo mixto y los enlaces de compra guardados como hipervínculos."""

import json
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from catalogo import Catalogo, completar_enlaces
from qa.entorno import ROOT


class Fuentes(unittest.TestCase):
    def test_conteo_tabular_sin_duplicar_fichas_heredadas(self):
        registros = [
            {"nombre": "Trotadora ejemplo antigua"},
            {"nombre": "Trotadora ejemplo", "_fuente": "excel"},
            {"nombre": "Bastón de apoyo"},
        ]
        c = Catalogo(registros)
        self.assertEqual(
            [x["nombre"] for x in c.grupo("trotadoras")], ["Trotadora ejemplo"]
        )
        self.assertEqual(len(c.grupo("bastones")), 1)

    def test_referencia_de_dos_palabras(self):
        rows = json.loads((ROOT / "knowledge_base.json").read_text(encoding="utf8"))[
            "productos"
        ]
        c = Catalogo(rows)
        item = c.match("Quiero cotizar 2 MOTOmed Loop para el hospital", "MOTOmed")
        self.assertIn("motomed loop", item["id"])
        self.assertIsNone(c.match("¿Tienen MOTOmed?", "MOTOmed"))

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.link = "https://tienda.drchoice.cl/producto/ejemplo/"
        self.p = {
            "_archivo": "prueba.xlsx",
            "_fila_excel": 3,
            "_fuente": "excel",
            "nombre": "Artículo de ejemplo",
            "url_web": "https://drchoice.cl/producto/ejemplo/",
            "canal_tienda_online": "Sí",
            "titulo_tienda_online": "Comprar ejemplo",
        }

    def crear(self, destino, habilitado="Sí"):
        wb = Workbook()
        ws = wb.active
        ws.append(["Catálogo"])
        ws.append(["Nombre", "URL WEB", "Se puede comprar en Tienda Online", "URL TOL"])
        ws.append(
            [
                self.p["nombre"],
                self.p["url_web"],
                habilitado,
                self.p["titulo_tienda_online"],
            ]
        )
        ws["D3"].hyperlink = destino
        wb.save(self.dir / self.p["_archivo"])
        wb.close()

    def test_enlace_tras_titulo_sin_alterar_la_base(self):
        self.crear(self.link)
        [p] = completar_enlaces([self.p], self.dir)
        self.assertEqual(p["url_tienda_online"], self.link)
        self.assertNotIn("url_tienda_online", self.p)

    def test_fila_modificada_o_canal_deshabilitado(self):
        self.crear(self.link)
        for campo, valor in [
            ("nombre", "Otro"),
            ("_fila_excel", 55),
            ("url_web", "https://drchoice.cl/producto/otra/"),
            ("canal_tienda_online", "No"),
            ("titulo_tienda_online", "Otro título"),
        ]:
            with self.subTest(campo=campo):
                [p] = completar_enlaces([{**self.p, campo: valor}], self.dir)
                self.assertNotIn("url_tienda_online", p)
        self.crear(self.link, "No")
        self.assertEqual(completar_enlaces([self.p], self.dir), [self.p])

    def test_archivo_ausente_o_destino_no_autorizado(self):
        self.assertEqual(completar_enlaces([self.p], self.dir), [self.p])
        self.crear("https://example.org/producto/ejemplo/")
        self.assertEqual(completar_enlaces([self.p], self.dir), [self.p])
