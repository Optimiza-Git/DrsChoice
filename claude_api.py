"""Interfaz HTTP de Messages para José y las tareas auxiliares. Sin envío al importar."""

import json

import httpx

SONNET = "claude-sonnet-5-6"
API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"


class ErrorClaude(ValueError):
    """Motivo acotado, sin incluir encabezados, cuerpo ni contenido del cliente."""


def preparar(model, system, messages, max_tokens):
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
    }
    if model == SONNET:
        # La guía de Sonnet 5.6 recomienda este margen para clasificadores y chat.
        payload.update(
            thinking={"type": "adaptive"},
            output_config={"effort": "low"},
            max_tokens=max_tokens + 1024,
        )
    return payload


def extraer_objeto(data, model):
    if not isinstance(data, dict) or data.get("model") != model:
        raise ErrorClaude("modelo_sin_confirmar")
    reason = data.get("stop_reason")
    if reason != "end_turn":
        raise ErrorClaude(
            "salida_truncada" if reason == "max_tokens" else "turno_incompleto"
        )
    content = data.get("content")
    if not isinstance(content, list):
        raise ErrorClaude("sin_texto")
    pieces = [
        b.get("text")
        for b in content
        if isinstance(b, dict) and b.get("type") == "text"
    ]
    if not pieces or not all(isinstance(part, str) for part in pieces):
        raise ErrorClaude("sin_texto")
    # Las firmas y bloques de razonamiento no se devuelven, almacenan ni registran.
    text = "".join(pieces).strip()
    if text.startswith(("```json", "```\n")) and text.endswith("```"):
        text = text.split("\n", 1)[-1][:-3].strip()
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        raise ErrorClaude("json_invalido") from None
    if not isinstance(value, dict):
        raise ErrorClaude("objeto_invalido")
    return value


async def pedir_objeto(
    api_key,
    model,
    system,
    messages,
    max_tokens,
    *,
    timeout=25,
    client_factory=httpx.AsyncClient,
):
    if not api_key:
        raise ErrorClaude("sin_clave")
    headers = {
        "x-api-key": api_key,
        "anthropic-version": API_VERSION,
        "content-type": "application/json",
    }
    payload = preparar(model, system, messages, max_tokens)
    try:
        async with client_factory(timeout=timeout) as client:
            response = await client.post(API_URL, headers=headers, json=payload)
        if response.status_code != 200:
            raise ErrorClaude(f"http_{response.status_code}")
        try:
            data = response.json()
        except (ValueError, RecursionError):
            raise ErrorClaude("respuesta_invalida") from None
    except httpx.TimeoutException:
        raise ErrorClaude("tiempo_agotado") from None
    except httpx.HTTPError:
        raise ErrorClaude("conexion") from None
    return extraer_objeto(data, model)
