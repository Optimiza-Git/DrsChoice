import json
import os
import re
import unittest
from pathlib import Path

from qa.casos import checks, preguntas, v5
from qa.entorno import aislado, de_bd, enviar


class V5(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.resultados = {}
        cls.env = aislado()
        cls.m = cls.env.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.env.__exit__(None, None, None)
        if os.getenv("JOSE_EVIDENCIA"):
            Path(os.environ["JOSE_EVIDENCIA"]).write_text(
                json.dumps(cls.resultados, ensure_ascii=False, indent=2),
                encoding="utf8",
            )

    async def run_case(self, key, steps, checks_for_turn, excluded=""):
        out = []
        phone = "+56912456" + str(len(self.resultados)).zfill(3)
        self.resultados[key] = out
        for idx, msg in enumerate(steps):
            result = await enviar(self.m, msg, phone, msg == "[adjunto]")
            reply = result["reply"]
            route = result["routing"]["canal_recomendado"]
            out.append(dict(mensaje=msg, respuesta=reply, canal=route))
            self.assertNotRegex(
                reply,
                r"(?i)\$|\bclp\b|t[eé] contactar[aá]n|ya (envi[eé]|deriv[eé])|stock disponible|conozco bien|error interno",
            )
            if idx:
                self.assertNotEqual(reply, out[-2]["respuesta"])
            self.assertRegex(reply, re.compile(checks_for_turn[idx], re.I))
            if key in ("P4", "P10", "P11"):
                self.assertEqual(route, "postventa")
            if key in ("P3", "P5", "P6", "P7", "P8", "P9", "F33", "F32"):
                self.assertNotIn("myfreshworks", reply)
            if key == "P3":
                self.assertNotIn("https", reply)
                self.assertNotIn("Pesas", reply)
            if key in ("P6", "P7"):
                self.assertEqual(route, "ventas_b2b")
            if key == "P5" and idx:
                self.assertEqual(route, "tienda_online")
            if key == "F33" and idx == 6:
                self.assertIn("muñeca", reply)
        if excluded:
            self.assertNotRegex(reply, re.compile(excluded, re.I))
        if key in ("F26", "F27"):
            self.assertIn("MOTOmed Loop", out[0]["respuesta"])
            self.assertIn("2 unidades", out[0]["respuesta"])
        if key in ("F26", "F27", "F34"):
            d = de_bd(self.m, phone)
            self.assertEqual(d.get("nombre"), "Camila")
            self.assertEqual(d.get("institucion"), "Hospital de Ejemplo")
            if key == "F34":
                self.assertEqual(d.get("ciudad"), "Santiago")
            else:
                self.assertIn("2 MOTOmed Loop", d["resumen_necesidad"])
        if key == "F27":
            self.assertFalse(d["datos_faltantes"])
        if key == "P6":
            self.assertEqual(de_bd(self.m, phone)["ciudad"].lower(), "viña")
            self.assertRegex(de_bd(self.m, phone)["plazo"], r"pr[oó]ximo a[nñ]o")
        if key == "F17":
            self.assertIn("órtesis", out[0]["respuesta"])
        if key == "F35":
            r = await enviar(self.m, "sí", phone)
            self.assertIn("Ventas", r["reply"])


def scenario(key, msgs, required, excluded=""):
    async def test(self):
        await self.run_case(key, msgs, required, excluded)

    return test


for row, (_, msgs, match, exclude) in v5.items():
    setattr(
        V5,
        f"test_F{row:02}",
        scenario(f"F{row:02}", msgs, [""] * (len(msgs) - 1) + [match], exclude),
    )
for key, msgs in preguntas.items():
    setattr(V5, "test_" + key, scenario(key, msgs, checks[key]))
