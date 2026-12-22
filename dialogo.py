"""Reglas de conversación por solicitud. Todo el estado pertenece a una sola sesión."""

import re
from difflib import SequenceMatcher

from catalogo import (
    COMPARE,
    COUNT,
    LINK,
    LIST,
    MISSING,
    SUGGEST,
    clean,
    listado,
    por_modelo,
    tema,
)
from lead_router import (
    es_consulta_reembolso_cobertura,
    es_postventa_actual,
    normalizar,
    resolver_derivacion,
    tipo_mensaje_social,
)

FOLLOW_SUPPORT = (
    r"\b(?:(?:de|desde|en) (?:otra |una |mi |la )?region|soy de|venga|visita|urgente|cuanto demora|cuanto tarda|"
    r"respuesta|me contact|ya (?:lo |les )?(?:hice|envie|mande|llene)|reclamo|"
    r"plata de vuelta|cambiarl[oa]|la talla|como (?:lo hago|sigo)|me urge|"
    r"pacientes agendados|a domicilio|a quien|donde lo|devolver|el formulario|"
    r"no me responden|aun no|garantia|sigo esperando|mi caso|hoy mismo)\b"
)
PRICE = r"\b(?:preci\w*|valor(?:es)?|presupuesto|cuanto (?:cuesta\w*|sale\w*|vale\w*|cobran)|descuento\w*|stock|disponibilidad|disponible\w*)\b"
QUOTE = r"\b(?:cotizar|cotizacion\w*|presupuesto para|quiero que me (?:llamen|contacten)|hablar con (?:ventas|un ejecutivo|un representante)|pedir una demo)\b"
PATIENT = r"\b(?:me operaron|me opere|operacion de|recien operad[oa]|postoperatori\w*|(?:tras|despues de) (?:una |la |mi )?(?:operacion|cirugia)|me hicieron (?:una |la )?cirugia)\b"
DECLINE = r"\b(?:no (?:tengo|uso|quiero dar|doy|voy a dar)|prefiero no|sin correo|no se aun|por definir|omitir|saltar)\b"
PREGUNTA_MANUAL = re.compile(
    r"\b(?:incluyen?|traen?|vienen? con|entregan?|adjuntan?|cuentan? con) "
    r"(?:(?:un|el|las|sus) )?(?:manual(?:es)?|instrucciones)(?: de uso)?\b"
)
SALE_FIELDS = {
    "nombre": "¿A qué nombre preparo la solicitud?",
    "institucion": "¿Para qué institución o consulta trabajas?",
    "ciudad": "¿En qué ciudad necesitas el producto?",
    "email": "¿Qué correo prefieres para la cotización?",
    "telefono": "¿Qué número de contacto prefieres?",
    "uso": "¿En qué servicio o para qué uso lo necesitan?",
    "plazo": "¿Para cuándo estiman la compra?",
}
PRO = {"institucion", "profesional_salud", "licitacion"}


def sigue_soporte(s, msg):
    t = normalizar(msg)
    return (
        s["routing"].get("canal_recomendado") == "postventa"
        and not (
            tipo_mensaje_social(msg)
            or es_consulta_reembolso_cobertura(msg)
            or re.search(
                QUOTE
                + "|"
                + PATIENT
                + "|"
                + MISSING
                + r"|\b(?:busco|comprar|no quiero soporte)\b",
                t,
            )
        )
        and bool(re.search(FOLLOW_SUPPORT, t))
    )


def reiniciar_tema(s, msg):
    if not s or not s["historial"] or tipo_mensaje_social(msg):
        return False
    t = normalizar(msg)
    if sigue_soporte(s, msg):
        return False
    if s["routing"].get("canal_recomendado") == "postventa":
        return not es_postventa_actual(msg)
    if es_postventa_actual(msg):
        return True
    if re.search(PATIENT, t) and not s.get("paciente"):
        return True
    new = tema(t)
    if new and s.get("grupo") and new != s["grupo"]:
        return not re.search(
            r"\b(?:comparar|comparame|diferencia entre|junto con)\b", t
        )
    return bool(
        s.get("cotizando")
        and re.search(r"\b(?:ahora (?:busco|quiero)|otro producto|cambiemos)\b", t)
    )


