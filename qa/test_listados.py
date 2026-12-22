"""Regresión de la presentación de fichas a partir del catálogo publicado."""

import json
import unittest

from catalogo import Catalogo, listado
from qa.entorno import ROOT, aislado, enviar


def ficha(nombre, marca="", descripcion="", **extra):
    return dict(
        nombre=nombre, marca=marca, descripcion=descripcion, id=nombre.lower(), **extra
    )


class Formato(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        productos = json.loads(
            (ROOT / "knowledge_base.json").read_text(encoding="utf-8")
        )["productos"]
        cls.catalogo = Catalogo(productos)
        fichas = {p["nombre"]: p for p in cls.catalogo.grupo("trotadoras")}
        cls.tres = [
            fichas[n]
            for n in (
                "Trotadora Cardio HUR",
                "Trotadora Profesional para gimnasios V9",
                "Trotadora Eléctrica de Entrenamiento",
            )
        ]

    def test_presentacion_trotadoras(self):
        antes = [p.copy() for p in self.tres]
        encabezado, *productos = listado(self.tres, comparar=True).splitlines()
        self.assertIn("en nuestro catálogo", encabezado.lower())
        self.assertEqual(
            [linea.split(" — ")[0] for linea in productos],
            [
                "1. Trotadora Cardio · HUR",
                "2. Trotadora Profesional para gimnasios V9 · SHUA",
                "3. Trotadora Eléctrica de Entrenamiento · Spirit Fitness / SHUA",
            ],
        )
        self.assertEqual(productos[1].count("V9"), 1)
        self.assertIn("alto rendimiento", productos[1])
        for linea in productos:
            self.assertEqual(linea.count(" · "), 1)
            self.assertTrue(linea.endswith("."))
            self.assertNotRegex(linea, r"…|\.{3}|para\.$")
        self.assertEqual(self.tres, antes)

    def test_conteo_y_singular(self):
        self.assertIn("en nuestro catálogo", listado(self.tres, total=True).lower())
        self.assertIn("esta opción en nuestro catálogo", listado(self.tres[:1]).lower())

    def test_marca_completa_sin_romper_modelos(self):
        for nombre, marca, esperado in [
            ("Rodillo – HUR", "HUR", "Rodillo · HUR"),
            ("HUR Rodillo", "HUR", "Rodillo · HUR"),
            ("Férula de Ossur", "Ossur", "Férula · Ossur"),
            ("Equipo h/p/cosmos", "h/p/cosmos", "Equipo · h/p/cosmos"),
            ("Movilizador MOTOmed Loop", "MOTOmed", "Movilizador · MOTOmed Loop"),
            (
                "Polea portátil inteligente VOLTRA 1",
                "Voltra",
                "Polea portátil inteligente · VOLTRA 1",
            ),
            ("SaeboGlove", "Saebo", "SaeboGlove · Saebo"),
            ("Set", "", "Set"),
            ("HUR", "HUR", "HUR"),
            ("Equipo", "stock disponible", "Equipo"),
        ]:
            with self.subTest(nombre=nombre):
                self.assertEqual(
                    listado([ficha(nombre, marca)]).splitlines()[-1], "1. " + esperado
                )

    def test_sin_fragmentos_y_sin_datos_comerciales(self):
        for texto in (
            "Frase muy larga " * 80,
            "Equipo pensado para...",
            "En oferta por $99",
            "Disponible",
            "Descripción…",
            "Un producto para",
        ):
            with self.subTest(texto=texto[:24]):
                p = ficha(
                    "Equipo",
                    "Marca",
                    texto,
                    aplicaciones_terapias="Entrenamiento funcional.",
                )
                self.assertTrue(
                    listado([p], comparar=True).endswith(
                        " · Marca — Entrenamiento funcional."
                    )
                )
        p = ficha("Equipo", "Marca", "Incompleto para...")
        self.assertTrue(listado([p], comparar=True).endswith("Equipo · Marca"))

    def test_listas_largas_conservan_los_titulos(self):
        filas = [
            ficha(f"Modelo {i}", "Marca", "Descripción " * 14 + "final.")
            for i in range(12)
        ]
        texto = listado(filas, comparar=True)
        self.assertIn("12. Modelo 11 · Marca", texto)
        self.assertLessEqual(len(texto), 1370)
        self.assertNotRegex(texto, r"…|\.{3}")

    def test_catalogo_completo_sin_puntos_suspensivos(self):
        for p in self.catalogo.rows.values():
            texto = listado([p], comparar=True)
            self.assertNotRegex(texto, r"…|\.{3}", p["nombre"])


class Conversacion(unittest.IsolatedAsyncioTestCase):
    async def test_seleccion_y_seguimiento_por_numero(self):
        with aislado() as m:
            filas = m.CATALOGO.grupo("trotadoras")
            ids = [
                next(i for i, p in enumerate(filas, 1) if modelo in p["nombre"])
                for modelo in ("Cardio HUR", "V9", "Eléctrica")
            ]
            m.mock_text = json.dumps({"accion": "fichas", "ids": ids})
            r = await enviar(m, "Busco un proveedor de trotadoras inteligentes")
            self.assertIn("1. Trotadora Cardio · HUR", r["reply"])
            self.assertIn("en nuestro catálogo", r["reply"])
            self.assertNotRegex(r["reply"], r"…|\.{3}")
            r = await enviar(m, "¿Me das el enlace de la segunda?")
            self.assertIn(filas[ids[1] - 1]["web"], r["reply"])
