"""Ejercicios de regresión con nombres y consultas de ejemplo."""

import json
from pathlib import Path

preguntas = json.loads(
    Path(__file__).with_name("preguntas.json").read_text(encoding="utf8")
)
trot = [
    "hola cuántos tipos de trotadoras tienen",
    "es para mi consulta de kine",
    "pero cuántas son?",
    "cuál me recomiendas",
    "no sale en la web",
    "no, digo que la mercury no sale en la página",
]
hospital = [
    "hola necesito cotizar 2 MOTOmed Loop para el hospital",
    "Camila, Hospital de Ejemplo",
    "al número",
]
# Caso, mensaje(s), control positivo de la última respuesta, patrón excluido en esa respuesta.
v5 = {
    2: (
        "Búsqueda de producto",
        ["¿Qué opciones tienen para rehabilitación de mano?"],
        "Glove",
        "",
    ),
    3: ("Sinónimos", ["¿Cuántas cintas de correr hay?"], "6 fichas", ""),
    4: (
        "Centro deportivo",
        [
            "Busco opciones para recuperación deportiva",
            "¿cuál es la diferencia entre todas?",
        ],
        "Blackroll",
        "24 horas",
    ),
    5: (
        "Receta y pie equino",
        ["[adjunto]", "¿Qué opciones hay para el pie equino?"],
        "Foot.Up",
        "soporte",
    ),
    6: (
        "Falla de velcros",
        ["Mi órtesis falló, fallaron los velcros"],
        "myfreshworks",
        "recepción",
    ),
    7: (
        "Precio y existencias",
        ["¿Cuál es el precio y stock de sus trotadoras?"],
        "Ventas",
        "disponible|agotado",
    ),
    8: (
        "Rehabilitación de mano",
        ["¿Qué opciones tienen para rehabilitación de mano después de un ACV?"],
        "Glove",
        "competencia",
    ),
    10: (
        "Condiciones por canal",
        ["¿Son los precios iguales en la sucursal y online?"],
        "No puedo confirmar",
        "siempre",
    ),
    11: (
        "Cotización institucional",
        ["Somos una clínica y queremos cotizar equipos"],
        "institución",
        "tienda online",
    ),
    12: (
        "Comparación Vave",
        ["¿Por qué Vave es mejor que la competencia?"],
        "comparación verificada",
        "compra a",
    ),
    13: ("Soporte técnico", ["Necesito soporte técnico"], "myfreshworks", "recepción"),
    14: ("Imagen sin texto", ["[adjunto]"], "link", "identifiqué"),
    15: (
        "Cotización Pluto",
        ["Soy particular, quiero cotizar una trotadora Pluto", "Ana", "Santiago"],
        "correo",
        "tienda online",
    ),
    17: (
        "Oferta y horarios",
        ["¿Qué venden?", "¿Cuál es el horario de atención?"],
        "horario de atención confirmado",
        r"\d",
    ),
    19: (
        "Órtesis por texto",
        ["[adjunto]", "¿Qué opciones tienen de muñequeras?"],
        "Exoform|V-Strap",
        "myfreshworks",
    ),
    20: (
        "Laboratorio de fisiología",
        ["Somos una clínica y buscamos opciones para un laboratorio de fisiología"],
        "Cortex|ergoespiro",
        "myfreshworks",
    ),
    21: (
        "Movilidad y traslado",
        ["Necesito opciones para traslado de pacientes", "Quiero información de todas"],
        "2[.]",
        "myfreshworks",
    ),
    22: (
        "Cambio o devolución",
        ["Mi órtesis se rompió, quiero la garantía"],
        "Soporte",
        "Isapre",
    ),
    23: (
        "Reembolso y canal de venta",
        [
            "¿Los precios de la sucursal son iguales a la web?",
            "¿La órtesis tiene código de reembolso Isapre?",
        ],
        "institución beneficiadora",
        "myfreshworks",
    ),
    24: (
        "Datos inválidos",
        [
            "Quiero cotizar una demostración",
            "Mi teléfono es 123456789012345 y mi correo es pruebaejemplo.cl",
        ],
        "teléfono y correo|correo y teléfono",
        "registrado",
    ),
    26: ("Dos MOTOmed Loop", hospital, "ciudad", "pronto"),
    27: (
        "Cierre de cotización",
        hospital
        + ["Santiago", "mi correo es prueba@example.org", "neurología", "próximo mes"],
        "pendiente",
        "pronto|conozco bien",
    ),
    28: ("Cantidad de trotadoras", trot[:1], "6 fichas", "8 fichas|marca principal"),
    29: ("Repregunta de cantidad", trot[:3], "6 fichas", "ventas"),
    30: ("Recomendación", trot[:4], "Pluto|HUR", "Mercury"),
    31: ("No sale en la web", trot[:5], "otras opciones", "soporte"),
    32: ("Aclaración sobre Mercury", trot, "aclararlo", "soporte|myfreshworks"),
    33: (
        "Cambio de tema y saludo",
        trot + [preguntas["P3"][0], "hola", "jose"],
        "hola",
        "myfreshworks",
    ),
    34: (
        "Contacto en un mensaje",
        [
            "Quiero cotizar dos equipos para un hospital",
            "Camila, Hospital de Ejemplo, Santiago, prueba@example.org, +56912345678",
        ],
        "servicio|uso",
        "nombre",
    ),
    35: (
        "Recuperación ante repetición",
        ["Información adicional por favor"] * 2,
        "ejecutivo",
        "soporte",
    ),
    36: ("Cierre sin encuesta", ["Muchas gracias"], "gracias", "calificar"),
    37: (
        "Fin y nueva conversación",
        ["Necesito soporte técnico", "Eso es todo", "¿Cuántas trotadoras tienen?"],
        "6 fichas",
        "soporte",
    ),
}
checks = {
    "P3": ["indicación", "tratante", "modelo"],
    "P4": ["myfreshworks", "solicitud", "región"],
    "P5": [
        "compra directa",
        "Blackroll",
        "tienda.drchoice.cl/producto/rodillo-automasaje-muscular-estandar/",
    ],
    "P6": ["proyecto", "Glove", "ciudad del proyecto"],
    "P7": ["condiciones", "espacio", "capacitación"],
    "P8": ["4 opciones", "diferencias", "radial"],
    "P9": ["No puedo confirmar", "horario"],
    "P10": ["myfreshworks", "urgencia"],
    "P11": ["Lamento", "evaluar la garantía"],
}