def contestar_soporte(s, t, link, follow):
    if re.search(r"venga|urgente|hoy|pacientes agendados", t):
        text = "Entiendo la urgencia. No puedo confirmar una visita para hoy. Indica el equipo, tu ciudad y la urgencia en la solicitud de Soporte."
    elif re.search(r"plata|garantia|dinero|devolucion", t):
        text = "Entiendo tu molestia. El equipo de Soporte debe evaluar la garantía o devolución. Si ya escribiste, conserva el comprobante y la referencia de tu solicitud."
    elif re.search(r"region", t):
        text = "Puedes enviar la solicitud por internet desde tu región. Indica tu comuna y espera las instrucciones de Soporte antes de enviar el producto."
    elif re.search(r"talla|cambi|no me sirve", t):
        text = "Para solicitar el cambio, indica en Soporte el producto, la talla o modelo y el motivo. El equipo revisará si corresponde."
    elif re.search(
        r"pesimo|esperando|molest|ya (?:lo )?(?:envie|hice)|sin respuesta", t
    ):
        text = "Lamento la espera y el problema con tu producto. Si ya ingresaste el caso, conserva su referencia para el seguimiento. Si aún no lo hiciste, puedes usar el formulario de Soporte."
    elif follow:
        text = "Para continuar con el mismo caso, incluye la referencia de tu solicitud si ya la tienes. No puedo consultar su estado desde aquí."
    else:
        text = "Lamento el inconveniente. Para que Soporte pueda revisarlo, describe el problema e indica el modelo en el formulario."
    if not link:
        return text + " No tengo el enlace confirmado."
    if (follow or s.get("soporte_mostrado")) and not re.search(LINK + "|formulario", t):
        return text
    s["soporte_mostrado"] = True
    return text + "\n" + link


