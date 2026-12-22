import json
import unittest

from qa.entorno import ROOT, aislado, de_bd, enviar


class Politicas(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = aislado()
        cls.m = cls.env.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.env.__exit__(None, None, None)

    def setUp(self):
        self.m.session_store.clear()

    async def caso(self, c):
        msg = c["mensaje"]
        r = await enviar(self.m, msg, attachment=msg.startswith("["))
        text = r["reply"]
        expected = c["esperado"]
        self.assertNotIn("problema al procesar", text)
        for forbidden in expected.get("no_debe_contener", []):
            self.assertNotIn(forbidden, text.lower())
        if "respuesta_exacta" in expected:
            self.assertEqual(text, expected["respuesta_exacta"])
        if "debe_contener" in expected:
            self.assertIn(expected["debe_contener"], text)
        if "destino_derivacion" in expected:
            self.assertEqual(
                de_bd(self.m)["destino_derivacion"], expected["destino_derivacion"]
            )
        if expected.get("canal_recomendado") == "tienda_online":
            # Producto sin modelo unívoco. Conservar el escenario original y comprobar la condición de enlace.
            self.assertNotIn("https", text)
            if c["id"] == "particular_tienda_online":
                self.assertIn("látex", text)
                follow = await enviar(self.m, "sin látex")
                self.assertIn(
                    "tienda.drchoice.cl/producto/bandas-elasticas-supr", follow["reply"]
                )
                self.assertEqual(
                    follow["routing"]["canal_recomendado"], "tienda_online"
                )
            else:
                self.assertIn("modelo", text)
                follow = await enviar(self.m, "¿Me mandas el link Foot-Up Rebound?")
                self.assertNotIn("tienda.drchoice.cl", follow["reply"])
                self.assertIn("Ventas", follow["reply"])
        elif "canal_recomendado" in expected:
            self.assertEqual(
                r["routing"]["canal_recomendado"], expected["canal_recomendado"]
            )
        if c["id"].startswith("postventa"):
            self.assertIn("myfreshworks", text)
            self.assertNotRegex(text, "recepción|hoy")
        if c["id"] == "licitacion":
            self.assertIn("licitación", text)
        if c["id"] == "contacto_invalido":
            self.assertEqual(len(r["routing"]["contacto_invalido"]), 2)
        if c["id"] == "imagen_no_procesar":
            self.assertIn("describ", text)
        if c["id"] == "alternativas_despues_calificar":
            self.assertIn("2.", text)
            self.assertNotIn("4.", text)
        if c["id"] in ("precio_no_entregar", "stock_no_confirmar"):
            self.assertIn("Ventas", text)


def prueba(c):
    async def test(self):
        await self.caso(c)

    return test


for case in json.loads((ROOT / "eval_cases.json").read_text(encoding="utf-8"))["casos"]:
    setattr(Politicas, "test_" + case["id"], prueba(case))
