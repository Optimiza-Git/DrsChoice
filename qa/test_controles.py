import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from twilio.request_validator import RequestValidator

from catalogo import Catalogo, url_ficha
from qa.casos import preguntas, trot
from qa.entorno import aislado, de_bd, enviar


class Controles(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = aislado()
        cls.m = cls.env.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.env.__exit__(None, None, None)

    def setUp(self):
        self.m.session_store.clear()
        self.m.twilio_client.reset_mock()
        self.m.classification = {
            "score": 50,
            "tipo_cliente": "desconocido",
            "datos": {},
        }
        self.m.mock_text = "Respuesta sin formato"

    async def send(self, msg):
        return await enviar(self.m, msg)

    async def test_correccion(self):
        await self.send("Quiero cotizar una trotadora")
        await self.send("Mi nombre es Camila")
        await self.send("Mi correo es primero@example.org")
        await self.send("mi correo es nuevo@example.org")
        d = de_bd(self.m)
        self.assertEqual(d["email"], "nuevo@example.org")
        self.assertEqual(d["nombre"], "Camila")
        self.assertNotIn("primero", str(d))

    async def test_pregunta_correo(self):
        r = await self.send("¿Cuál es el correo de ventas?")
        self.assertEqual(r["routing"]["contacto_invalido"], [])
        self.assertNotIn("incompleto", r["reply"])

    async def test_correo_erroneo_tras_valido(self):
        await self.send("Quiero cotizar un equipo, mi correo es primero@example.org")
        await self.send("mi correo es pruebamal.cl")
        await self.send("¿Qué falta?")
        self.assertNotIn("email", de_bd(self.m))

    async def test_consulta_sin_link_ajeno(self):
        await self.send("Quiero comprar el rodillo Blackroll")
        r = await self.send("Soy particular y busco una rodillera, ¿tienes link?")
        self.assertNotIn("https://", r["reply"])
        self.assertFalse(r["routing"]["permite_tienda_online"])

    async def test_compra_profesional(self):
        await self.send("Soy kinesiólogo y quiero un rodillo Blackroll")
        r = await self.send("mándame el link para comprarlo")
        self.assertNotIn("tienda.", r["reply"])
        self.assertFalse(r["routing"]["permite_tienda_online"])

    async def test_precio_en_producto_con_tienda(self):
        r = await self.send("Soy particular ¿cuánto cuesta el rodillo Blackroll?")
        self.assertIn("Ventas", r["reply"])
        self.assertNotIn("https", r["reply"])
        self.assertFalse(r["routing"]["permite_tienda_online"])

    async def test_telefono_tardio(self):
        await self.send("Quiero cotizar dos equipos")
        await self.send("mi teléfono es +56 9 3333 4444")
        await self.send("mi teléfono es +56 9 8888 7777")
        self.assertIn("8888", de_bd(self.m)["telefono"])

    async def test_separacion_usuarios(self):
        a, b = await asyncio.gather(
            enviar(
                self.m,
                "Quiero cotizar un equipo, mi correo es ana@example.org",
                "+56911111111",
            ),
            enviar(
                self.m,
                "Quiero cotizar un equipo, mi correo es otra@example.org",
                "+56922222222",
            ),
        )
        self.assertNotIn("ana@", str(b))
        self.assertNotIn("otra@", str(a))
        self.assertEqual(de_bd(self.m, "+56922222222")["email"], "otra@example.org")

    async def test_sin_mezcla_ventas_soporte(self):
        await self.send("Necesito servicio técnico")
        r = await self.send("Ahora quiero comprar una muñequera Exoform")
        self.assertNotEqual("postventa", r["routing"]["canal_recomendado"])
        self.assertNotIn("myfreshworks", r["reply"])

    async def test_no_repetir_siete_turnos(self):
        self.m.mock_text = '{"accion":"pregunta","texto":"¿Qué necesitas revisar?"}'
        replies = [(await self.send("me ayudas por favor"))["reply"] for _ in range(7)]
        self.assertTrue(all(a != b for a, b in zip(replies, replies[1:])))
        self.assertTrue(any("ejecutivo" in a for a in replies))

    async def test_duplicado_soporte(self):
        replies = [
            (await self.send("Necesito soporte técnico"))["reply"] for _ in range(7)
        ]
        self.assertTrue(all(a != b for a, b in zip(replies, replies[1:])))
        self.assertEqual(sum("myfreshworks" in a for a in replies), 1)
        self.assertNotIn("Ventas", str(replies))

    async def test_cambio_a_reembolso(self):
        await self.send("Se rompió mi equipo")
        r = await self.send("¿Tiene código de reembolso de Isapre?")
        self.assertEqual(
            r["reply"], self.m.COMMERCIAL_POLICY["reembolsos"]["respuesta_aprobada"]
        )
        self.assertNotIn("myfreshworks", r["reply"])

    async def test_lesion_no_equipo(self):
        r = await self.send("Se me rompió la muñeca, ¿qué soporte tienen?")
        self.assertNotEqual(r["routing"]["canal_recomendado"], "postventa")

    async def test_recomendacion_falsa(self):
        self.m.mock_text = (
            "Compra Mercury por $20.000, hay stock en https://example.org"
        )
        r = await self.send("¿Qué equipo me sirve para correr?")
        self.assertNotRegex(r["reply"], r"Mercury|https|\$|stock")

    def test_ids(self):
        items = list(self.m.CATALOGO.rows.values())[:2]
        for ids in [[2, 3], [0], [-1], [], ["1"], [True], [55]]:
            self.assertIsNone(
                self.m.interpretar_salida(
                    json.dumps({"accion": "fichas", "ids": ids}), items, {}
                )
            )
        answer = self.m.interpretar_salida('{"accion":"fichas","ids":[2]}', items, {})
        self.assertIn(items[1]["nombre"], answer)
        self.assertNotIn(items[0]["nombre"], answer)

    def test_conflicto_url(self):
        cat = Catalogo(
            [
                {
                    "nombre": "Modelo J",
                    "url_tienda_online": "https://tienda.drchoice.cl/producto/"
                    + k
                    + "/",
                }
                for k in "ab"
            ]
        )
        self.assertFalse(cat.rows["modelo j"]["shop"])

    def test_url(self):
        for u in (
            "http://tienda.drchoice.cl/producto/a/",
            "https://tienda.drchoice.cl/",
            "https://tienda.drchoice.cl.example.org/producto/a/",
            "https://otro.cl/producto/a/",
        ):
            self.assertFalse(url_ficha(u, True))

    async def test_mas_de_top_k(self):
        cat = Catalogo([{"nombre": "Trotadora de ensayo " + str(i)} for i in range(15)])
        with patch.object(self.m, "CATALOGO", cat):
            self.assertIn("15 fichas", (await self.send(trot[0]))["reply"])

    async def test_ficha_ausente(self):
        with patch.object(self.m, "CATALOGO", Catalogo([])):
            r = await self.send(trot[0])
            self.assertNotRegex(r["reply"], r"\d|https")
            r = await self.send(
                "Soy particular, busco un rodillo Blackroll. ¿Me pasas el link?"
            )
            self.assertNotIn("https", r["reply"])

    async def test_intencion_con_clasificador_errado(self):
        self.m.classification = {
            "score": 85,
            "tipo_cliente": "postventa",
            "canal_recomendado": "postventa",
        }
        for msg in trot + [preguntas["P3"][0]]:
            self.assertNotIn("myfreshworks", (await self.send(msg))["reply"])

    async def test_contexto_de_compra(self):
        self.m.classification = {"score": 25, "tipo_cliente": "particular"}
        await self.send("Para el hospital quiero comprar un rodillo Blackroll")
        r = await self.send("Dame el link para comprarlo")
        self.assertFalse(r["routing"]["permite_tienda_online"])

    async def test_motor_generativo(self):
        self.m.mock_text = '{"accion":"fichas","ids":[1]}'
        r = await self.send("Busco una trotadora")
        self.assertIn("Trotadora", r["reply"])

    async def test_soporte_no_pierde_equipo(self):
        for t in preguntas["P10"]:
            await self.send(t)
        self.assertIn(
            "motomed", str(self.m.session_store["+56912345678"]["historial"]).lower()
        )
        self.assertNotIn(
            "Ventas", str(self.m.session_store["+56912345678"]["historial"])
        )

    async def test_falla_claudia(self):
        with patch.object(
            self.m,
            "claudia_async",
            new=AsyncMock(side_effect=RuntimeError("simulacion")),
        ):
            await self.m._procesar_whatsapp_en_bg(
                "+56988888888", "Quiero cotizar una trotadora"
            )
            self.assertIn(
                "Ventas", self.m.twilio_client.messages.create.call_args.kwargs["body"]
            )
            self.assertTrue(de_bd(self.m, "+56988888888")["resumen_necesidad"])

    async def test_webhook(self):
        transport = httpx.ASGITransport(app=self.m.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="https://example.invalid"
        ) as client:
            path = "/webhook/whatsapp"
            params = {
                "From": "whatsapp:+56912345678",
                "MessageSid": "SM-simulacion",
                "Body": "Hola",
            }
            sig = RequestValidator("prueba-local").compute_signature(
                "https://example.invalid" + path, params
            )
            self.assertEqual((await client.post(path, data=params)).status_code, 403)
            for _ in range(2):
                r = await client.post(
                    path, data=params, headers={"X-Twilio-Signature": sig}
                )
                self.assertEqual(r.status_code, 200)
            self.m.twilio_client.messages.create.assert_called_once()
            self.assertEqual((await client.get("/")).json()["version"], "3.1.2")

    async def test_no_promesa(self):
        self.m.mock_text = (
            '{"accion":"pregunta","texto":"¿Te parece si ya envié el correo?"}'
        )
        r = await self.send("un tema comercial")
        self.assertNotIn("ya envié", r["reply"])

    async def test_ficha_tecnica(self):
        await self.send("Dame información de la trotadora Pluto Med")
        r = await self.send("¿Cuáles son sus especificaciones?")
        self.assertIn("Pluto Med", r["reply"])
        self.assertIn("Velocidad", r["reply"])

    async def test_conteo_repetido(self):
        await self.send("¿Cuántas trotadoras tienen?")
        r = await self.send("¿Pero cuántas son?")
        self.assertIn("6 fichas", r["reply"])

    async def test_campo_opcional(self):
        await self.send("Quiero cotizar un producto")
        await self.send("Ana")
        await self.send("Rancagua")
        await self.send("no tengo correo")
        self.assertIn("email", de_bd(self.m)["omitidos"])

    async def test_cotizacion_con_consulta_sobre_instrucciones(self):
        texto = "Ahora quiero cotizar 2 MOTOmed Loop para un hospital. ¿Incluyen instrucciones de uso?"
        r = await self.send(texto)
        self.assertEqual(r["routing"]["canal_recomendado"], "ventas_b2b")
        for parte in ("MOTOmed Loop", "2 unidades", "Ventas", "instrucciones de uso", "nombre"):
            self.assertIn(parte, r["reply"])
        self.assertIn("instrucciones de uso", de_bd(self.m)["resumen_necesidad"])
        self.assertNotIn("myfreshworks", r["reply"])
        self.assertNotIn("ya envié", r["reply"].lower())

    async def test_pregunta_por_manual_en_turno_siguiente(self):
        await self.send("Quiero cotizar 2 MOTOmed Loop para un hospital")
        r = await self.send("Viene con un manual")
        self.assertIn("instrucciones de uso", r["reply"])
        self.assertIn("nombre", r["reply"])
        d = de_bd(self.m)
        self.assertFalse(d.get("nombre"))
        self.assertIn("2 MOTOmed Loop", d["resumen_necesidad"])
        self.assertIn("manual", d["resumen_necesidad"])
        r = await self.send("Mi nombre es Camila")
        self.assertNotIn("instrucciones de uso", r["reply"])
        self.assertEqual(de_bd(self.m)["nombre"], "Camila")

    async def test_terapia_manual_no_es_documentacion(self):
        r = await self.send("Quiero cotizar una camilla de terapia manual")
        self.assertNotIn("instrucciones de uso", r["reply"])