def capturar(s, msg, clf, route, policy):
    """Datos literales, solo del cliente. Una corrección explícita reemplaza el valor previo."""
    saved = s.setdefault("campos", {})
    omitted = s.setdefault("omitidos", [])
    t = normalizar(msg)
    pending = s.get("pregunta")
    from lead_router import extraer_datos_contacto

    # Los contactos previos viven en campos, no se vuelven a extraer del historial.
    source = route["datos_contacto_detectados"].get("telefono_origen_whatsapp")
    contact = extraer_datos_contacto([], msg, source)
    invalid = s.setdefault("por_corregir", set())
    errors = route["contacto_invalido"]
    for field in ("email", "telefono"):
        value = contact.get(field)
        if field + "_invalido" in errors:
            saved.pop(field, None)
            invalid.add(field)
        elif field in invalid and (
            not value or (field == "telefono" and not re.search(r"\d{3}", msg))
        ):
            continue
        elif value and (
            field not in saved
            or field == "email"
            or value != contact.get("telefono_origen_whatsapp")
        ):
            saved[field] = value
            invalid.discard(field)
            if field in omitted:
                omitted.remove(field)
    if pending and re.search(DECLINE, t) and pending not in omitted:
        omitted.append(pending)
    if (
        re.search(r"\b(?:sin correo|no (?:uso|tengo) (?:correo|mail))\b", t)
        and "email" not in omitted
    ):
        omitted.append("email")
    for k, v in (clf.get("datos") or {}).items():
        if (
            k in {"nombre", "institucion", "ciudad", "plazo", "uso", "rol"}
            and isinstance(v, str)
            and 1 < len(v) <= 75
            and normalizar(v) in t
        ):
            saved[k] = v.strip()
    for k, pattern in {
        "nombre": r"(?:^|\b)(?:me llamo|mi nombre es|nombre\s*:|soy)\s+([a-záéíóúüñ]+(?: +[a-záéíóúüñ]+){0,2})(?=,|$|\s+(?:de|del|y|en)\b)",
        "institucion": r"\b((?:hospital|universidad|clínica|clinica|cesfam|fundación)\s+(?!queremos|que|para|necesito|y\b)[\w ]{2,55})(?=[,.;\n]|$)",
        "ciudad": r"\b(?:ciudad[ :]+|es en |estamos en |soy de |vivo en )([a-záéíóúüñ ]{2,35})(?=[.,;\n]|$)",
        "plazo": r"\b(?:pr[oó]ximo a[nñ]o|este mes|pr[oó]ximo mes|en \d+ (?:semanas|d[ií]as|meses)|para (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre))\b",
        "uso": r"\b(?:uso|servicio|[aá]rea)\s*[:]\s*([^,\n;]{2,60})",
    }.items():
        m = re.search(pattern, msg, re.I)
        if m:
            val = m.group(1 if m.lastindex else 0).strip()
            if k == "nombre" and re.search(
                r"\b(?:de|particular|paciente|kinesiolog\w*|fisioterapeuta|medico|profesional|doctor|un|una|comprador\w*)\b",
                normalizar(val),
            ):
                continue
            saved[k] = val
    parts = [p.strip() for p in re.split("[,;\n]", msg)]
    if len(parts) > 1 and (pending == "nombre" or "institucion" in saved or "@" in msg):
        if re.fullmatch(
            r"[A-Za-zÁÉÍÓÚáéíóúñÑ]+(?: [A-Za-zÁÉÍÓÚáéíóúñÑ]+){0,2}", parts[0]
        ) and not re.search(
            r"\b(?:hola|soy|necesito|mi|correo|quiero|hospital|clinica|universidad|cotizar|es)\b",
            normalizar(parts[0]),
        ):
            saved["nombre"] = parts[0]
        if (
            len(parts) > 2
            and "institucion" in saved
            and re.fullmatch(r"[a-z ]{2,32}", normalizar(parts[2]))
        ):
            saved["ciudad"] = parts[2]
    if (
        pending not in saved
        and pending in {"nombre", "institucion", "ciudad", "uso", "plazo"}
        and not PREGUNTA_MANUAL.search(t)
        and not re.search(DECLINE, t)
        and not errors
        and not re.search(
            r"\b(?:mi nombre|me llamo|soy|ciudad|nombre|es en|soy de|estamos en|vivo en|al numero|mi correo|mi telefono|el mismo|ese numero|hola|no se|este numero|whatsapp|cotizar|quiero|gracias|para cuando|si|no)\b|[@?:,;\n]",
            t,
        )
        and re.fullmatch(r"[a-z0-9 ]{2,55}", t)
    ):
        if pending not in ("nombre", "ciudad") or re.fullmatch(r"[a-z ]{2,32}", t):
            saved[pending] = msg.strip()
    if re.search(
        r"\b(?:al numero|este numero|mismo numero|por whatsapp|a este whatsapp)\b", t
    ) and contact.get("telefono_origen_whatsapp"):
        saved["telefono"] = contact["telefono_origen_whatsapp"]
        saved["whatsapp_confirmado"] = True
    fields = policy.get("campos_conversacion", {}).get(
        "institucional" if s["perfil"] in PRO else "particular", list(SALE_FIELDS)
    )
    missing = [
        f for f in fields if f in SALE_FIELDS and not saved.get(f) and f not in omitted
    ]
    route["datos_contacto_detectados"] = {
        k: saved.get(k) for k in ("email", "telefono")
    }
    route["datos_faltantes"] = missing + errors
    route["campos"] = saved.copy()
    route["omitidos"] = omitted.copy()
    return missing


def pregunta_venta(s, missing):
    if not missing:
        s.pop("pregunta", None)
        return (
            "Ya tengo los antecedentes que compartiste para Ventas. El envío al equipo está pendiente."
            if not s["omitidos"]
            else "Podemos dejar la solicitud incompleta por ahora. El envío a Ventas sigue pendiente."
        )
    key = missing[0]
    s["pregunta"] = key
    if key == "nombre" and "institucion" in missing:
        return "¿Me indicas tu nombre y el de la institución o consulta?"
    if (
        key == "email"
        and s["campos"].get("telefono")
        and not s["campos"].get("whatsapp_confirmado")
    ):
        return "¿Qué correo prefieres para la cotización? ¿Podemos usar este WhatsApp como teléfono de contacto?"
    return SALE_FIELDS[key]


