"""Prueba optativa de la API real con una consulta ficticia y sin WhatsApp ni SQLite."""

import asyncio
import json
import os
from pathlib import Path
from time import monotonic

from claude_api import SONNET, ErrorClaude, pedir_objeto


async def probar():
    model = json.loads(
        (Path(__file__).resolve().parents[1] / "config.json").read_text(
            encoding="utf-8"
        )
    )["modelo"]["llm"]
    if model != SONNET:
        print("La configuración no corresponde a Sonnet 5.6.")
        return 1
    started = monotonic()
    try:
        result = await pedir_objeto(
            os.environ.get("ANTHROPIC_API_KEY", ""),
            model,
            "Clasifica el mensaje como ventas o soporte y responde exclusivamente con un objeto JSON de una sola clave llamada canal.",
            [
                {
                    "role": "user",
                    "content": "Necesito cotizar dos equipos para un hospital.",
                }
            ],
            180,
        )
    except ErrorClaude as exc:
        print(f"Sin confirmación de {model} ({exc}).")
        return 2
    if result != {"canal": "ventas"}:
        print(f"{model} respondió sin cumplir el criterio de clasificación.")
        return 3
    print(f"OK · API confirmada · {model} · ventas · {monotonic() - started:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(probar()))
