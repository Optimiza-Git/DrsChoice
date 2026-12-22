"""Compatibilidad local con el protocolo de Sonnet 5.6. Las llamadas no salen a Internet."""

import json
import unittest
from functools import partial
from unittest.mock import AsyncMock, patch

import httpx

from claude_api import SONNET, ErrorClaude, extraer_objeto, pedir_objeto, preparar
from qa.entorno import aislado, de_bd, enviar


def respuesta(*bloques):
    return {"model": SONNET, "stop_reason": "end_turn", "content": list(bloques)}


def texto(valor):
    return {"type": "text", "text": valor}


class Protocolo(unittest.IsolatedAsyncioTestCase):
    def test_texto_tras_bloque_sin_texto(self):
        d = respuesta(
            {"type": "thinking", "signature": "prueba"}, texto('{"accion":"otro"}')
        )
        self.assertEqual(extraer_objeto(d, SONNET), {"accion": "otro"})

    def test_json_en_varios_bloques(self):
        d = respuesta(
            {"type": "redacted_thinking", "data": "prueba"},
            texto('{"ca'),
            texto('nal":"ventas"}'),
        )
        self.assertEqual(extraer_objeto(d, SONNET), {"canal": "ventas"})

    def test_sin_texto(self):
        with self.assertRaisesRegex(ErrorClaude, "sin_texto"):
            extraer_objeto(respuesta({"type": "thinking", "text": "{}"}), SONNET)

    def test_truncado_aunque_el_json_parezca_completo(self):
        d = respuesta(texto('{"accion":"otro"}'))
        d["stop_reason"] = "max_tokens"
        with self.assertRaisesRegex(ErrorClaude, "salida_truncada"):
            extraer_objeto(d, SONNET)

    def test_rechazo(self):
        d = respuesta(texto('{"accion":"otro"}'))
        d["stop_reason"] = "refusal"
        with self.assertRaisesRegex(ErrorClaude, "turno_incompleto"):
            extraer_objeto(d, SONNET)

    def test_modelo_distinto(self):
        with self.assertRaisesRegex(ErrorClaude, "modelo_sin_confirmar"):
            extraer_objeto(
                dict(respuesta(texto("{}")), model="claude-sonnet-4-6"), SONNET
            )

    def test_json_invalido(self):
        for value in ("hoy", "[]", "null", '{"accion":'):
            with self.subTest(value=value), self.assertRaises(ErrorClaude):
                extraer_objeto(respuesta(texto(value)), SONNET)

    def test_reversion(self):
        d = preparar("claude-sonnet-4-6", "", [], 180)
        self.assertEqual(d["max_tokens"], 180)
        self.assertNotIn("thinking", d)
        self.assertNotIn("output_config", d)

    async def fake_post(self, handler):
        return await pedir_objeto(
            "simulada",
            SONNET,
            "prueba",
            [{"role": "user", "content": "caso ficticio"}],
            180,
            client_factory=partial(
                httpx.AsyncClient, transport=httpx.MockTransport(handler)
            ),
        )

    async def test_solicitud_http(self):
        def handler(req):
            self.assertEqual(str(req.url), "https://api.anthropic.com/v1/messages")
            self.assertEqual(req.headers["anthropic-version"], "2026-10-21")
            self.assertEqual(req.headers["x-api-key"], "simulada")
            payload = json.loads(req.content)
            self.assertEqual(payload["model"], "claude-sonnet-5-6")
            self.assertEqual(payload["max_tokens"], 1204)
            return httpx.Response(200, json=respuesta(texto('{"ok":true}')))

        self.assertEqual(await self.fake_post(handler), {"ok": True})

    async def test_errores_http_sin_filtrar_datos(self):
        for code in (400, 401, 403, 404, 429, 500, 529):

            def handler(req):
                return httpx.Response(code, text="datos privados de prueba")

            with (
                self.subTest(code=code),
                self.assertRaisesRegex(ErrorClaude, f"^http_{code}$"),
            ):
                await self.fake_post(handler)

    async def test_timeout(self):
        def handler(req):
            raise httpx.ReadTimeout("prueba")

        with self.assertRaisesRegex(ErrorClaude, "tiempo_agotado"):
            await self.fake_post(handler)

    async def test_sin_credencial(self):
        with self.assertRaisesRegex(ErrorClaude, "sin_clave"):
            await pedir_objeto("", SONNET, "", [], 120)


class Integracion(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = aislado()
        self.m = env.__enter__()
        self.addCleanup(env.__exit__, None, None, None)

    async def test_cuatro_tareas(self):
        m = self.m
        self.assertEqual(m.health()["model"], "claude-sonnet-5-6")
        self.assertEqual(set(m.health()["claude"].values()), {"sin_prueba"})
        await m.cipher_check("Necesito las instrucciones de mi equipo")
        m.mock_text = '{"accion":"pregunta","texto":"¿Qué tipo de uso le darás?"}'
        reply = await enviar(m, "Busco una trotadora")
        self.assertEqual(reply["reply"], "¿Qué tipo de uso le darás?")
        await enviar(m, "Quiero cotizar una trotadora Pluto")
        self.assertEqual(
            m.health()["claude"],
            dict.fromkeys(["clasificador", "jose", "claudia", "cipher"], "ok"),
        )
        self.assertEqual(len(m.sent), 5)
        for request in m.sent:
            self.assertEqual(request["model"], "claude-sonnet-5-6")
            self.assertEqual(request["output_config"], {"effort": "low"})
            self.assertEqual(request["thinking"], {"type": "adaptive"})
            self.assertEqual(request["messages"][-1]["role"], "user")
            self.assertGreater(request["max_tokens"], 1024)
            self.assertFalse({"temperature", "top_p", "top_k"} & request.keys())
            self.assertNotIn("firma-de-ensayo", str(request))
        self.assertNotIn("firma-de-ensayo", str(m.session_store))

    async def test_degradacion(self):
        m = self.m
        with patch.object(
            m, "pedir_objeto", new=AsyncMock(side_effect=ErrorClaude("http_403"))
        ):
            a = await enviar(m, "Busco una trotadora")
            self.assertNotIn("403", a["reply"])
            self.assertEqual(m.health()["claude"]["jose"], "error")
            await enviar(m, "Quiero cotizar dos equipos para el hospital")
            self.assertIn("hospital", de_bd(m)["resumen_necesidad"])
            self.assertEqual(m.health()["claude"]["claudia"], "error")
            self.assertEqual(m.health()["claude"]["clasificador"], "error")
            b = await enviar(m, "Mi equipo dejó de funcionar")
            self.assertIn("myfreshworks", b["reply"])

    async def test_formato_del_clasificador(self):
        m = self.m
        m.classification = {
            "datos": "sin estructura",
            "score": "alto",
            "tipo_cliente": [],
        }
        a = await enviar(m, "¿Cuántas trotadoras tienen?")
        self.assertIn("6 fichas", a["reply"])
        self.assertEqual(m.health()["claude"]["clasificador"], "formato_invalido")