def evitar_bucle(s, reply, route):
    prev = [m["content"] for m in s["historial"][-6:] if m["role"] == "assistant"]
    if not prev or route["intencion"] == "reembolso_cobertura":
        return reply

    def similar(a, b):
        a, b = [clean(re.sub(r"https?://\S+", "", x)) for x in (a, b)]
        return a == b or (
            min(len(a), len(b)) > 42 and SequenceMatcher(None, a, b).ratio() > 0.93
        )

    if not similar(reply, prev[-1]) and not (
        len(prev) >= 3 and similar(reply, prev[-2]) and similar(prev[-1], prev[-3])
    ):
        return reply
    if route["canal_recomendado"] == "postventa":
        alternatives = [
            "¿Ya ingresaste la solicitud o necesitas ayuda para completar el formulario de Soporte?",
            "Si ya tienes una solicitud, usa su referencia para el seguimiento. ¿Qué parte del proceso te falta resolver?",
        ]
        if re.search(LINK + "|formulario", normalizar(s.get("actual", ""))):
            return "Te comparto de nuevo el enlace de Soporte.\n" + (
                route.get("destino_derivacion") or ""
            )
    elif route["contacto_invalido"]:
        alternatives = [
            "El dato sigue incompleto. ¿Puedes escribir solo el correo o teléfono que quieres corregir?",
            "Si prefieres continuar sin ese dato, escribe «omitir».",
        ]
    elif s.get("pregunta"):
        alternatives = [
            "¿Quieres completar el dato pendiente o prefieres escribir «omitir» para continuar?",
            "Podemos seguir con tus consultas y completar los datos después.",
        ]
    elif route["canal_recomendado"] == "tienda_online" and "https://" in reply:
        return (
            "Puedes revisar la ficha de compra aquí.\n"
            + "https://"
            + reply.split("https://", 1)[1]
        )
    else:
        s["oferta"] = True
        alternatives = [
            "Parece que no te estoy entendiendo bien. ¿Quieres que preparemos una solicitud para un ejecutivo de Ventas?",
            "¿Qué quieres hacer ahora? Puedo comparar alternativas o preparar una solicitud para Ventas.",
            "¿Qué dato te falta para decidir? Si prefieres hablar con un ejecutivo, dime «sí».",
        ]
    return next(
        (a for a in alternatives if a not in prev),
        next(a for a in alternatives if a != prev[-1]),
    )


