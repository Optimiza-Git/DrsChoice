import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi import BackgroundTasks

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "qa"


@contextmanager
def aislado():
    import knowledge_base

    kb = knowledge_base.load_kb()
    pwd = os.getcwd()
    with (
        tempfile.TemporaryDirectory() as temp,
        patch.object(sys, "path", [str(ROOT)] + sys.path),
    ):
        try:
            os.chdir(temp)
            import twilio.rest
            import voyageai

            with (
                patch.object(knowledge_base, "load_kb", return_value=kb),
                patch.object(twilio.rest, "Client"),
                patch.object(voyageai, "Client") as voyage,
                patch.dict(
                    os.environ,
                    {
                        "TWILIO_AUTH_TOKEN": "prueba-local",
                        "ANTHROPIC_API_KEY": "prueba-local",
                        "PUBLIC_BASE_URL": "https://example.invalid",
                    },
                ),
            ):
                voyage.return_value.embed.side_effect = lambda texts, **kw: (
                    SimpleNamespace(embeddings=[[1.0, 1.0] for _ in texts])
                )
                spec = importlib.util.spec_from_file_location(
                    "jose_local", ROOT / "main.py"
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                class FakeHttp:
                    def __init__(self, **kw):
                        pass

                    async def __aenter__(self):
                        return self

                    async def __aexit__(self, *a):
                        pass

                    async def post(self, url, **kw):
                        module.sent.append(kw["json"])
                        system = kw["json"]["system"]
                        if system == module.SYSTEM_CLASIFICADOR:
                            txt = json.dumps(module.classification)
                        elif system == module.SYSTEM_CLAUDIA_PROD:
                            txt = '{"es_lead":false,"segmento":"general","score_conversion":42,"datos_capturados":{"email":"inventado@example.org"}}'
                        elif system == module.SYSTEM_CIPHER_LLM:
                            txt = '{"amenaza":false,"score":0}'
                        else:
                            txt = module.mock_text
                        return httpx.Response(
                            200,
                            json={
                                "model": kw["json"]["model"],
                                "stop_reason": "end_turn",
                                "content": [
                                    {
                                        "type": "thinking",
                                        "signature": "firma-de-ensayo",
                                    },
                                    {"type": "text", "text": txt},
                                ],
                            },
                        )

                module.sent = []
                module.classification = {
                    "score": 50,
                    "tipo_cliente": "desconocido",
                    "datos": {},
                }
                module.mock_text = (
                    "Claro. Para postventa, garantía o soporte técnico, envía tu solicitud directamente en nuestro formulario Soporte: "
                    + module.COMMERCIAL_POLICY["postventa"]["url"]
                )
                module.httpx = SimpleNamespace(
                    AsyncClient=FakeHttp, HTTPError=httpx.HTTPError
                )
                yield module
        finally:
            os.chdir(pwd)


async def enviar(m, text, phone="+56912345678", attachment=False, background=True):
    bg = BackgroundTasks()
    r = await m.chat_endpoint(
        m.ChatRequest(
            phone=phone,
            messages=[{"role": "user", "content": text}],
            solo_adjunto=attachment,
        ),
        bg,
    )
    if background:
        await bg()
    if "routing" not in r:
        raise AssertionError((text, r))
    return r


def de_bd(m, phone="+56912345678"):
    with sqlite3.connect(m.DB_PATH) as db:
        val = db.execute(
            "SELECT datos_lead FROM conversaciones WHERE phone=? ORDER BY id DESC LIMIT 1",
            (phone,),
        ).fetchone()[0]
    return json.loads(val or "{}")


async def conversaciones(m):
    records = {}
    for i, (key, msgs) in enumerate(
        json.loads((QA / "preguntas.json").read_text(encoding="utf8")).items()
    ):
        phone = f"+5691234500{i}"
        records[key] = []
        for msg in msgs:
            r = await enviar(m, msg, phone)
            records[key].append(
                {
                    "mensaje": msg,
                    "respuesta": r["reply"],
                    "canal": r["routing"]["canal_recomendado"],
                }
            )
    return records


if __name__ == "__main__":
    import asyncio

    with aislado() as m:
        print(json.dumps(asyncio.run(conversaciones(m)), ensure_ascii=False, indent=2))
