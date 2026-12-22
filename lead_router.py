"""Reglas comerciales y routing para José · Dr's Choice.

La lógica determinística resuelve intenciones críticas (postventa, reembolso,
B2B/B2C) y valida contacto antes de confirmar un lead.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def cargar_json(path: str | Path, default: dict | None = None) -> dict:
    path = Path(path)
    if not path.exists():
        return default or {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def normalizar(texto: str) -> str:
    texto = (texto or "").lower()
    reemplazos = str.maketrans("áéíóúüñ", "aeiouun")
    return texto.translate(reemplazos)


REEMBOLSO_COBERTURA_KW = [
    "tiene reembolso",
    "hay reembolso",
    "reembolsan",
    "reembolso isapre",
    "isapre",
    "seguro complementario",
    "codigo de reembolso",
    "código de reembolso",
    "reembolsable",
    "bonificacion",
    "bonificación",
    "cobertura de reembolso",
    "cobertura seguro",
    "institucion beneficiadora",
    "institución beneficiadora",
    "fonasa",
]
# Solo evidencia del mensaje ACTUAL, con límites de palabras. No tratar "soporte"
# (p. ej. soporte de muñeca), "cambio de tema" o "seguimiento" como postventa.
POSTVENTA_PATTERNS = [
    r"\b(?:como|donde|puedo|quiero|necesito) (?:puedo |hacer un )?(?:cambio|cambiar|devuelvo|devolver) (?:de |un |el |mi |la )*(?:producto|talla|modelo|collar|ortesis|pedido|compra)\b",
    r"\b(?:quiero|exijo|solicito|pido) (?:la |mi |una )?(?:garantia|plata de vuelta|dinero de vuelta|devolucion)\b",
    r"\b(?:devolucion de dinero|me devuelvan (?:la plata|el dinero)|se (?:me )?rompi[o]|me (?:fallo|llego roto)|fallaron los velcros|vino defectuos[oa])\b",
    r"\b(?:equipo|motomed|producto|velcro|ortesis|dispositivo)\b.{0,50}\b(?:no funciona|dejo de funcionar|no enciende|se dano|fallo)\b",
    r"\bpost[ -]?venta\b",
    r"\b(?:servicio|soporte|asistencia) tecnic[oa]\b",
    r"\b(?:tramitar|solicitar|hacer valer|activar|necesito|requiero|por) (?:la |una |mi )?garantia\b",
    r"\b(?:mi|nuestro|nuestra|el equipo que compre|el producto que compre)\b.{0,90}\b(?:fall[oa]|fallo|falla|no funciona|dejo de funcionar|se rompio|se descompuso|averiad[oa])\b",
    r"\b(?:mi equipo|mi producto|mi trotadora|mi dispositivo|mi compra|mi pedido)\b.{0,90}\b(?:reparar|reparacion|garantia|devolucion|cambiar|reclamo|no llego|no funciona)\b",
    r"\b(?:quiero|necesito|solicito|quisiera)\s+(?:hacer |tramitar |una |un )?(?:devolucion|reclamo|reparacion)\b",
    r"\b(?:devolver|reparar|cambiar)\s+(?:el |la |mi |un |una )?(?:producto|equipo|trotadora|pedido|compra|dispositivo)\b",
    r"\b(?:estado|seguimiento)\s+(?:de |del )?(?:mi |el )?(?:pedido|compra|reparacion)\b",
    r"\b(?:formulario|link|enlace)\s+(?:de |del )?soporte\b",
]


def es_postventa_actual(mensaje: str) -> bool:
    texto = normalizar(mensaje or "")
    if es_consulta_reembolso_cobertura(texto):
        return False
    if re.search(
        r"\b(?:no quiero|no necesito|no es|no busco) (?:un |una |la )?(?:devolucion|reclamo|reparacion|garantia|soporte|postventa)\b",
        texto,
    ):
        return False
    if re.search(
        r"\b(?:me rompi|se (?:me )?rompio) (?:la |el )?(?:muneca|tobillo|brazo|pierna|rodilla|hueso|ligamento|dedo)\b",
        texto,
    ):
        return False
    # Garantía como condición de una compra futura no es solicitud de postventa.
    if re.search(
        r"\b(?:que|cuanta|cuanto|cual|tiene|tienen|incluye)\b.{0,35}\bgarantia\b", texto
    ) and not re.search(
        r"\b(?:compre|fallo|falla|no funciona|reclamo|reparacion)\b", texto
    ):
        return False
    if re.search(
        r"\b(?:no necesito|no quiero|no busco|no es|no estoy pidiendo)\s+(?:el |la |un |una )?(?:post[ -]?venta|soporte tecnico|garantia)\b",
        texto,
    ):
        return False
    return any(re.search(patron, texto) for patron in POSTVENTA_PATTERNS)


def tipo_mensaje_social(mensaje: str) -> str | None:
    texto = re.sub(r"[^a-z0-9 ]", " ", normalizar(mensaje or ""))
    texto = " ".join(texto.split())
    if texto in {
        "hola",
        "jose",
        "holaa",
        "hola jose",
        "hola buenos dias",
        "hola buenas tardes",
        "hola buenas noches",
        "buenos dias",
        "buen dia",
        "buenas tardes",
        "buenas noches",
        "buenas",
        "hola que tal",
        "hola como estas",
    }:
        return "saludo"
    if texto in {
        "gracias",
        "muchas gracias",
        "ok gracias",
        "perfecto gracias",
        "listo gracias",
        "chao",
        "adios",
        "hasta luego",
        "eso es todo",
        "cerrar",
        "terminar",
        "cerrar conversacion",
        "no mas gracias",
        "nada mas",
        "muchas gracias por tu ayuda",
    }:
        return "cierre"
    return None


def cambio_explicito_tema(mensaje: str) -> bool:
    return bool(
        re.search(
            r"\b(?:otra consulta|otro tema|cambiando de tema|cambio de tema|nueva consulta|empecemos de nuevo|partamos de nuevo|reiniciar conversacion)\b",
            normalizar(mensaje or ""),
        )
    )


LICITACION_KW = [
    "licitacion",
    "licitación",
    "concurso",
    "bases",
    "propuesta",
    "adjudicacion",
    "adjudicación",
    "mercado publico",
    "mercado público",
    "compra publica",
    "compra pública",
]
INSTITUCION_KW = [
    "clinica",
    "clínica",
    "hospital",
    "cesfam",
    "centro medico",
    "centro médico",
    "centro de rehabilitacion",
    "centro de rehabilitación",
    "institucion",
    "institución",
    "universidad",
    "fundacion",
    "fundación",
    "mutual",
    "red de salud",
]
PROFESIONAL_KW = [
    "kinesiologo",
    "kinesiólogo",
    "kinesiologa",
    "kinesióloga",
    "terapeuta",
    "fisiatra",
    "traumatologo",
    "traumatólogo",
    "doctor",
    "doctora",
    "dr.",
    "dra.",
    "medico",
    "médico",
    "profesional",
    "consulta",
    "pacientes",
    "rehabilitacion",
    "rehabilitación",
]
PARTICULAR_KW = [
    "soy paciente",
    "mi mama",
    "mi mamá",
    "mi papa",
    "mi papá",
    "mi hijo",
    "mi hija",
    "para mi",
    "para mí",
    "para uso personal",
    "particular",
    "comprar online",
    "tienda online",
]
COTIZACION_KW = [
    "cotizar",
    "cotizacion",
    "cotización",
    "precio",
    "valor",
    "cuanto",
    "cuánto",
    "presupuesto",
    "disponibilidad",
    "stock",
    "comprar",
    "compra",
    "necesito",
    "me interesa",
]
COMPRA_RAPIDA_KW = [
    "comprar online",
    "tienda online",
    "link",
    "comprar ahora",
    "pagar",
    "carrito",
]

EMAIL_RE = re.compile(
    r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![A-Z0-9._%+-])",
    re.IGNORECASE,
)
EMAIL_CANDIDATE_RE = re.compile(
    r"(?:correo|email|e-mail|mail)\s*(?:es|:|=)?\s*([^\s,;]+)", re.IGNORECASE
)
PHONE_CANDIDATE_RE = re.compile(
    r"(?:telefono|teléfono|celular|fono|whatsapp)\s*(?:es|:|=)?\s*([+\d][\d\s().-]{6,30})",
    re.IGNORECASE,
)
PHONE_GENERIC_RE = re.compile(r"(?<!\d)(?:\+?56[\s().-]*)?(?:\d[\s().-]*){9}(?!\d)")


def validar_email(valor: str | None) -> bool:
    return bool(valor and EMAIL_RE.fullmatch(valor.strip()))


def normalizar_telefono(valor: str | None) -> str | None:
    if not valor:
        return None
    digits = re.sub(r"\D", "", valor)
    if len(digits) == 11 and digits.startswith("56"):
        digits = digits[2:]
    return digits


def validar_telefono_chile(valor: str | None) -> bool:
    digits = normalizar_telefono(valor)
    return bool(digits and len(digits) == 9)


def _texto_historial(historial: list | None, mensaje: str) -> str:
    return "\n".join(
        [
            str(m.get("content", ""))
            for m in (historial or [])
            if m.get("role") == "user"
        ]
        + [mensaje or ""]
    )


def extraer_datos_contacto(
    historial: list | None, mensaje: str, phone_origen: str | None = None
) -> dict[str, Any]:
    texto = _texto_historial(historial, mensaje)
    emails = list(EMAIL_RE.finditer(texto))
    phones = list(PHONE_GENERIC_RE.finditer(texto))
    email_match = emails[-1] if emails else None
    phone_match = phones[-1] if phones else None

    ultimo = mensaje or ""
    email_cand_match = re.search(
        r"\b(?:mi |nuevo )?(?:correo(?: electronico)?|email|e-mail|mail)\s*(?:es\s+|[:=]\s*|(?=\S*[.@]))([^\s,;?]+)",
        ultimo,
        re.I,
    )
    if (
        re.search(
            r"\b(?:cual|dime|sabes|tienen|tienes|dame|indica|envias)\b",
            normalizar(ultimo),
        )
        and "@" not in ultimo
    ):
        email_cand_match = None
    phone_cand_match = PHONE_CANDIDATE_RE.search(ultimo)
    email_candidato = (
        email_cand_match.group(1).strip(" .") if email_cand_match else None
    )
    if not email_candidato and "@" in ultimo and not EMAIL_RE.search(ultimo):
        email_candidato = ultimo.strip()
    telefono_candidato = phone_cand_match.group(1).strip() if phone_cand_match else None

    email_valido = email_match.group(0) if email_match else None
    telefono_valido = (
        phone_match.group(0)
        if phone_match and validar_telefono_chile(phone_match.group(0))
        else None
    )

    # El número de origen de WhatsApp es un contacto válido aunque el usuario no lo escriba.
    telefono_origen = None
    if (
        phone_origen
        and phone_origen != "web_user"
        and validar_telefono_chile(phone_origen)
    ):
        telefono_origen = phone_origen

    errores = []
    if email_candidato and not validar_email(email_candidato):
        errores.append("email_invalido")
    if telefono_candidato and not validar_telefono_chile(telefono_candidato):
        errores.append("telefono_invalido")

    return {
        "email": email_valido,
        "telefono": telefono_valido or telefono_origen,
        "telefono_origen_whatsapp": telefono_origen,
        "email_candidato": email_candidato,
        "telefono_candidato": telefono_candidato,
        "errores_validacion": errores,
        "contacto_valido": bool(email_valido or telefono_valido or telefono_origen),
    }


def es_consulta_reembolso_cobertura(
    mensaje: str, historial: list | None = None
) -> bool:
    # Se decide por el mensaje actual para que una consulta previa de Isapre no
    # contamine todos los turnos siguientes de la misma conversación.
    texto = normalizar(mensaje or "")
    return any(normalizar(k) in texto for k in REEMBOLSO_COBERTURA_KW)


def _contiene_kw(texto: str, palabras: list) -> bool:
    return any(
        re.search(r"(?<!\w)" + re.escape(normalizar(k)) + r"(?!\w)", texto)
        for k in palabras
    )


def inferir_tipo_cliente(
    mensaje: str, clasificador: dict | None = None, historial: list | None = None
) -> str:
    actual = normalizar(mensaje or "")
    if tipo_mensaje_social(mensaje):
        return "desconocido"
    if es_postventa_actual(mensaje):
        return "postventa"
    # Priorizar el contexto explícito del turno actual. El tipo de cliente no
    # debe heredarse del texto de José ni de la intención de postventa previa.
    if re.search(
        r"\b(?:me operaron|me opere|me operan|me recetaron|me indicaron|soy paciente)\b",
        actual,
    ):
        return "particular"
    tipo_clf = (clasificador or {}).get("tipo_cliente")
    if _contiene_kw(actual, LICITACION_KW):
        return "licitacion"
    if re.search(
        r"\b(?:para mi consulta|soy (?:un |una )?(?:fisioterapeuta|kine))\b", actual
    ):
        return "profesional_salud"
    if _contiene_kw(actual, INSTITUCION_KW):
        return "institucion"
    # No asumir que alguien es profesional solo por mencionar una consulta,
    # rehabilitación, pacientes o al médico tratante.
    if re.search(
        r"\b(?:soy|trabajo como|me dedico a|somos)\s+(?:un[ao]? )?(?:kinesiolog[oa]|terapeuta|fisiatra|traumatolog[oa]|doctor[ a]?|medic[oa]|profesional)\b",
        actual,
    ):
        return "profesional_salud"
    if tipo_clf in {"institucion", "licitacion", "profesional_salud"} and re.search(
        r"\bpara mi (?:consulta|equipo|centro|negocio|laboratorio)\b", actual
    ):
        return tipo_clf
    if _contiene_kw(
        actual,
        [k for k in PARTICULAR_KW if k not in {"comprar online", "tienda online"}],
    ):
        return "particular"
    if tipo_clf in {"particular", "profesional_salud", "institucion", "licitacion"}:
        return tipo_clf
    # Un clasificador que arrastra postventa no puede disparar ese canal.
    if tipo_clf == "postventa":
        return "desconocido"
    segmento = (clasificador or {}).get("segmento", "")
    score = float(
        (clasificador or {}).get("score_final", (clasificador or {}).get("score", 50))
        or 50
    )
    if segmento in {"profesional", "medico", "especialista"} or score >= 61:
        return "profesional_salud"
    # Solo como respaldo: evidencia de perfil explícita en mensajes del usuario.
    for m in reversed((historial or [])[-6:]):
        if m.get("role") != "user":
            continue
        previo = normalizar(str(m.get("content", "")))
        if _contiene_kw(previo, PARTICULAR_KW):
            return "particular"
        if _contiene_kw(previo, INSTITUCION_KW):
            return "institucion"
        if re.search(
            r"\bsoy (?:un[ao]? )?(?:kinesiolog[oa]|medic[oa]|terapeuta|fisiatra|doctor[ a]?)\b",
            previo,
        ):
            return "profesional_salud"
    return "desconocido"


def inferir_intencion(
    mensaje: str, tipo_cliente: str, historial: list | None = None
) -> str:
    texto = normalizar(mensaje or "")
    social = tipo_mensaje_social(mensaje)
    if social:
        return social
    if es_consulta_reembolso_cobertura(mensaje, historial):
        return "reembolso_cobertura"
    if es_postventa_actual(mensaje):
        return "postventa"
    if _contiene_kw(texto, LICITACION_KW):
        return "licitacion"
    if re.search(r"\b(?:cotizar|cotizacion|presupuesto)\b", texto):
        return "cotizacion"
    if _contiene_kw(texto, COMPRA_RAPIDA_KW):
        return "compra_rapida"
    if _contiene_kw(texto, COTIZACION_KW):
        return (
            "cotizacion"
            if tipo_cliente in {"profesional_salud", "institucion", "licitacion"}
            else "compra_producto"
        )
    return "consulta_producto"


def resolver_derivacion(
    mensaje: str,
    clasificador: dict | None,
    historial: list | None,
    contexto_catalogo: str,
    commercial_policy: dict,
    routing_rules: dict,
    phone_origen: str | None = None,
) -> dict[str, Any]:
    tipo_cliente = inferir_tipo_cliente(mensaje, clasificador, historial)
    intencion = inferir_intencion(mensaje, tipo_cliente, historial)
    # Solo se acepta la ficha individual ya resuelta. Nunca buscar enlaces en un bloque RAG.
    tiene_tienda = bool(
        re.fullmatch(
            r"URL tienda online: https://tienda\.(?:drchoice|doctorchoice)\.cl/[^\s]+",
            contexto_catalogo or "",
        )
    )
    contacto = extraer_datos_contacto(historial, mensaje, phone_origen)
    destino_ventas = commercial_policy.get("cotizacion_b2b", {}).get(
        "derivar_a", "tzordan@doctorchoice.cl"
    )
    soporte_url = commercial_policy.get("postventa", {}).get("url", "")

    canal, accion, destino, permite_tienda = (
        "nurturing",
        "hacer_una_pregunta_de_calificacion",
        None,
        False,
    )
    if intencion in {"saludo", "cierre"}:
        canal, accion = "nurturing", intencion
    elif intencion == "reembolso_cobertura":
        canal, accion = "informacion_reembolso", "responder_politica_reembolso"
    elif intencion == "postventa":
        canal, accion, destino = "postventa", "derivar_formulario_soporte", soporte_url
    elif tipo_cliente in {
        "institucion",
        "licitacion",
        "profesional_salud",
    } or intencion in {"licitacion", "cotizacion"}:
        canal, accion, destino = (
            "ventas_b2b",
            "preparar_solicitud_sin_envio",
            destino_ventas,
        )
    elif tipo_cliente == "particular" and tiene_tienda and intencion != "cotizacion":
        canal, accion, destino, permite_tienda = (
            "tienda_online",
            "enviar_link_tienda_y_recordar_compra_online",
            "url_tienda_online_del_producto",
            True,
        )
    elif tipo_cliente == "particular":
        canal, accion, destino = (
            "ventas_b2b",
            "preparar_solicitud_sin_envio",
            destino_ventas,
        )
    elif intencion in {"cotizacion", "compra_producto", "compra_rapida"}:
        canal, accion, destino = (
            "ventas_b2b",
            "preparar_solicitud_sin_envio",
            destino_ventas,
        )

    datos_faltantes = []
    if canal == "ventas_b2b" and not contacto.get("contacto_valido"):
        datos_faltantes.append("telefono_o_email_valido")
    if tipo_cliente in {"institucion", "licitacion", "profesional_salud"}:
        datos_faltantes.extend(["nombre", "institucion_o_rol"])
    elif canal in {"ventas_b2b", "tienda_online"}:
        datos_faltantes.append("nombre")
    datos_faltantes.extend(contacto.get("errores_validacion", []))

    es_lead_potencial = canal in {"ventas_b2b", "tienda_online", "postventa"}
    return {
        "tipo_cliente": tipo_cliente,
        "intencion": intencion,
        "canal_recomendado": canal,
        "accion": accion,
        "destino_derivacion": destino,
        "permite_tienda_online": permite_tienda,
        "producto_con_tienda_online": tiene_tienda,
        "datos_contacto_detectados": contacto,
        "datos_faltantes": list(dict.fromkeys(datos_faltantes)),
        "contacto_invalido": contacto.get("errores_validacion", []),
        "es_lead_potencial": es_lead_potencial,
    }


def construir_bloque_routing(routing: dict | None) -> str:
    if not routing:
        return "Sin routing calculado. Califica la necesidad antes de derivar."
    contacto = routing.get("datos_contacto_detectados", {}) or {}
    return "\n".join(
        [
            f"- Tipo cliente probable: {routing.get('tipo_cliente')}",
            f"- Intención probable: {routing.get('intencion')}",
            f"- Canal recomendado: {routing.get('canal_recomendado')}",
            f"- Acción comercial: {routing.get('accion')}",
            f"- Destino interno: {routing.get('destino_derivacion')}",
            f"- Producto con tienda online: {routing.get('producto_con_tienda_online')}",
            f"- Contacto válido detectado: {contacto.get('contacto_valido')}",
            f"- Errores de validación: {', '.join(routing.get('contacto_invalido', [])) or 'ninguno'}",
            f"- Datos faltantes: {', '.join(routing.get('datos_faltantes', []))}",
        ]
    )