def resolver(s, msg, clf, cat, policy, rules, phone):
    """Devuelve (ruta, respuesta determinista o None). Nunca envía correos."""
    t = normalizar(msg).strip()
    s["actual"] = msg
    social = tipo_mensaje_social(msg)
    follow = sigue_soporte(s, msg)
    explicit = tema(t)
    group = explicit or s.get("grupo", "")
    s["grupo"] = group
    item = cat.match(msg, group)
    rows = cat.grupo(group)
    if group == "tobillo y pie" and re.search("equino|caido|foot[ -]?up|otp", t):
        rows = [p for p in rows if "tobillera" not in p["id"]]
    before = cat.seleccion(s.get("opciones", []))
    if not item and before:
        for index, pat in enumerate(["primer[ao]", "segund[ao]", "tercer[ao]"]):
            if re.search(r"\b" + pat + r"\b", t) and index < len(before):
                item = before[index]
    if (
        not item
        and group == "bandas elásticas"
        and re.search(r"\b(?:con|sin) latex\b", t)
    ):
        item = cat.match("banda elástica " + msg, group)
    if (
        not item
        and s.get("producto")
        and not explicit
        and not re.search(
            r"\b(?:otra|otro|para (?:un|una|el|la)|de (?:un|una|el|la))\b", t
        )
        and re.search(
            LINK
            + "|"
            + PRICE
            + "|"
            + QUOTE
            + r"|\b(?:ese|esa|este|esta|el mismo|especificaciones|caracteristicas|medidas|ficha tecnica)\b",
            t,
        )
    ):
        item = cat.rows.get(s["producto"])
    if item and not re.search(MISSING, t):
        s["producto"] = item["id"]
    if re.search(MISSING, t):
        s.pop("producto", None)
        item = None
    perfil = clf.copy()
    if s.get("perfil") in PRO and not re.search(
        r"\b(?:soy particular|uso personal|soy paciente)\b", t
    ):
        perfil["tipo_cliente"] = s["perfil"]
    elif s.get("perfil") == "particular" and not re.search(
        r"\b(?:institucion|hospital|clinica|universidad|soy (?:kine|fisioterapeuta))", t
    ):
        perfil["tipo_cliente"] = "particular"
    if (
        re.search(
            r"\b(?:comprar directo|quiero comprar|comprar para mi|uso personal)\b", t
        )
        and s.get("perfil") not in PRO
        and perfil.get("tipo_cliente") not in PRO
    ):
        perfil["tipo_cliente"] = "particular"
    shop = (
        item["shop"]
        if item and not s.get("cotizando") and not re.search(QUOTE, t)
        else ""
    )
    r = resolver_derivacion(
        msg,
        perfil,
        s["historial"],
        "URL tienda online: " + shop if shop else "",
        policy,
        rules,
        phone,
    )
    if social:
        if social == "cierre":
            s["cerrada"] = True
            return (
                r,
                "¡Gracias por escribirnos! Aquí estaré si necesitas hacer otra consulta.",
            )
        return r, "¡Hola! Soy José de Dr’s Choice. ¿En qué te puedo ayudar hoy? 😊"
    if r["intencion"] == "reembolso_cobertura":
        return r, policy.get("reembolsos", {}).get(
            "respuesta_aprobada"
        ) or "No tengo la política de reembolso confirmada."
    if follow or r["intencion"] == "postventa":
        link = policy.get("postventa", {}).get("url", "")
        s.setdefault("caso_soporte", msg[:250])
        r.update(
            resumen_necesidad=s["caso_soporte"],
            intencion="postventa",
            canal_recomendado="postventa",
            destino_derivacion=link,
            tipo_cliente="postventa",
            accion="orientar_soporte",
            permite_tienda_online=False,
            es_lead_potencial=True,
        )
        return r, contestar_soporte(s, t, link, follow)
    if (
        re.search(r"\b(?:para mi consulta|consulta de kine|soy fisioterapeuta)\b", t)
        and s.get("perfil") != "institucion"
        and r["tipo_cliente"] not in {"institucion", "licitacion"}
    ):
        r.update(
            tipo_cliente="profesional_salud",
            canal_recomendado="ventas_b2b",
            permite_tienda_online=False,
            accion="preparar_solicitud_sin_envio",
            destino_derivacion=policy.get("cotizacion_b2b", {}).get("derivar_a"),
        )
    if s.get("perfil") == "institucion" and r["tipo_cliente"] == "profesional_salud":
        r["tipo_cliente"] = "institucion"
    s["perfil"] = r["tipo_cliente"]
    if r["canal_recomendado"] == "tienda_online":
        r["destino_derivacion"] = shop
    if re.search(PATIENT, t):
        s["paciente"] = True
    if (
        s.get("paciente")
        and (not item or re.search(PATIENT, t))
        and not re.search(QUOTE, t)
    ):
        s.pop("producto", None)
        r.update(
            canal_recomendado="nurturing",
            permite_tienda_online=False,
            es_lead_potencial=False,
            accion="aclarar_indicacion",
            destino_derivacion=None,
        )
        if re.search(LINK, t):
            return (
                r,
                "Para darte el enlace correcto necesito el nombre o modelo que te indicaron. ¿Lo tienes a mano?",
            )
        if re.search("inmoviliz|ejercit", t):
            return (
                r,
                "Entiendo que buscas inmovilizar primero y ejercitar después. ¿Tu equipo tratante te indicó algún tipo de órtesis o modelo para esta etapa?",
            )
        return (
            r,
            "Espero que tu recuperación vaya bien. ¿Qué indicación te dieron para la muñeca?"
            if group == "muñeca"
            else "¿Qué producto te indicó tu equipo tratante?",
        )
    accepted = s.pop("oferta", False) and clean(msg) in {
        "si",
        "si por favor",
        "si porfa",
        "claro",
        "bueno",
        "ok",
    }
    quote = bool(re.search(QUOTE, t) or accepted)
    if (
        re.search(r"comprar directo|solo (?:me )?(?:sale|aparece) cotizar", t)
        and not item
        and not re.search(r"quiero cotizar", t)
    ):
        r.update(
            canal_recomendado="nurturing",
            accion="identificar_producto",
            es_lead_potencial=False,
            destino_derivacion=None,
        )
        return (
            r,
            "La compra directa depende del producto. Si solo ves «Cotizar», puedo revisar si hay una ficha de compra en la tienda. ¿Qué producto buscas?",
        )
    if (
        quote
        or r["intencion"] == "licitacion"
        or (s["perfil"] in PRO and re.search(r"proyecto|asesorarme|queremos armar", t))
    ):
        s["cotizando"] = True
        preceding = [m["content"] for m in s["historial"] if m["role"] == "user"]
        s.setdefault(
            "necesidad", (preceding[0] if accepted and preceding else msg)[:300]
        )
    consulta_manual = s.get("cotizando") and PREGUNTA_MANUAL.search(t)
    if s.get("cotizando"):
        if consulta_manual and not PREGUNTA_MANUAL.search(normalizar(s["necesidad"])):
            # Registrar la consulta de seguimiento sin copiar otros datos del turno.
            nota = " Confirmar si incluye manual de uso."
            s["necesidad"] = s["necesidad"][: 300 - len(nota)] + nota
        r.update(
            canal_recomendado="ventas_b2b",
            permite_tienda_online=False,
            es_lead_potencial=True,
            destino_derivacion=policy.get("cotizacion_b2b", {}).get("derivar_a"),
            accion="preparar_solicitud_sin_envio",
            resumen_necesidad=s["necesidad"],
        )
    missing = capturar(s, msg, clf, r, policy)
    if r["contacto_invalido"]:
        err = " y ".join(
            x.split("_")[0].replace("telefono", "teléfono").replace("email", "correo")
            for x in r["contacto_invalido"]
        )
        return (
            r,
            f"Necesito revisar el formato de este dato ({err}). ¿Puedes escribirlo de nuevo?",
        )
    if re.search(r"\b(?:horarios?|a que hora|cuando abren|cuando cierran)\b", t):
        return (
            r,
            "No tengo un horario de atención confirmado. Te sugiero verificarlo con la tienda antes de ir.",
        )
    if re.search(r"correo (?:de|del) (?:ventas|servicio|soporte)", t):
        return (
            r,
            "No tengo una casilla pública confirmada para esa área. ¿Qué necesitas consultar?",
        )
    if re.search(r"\b(?:que venden|que ofrecen|a que se dedican)\b", t) and not group:
        return (
            r,
            "Trabajamos con equipos de rehabilitación y evaluación, órtesis e insumos. ¿Buscas algo para uso personal, una consulta o un proyecto institucional?",
        )
    if (
        re.search(r"\b(?:asesoria|necesito ayuda|ayuda|menu)\b", t)
        and not group
        and not s.get("cotizando")
    ):
        return (
            r,
            "¿Necesitas cotizar, buscar un producto, asesoría para un proyecto o ayuda con una compra anterior?",
        )
    if re.search(PRICE, t):
        if re.search(r"presencial|precencial|tienda fisica|sucursal|iguales", t):
            return (
                r,
                "No puedo confirmar que las condiciones sean iguales en tienda y en línea. Ventas puede revisar tu caso antes de que vayas.",
            )
        if "capacitacion" in t:
            return (
                r,
                "Ventas debe confirmar las condiciones de capacitación para cada equipo. ¿Sobre cuál necesitas consultar?",
            )
        if not re.search(SUGGEST, t):
            if not s.get("cotizando"):
                s.update(cotizando=True, necesidad=msg[:300])
            r.update(
                canal_recomendado="ventas_b2b",
                permite_tienda_online=False,
                es_lead_potencial=True,
                destino_derivacion=policy.get("cotizacion_b2b", {}).get("derivar_a"),
                accion="preparar_solicitud_sin_envio",
                resumen_necesidad=s["necesidad"],
            )
            return (
                r,
                "Ventas puede revisar las condiciones comerciales de tu solicitud. "
                + pregunta_venta(s, missing),
            )
    if re.search(MISSING, t):
        evidence = [p for p in rows if p["web"] or p["shop"]]
        if evidence:
            s["opciones"] = [p["id"] for p in evidence[:3]]
            if s.get("discrepancia"):
                s["oferta"] = True
                return (
                    r,
                    "Gracias por aclararlo. No puedo confirmar ese modelo en la web. ¿Quieres que comparemos las alternativas del catálogo o prefieres consultar a Ventas?",
                )
            s["discrepancia"] = True
            return r, listado(
                evidence[:3],
                intro="No puedo confirmar esa publicación. Estas otras opciones tienen ficha en el catálogo.",
            )
        return (
            r,
            "No puedo verificar esa publicación. ¿Me compartes el nombre exacto o el enlace que estás revisando?",
        )
    if re.search(r"\b(?:no quiero eso|eso no|no me sirve|no es eso)\b", t):
        return (
            r,
            "¿Qué te gustaría cambiar de la opción anterior, el uso, el tamaño u otra característica?",
        )
    if group == "ecografía" and re.search(r"competencia|mejor|compar|ventaja", t):
        ficha = [p for p in rows if "vave" in p["words"] and p["web"]]
        if ficha:
            return r, listado(
                ficha[:1],
                comparar=True,
                intro="No tengo una comparación verificada con la otra marca. Esta es la información de nuestra ficha.",
            ) + "\n¿Qué atributo te interesa comparar?"
    if item and re.search(
        r"\b(?:especificaciones|caracteristicas|medidas|ficha tecnica)\b", t
    ):
        specs = str(item.get("especificaciones_tecnicas") or "").strip()
        if specs and not re.search(
            r"[$@]|precio|stock|disponib|https?|\bclp\b|pesos", normalizar(specs)
        ):
            return r, item["nombre"] + "\n" + specs[:850]
        return (
            r,
            "No encuentro especificaciones confirmadas para ese modelo. ¿Qué dato necesitas revisar?",
        )
    count = bool(re.search(COUNT, t))
    if (count or re.search(LIST, t)) and not quote:
        if not group:
            return r, "¿De qué categoría quieres conocer los modelos?"
        s["opciones"] = [p["id"] for p in por_modelo(rows)]
        answer = listado(rows, total=True)
        if len(s["historial"]) and answer == s["historial"][-1]["content"] and rows:
            answer = f"Son {len(rows)} fichas en la fuente consultada. ¿Quieres que compare alguna en particular?"
        return r, answer
    if re.search(COMPARE, t) and (before or rows):
        return r, listado(
            before or rows,
            comparar=True,
            intro="Estas son las diferencias que figuran en las fichas.",
        )
    if re.search(LINK, t) and not item:
        if group == "bandas elásticas":
            return (
                r,
                "Hay bandas con y sin látex. ¿Cuál buscas para enviarte la ficha correcta?",
            )
        return (
            r,
            "Para evitar enviarte un enlace equivocado, ¿qué modelo exacto buscas?",
        )
    if r["intencion"] == "licitacion":
        return (
            r,
            "Para preparar la consulta de Ventas, ¿cuál es la institución y el identificador o fecha de cierre de la licitación?",
        )
    if item and r["permite_tienda_online"] and not quote:
        return (
            r,
            f"Puedes comprar {item['nombre']} directamente en la tienda online.\n{shop}",
        )
    if item and re.search(LINK, t) and not quote:
        if s["perfil"] in PRO:
            s["oferta"] = True
            return (
                r,
                "Para una cotización profesional corresponde Ventas. ¿Quieres que preparemos los datos de la solicitud?",
            )
        if item["web"]:
            return (
                r,
                f"Esta es la ficha de {item['nombre']}. Para la compra puedo orientarte con Ventas.\n{item['web']}",
            )
        s["oferta"] = True
        return (
            r,
            "No tengo un enlace directo confirmado para ese modelo. ¿Quieres preparar una consulta para Ventas?",
        )
    if re.search(SUGGEST, t) and (group or before) and not quote:
        choices = por_modelo([p for p in (rows or before) if p["web"] or p["shop"]])
        if not choices:
            return (
                r,
                "No tengo fichas con enlaces para recomendarte un modelo con seguridad. ¿Qué características necesitas?",
            )
        if group == "trotadoras" and re.search(
            r"kine|rehabilita|consulta",
            normalizar(
                " ".join(m["content"] for m in s["historial"] if m["role"] == "user")
                + " "
                + t
            ),
        ):
            choices.sort(
                key=lambda p: (
                    not re.search(
                        "medic|marcha", normalizar(str(p.get("descripcion", "")))
                    )
                )
            )
        s["opciones"] = [p["id"] for p in choices[:3]]
        intro = (
            "Ventas debe confirmar las condiciones para instituciones. Estas son algunas opciones."
            if re.search(PRICE, t)
            else "Estas opciones del catálogo pueden servir para comparar."
        )
        answer = listado(choices[:3], comparar=True, intro=intro)
        if group == "ondas de choque":
            answer += "\n¿Buscas un equipo radial, focal o necesitas comparar ambas modalidades?"
        elif group == "trotadoras":
            answer += "\n¿La usarás para marcha asistida o entrenamiento?"
        return r, answer
    if group == "recuperación deportiva" and re.search(r"futbol|deportista|atleta", t):
        return (
            r,
            "Para el área de recuperación, ¿cuántos deportistas quieren atender al mismo tiempo y qué espacio tienen disponible?",
        )
    if (
        group == "neurorehabilitación"
        and not s.get("proyecto")
        and "proyecto" not in t
        and not quote
    ):
        s["proyecto"] = True
        return (
            r,
            "¿En qué etapa está el proyecto y qué funciones quieren trabajar, por ejemplo movilidad de brazos, marcha o equilibrio?",
        )
    if group == "trotadoras" and re.search(r"consulta de kine|para mi consulta", t):
        return (
            r,
            "Para una consulta de kinesiología, ¿necesitas apoyo para la marcha o buscas entrenamiento cardiovascular?",
        )
    if s.get("cotizando"):
        prefix = (
            "Gracias por confirmar tu WhatsApp. "
            if re.search(r"\b(?:al numero|este numero|por whatsapp)\b", t)
            and s["campos"].get("whatsapp_confirmado")
            else ""
        )
        if quote:
            prefix = "Puedo preparar los datos para Ventas. "
            if item:
                qty = re.search(r"\b(\d{1,3})\s+(?:unidades? (?:de )?)?\w+", t)
                prefix = (
                    f"Para la cotización de {item['nombre']}"
                    + (f" ({qty[1]} unidades)" if qty else "")
                    + ", necesito algunos datos. "
                )
        if "ciudad" in s["campos"] and "es en " in t:
            prefix = "Gracias, tengo la ciudad del proyecto. "
        if consulta_manual:
            prefix += "Dejé anotada tu consulta para que Ventas confirme si se incluyen las instrucciones de uso. "
        return r, prefix + pregunta_venta(s, missing)
    if group == "trotadoras" and not item and re.search(r"\b(?:modelo|mercury)\b", t):
        return (
            r,
            "No puedo identificar ese modelo con certeza en el catálogo. ¿Quieres ver las fichas de trotadoras que puedo consultar?",
        )
    if item and not re.search(r"competencia|mejor que|vs\b", t):
        s["opciones"] = [item["id"]]
        return r, listado(
            [item], comparar=True, intro="Encontré esta ficha."
        ) + "\n¿Buscas más detalles o quieres cotizar?"
    return r, None
