"""Fichas de la KB actual. No confundir una ficha con disponibilidad o publicación en vivo."""

import re
from pathlib import Path
from urllib.parse import urlsplit

from lead_router import normalizar

TEMAS = {
    "trotadoras": (
        r"trotadoras?|cintas? de (?:correr|marcha)|treadmills?|pluto med|quasar|pulsar 3p",
        r"trotadora|cinta de (?:correr|marcha)|treadmill",
    ),
    "ondas de choque": (
        r"ondas? de choque|masterpuls|duolith",
        r"ondas? de choque|masterpuls|duolith",
    ),
    "bandas elásticas": (r"bandas? elasticas?|sup[ -]?r band", r"banda elastica"),
    "rodillos": (r"rodillos?|foam rollers?", r"rodillo|foam roller"),
    "muñeca": (
        r"muneca|munequeras?|exoform",
        r"munequera|ortesis de muneca|ferula de muneca|exoform",
    ),
    "rodilla": (r"rodill(?:as?|eras?)", r"rodill(?:a|era)"),
    "tobillo y pie": (
        r"pie (?:caido|equino)|otp|tobilleras?|foot[ -]?up",
        r"pie (?:caido|equino)|tobillera|foot[ -]?up|elevadora de pie",
    ),
    "MOTOmed": (r"motomed", r"motomed"),
    "recuperación deportiva": (
        r"recuperacion (?:deportiva|muscular)|recuperacion de deportistas",
        r"botas de compresion|pistola de masaje|foam roller|presoterapia",
    ),
    "neurorehabilitación": (
        r"neurorehabilitacion|rehabilitacion neuro(?:nal|logica)",
        r"smart glove|saeboglove|motomed loop|smart board|smart balance",
    ),
    "mano": (
        r"saebo(?:glove)?|neofect|rehabilitacion de (?:la )?mano|mano (?:post|tras)|acv",
        r"saeboglove|smart glove|rehabilitacion de mano|ortesis de mano",
    ),
    "transferencia": (
        r"traslad(?:ar|o)|transferencia de pacientes|mover a (?:mi|su)|gruas?",
        r"grua|arnes|tecle|transferencia de pacientes",
    ),
    "fisiología": (
        r"fisiologia|ergoespirometria|cpet|vo2",
        r"ergoespiro|ergometro|metalyzer|cpet",
    ),
    "ecografía": (r"vave|ecografos?", r"ecografo|ultrasonido portatil|vave"),
    "cervical": (r"collar(?:in)? cervical|miami j", r"collar|cervical|miami j"),
    "bastones": (r"bastones|baston", r"baston"),
    "plantillas": (r"plantillas?", r"plantilla"),
    "sillas de ruedas": (r"sillas? de ruedas", r"silla de ruedas"),
}
COUNT = r"\b(?:cuantos?|cuantas?)\b(?! (?:cuesta|sale|vale|tiempo|demora|se demora|es el precio))"
LIST = r"\b(?:cuales|listar|listado|enumerar|nombral[oa]s|todos los modelos|todas las opciones)\b"
LINK = (
    r"\b(?:link|enlace|url|comprarl[oa]|comprar (?:directo|online)|comprar en linea)\b"
)
MISSING = r"\bno (?:me )?(?:sale|aparece|figura|esta en la web|lo encuentro|la encuentro|encuentro en)\b"
COMPARE = r"\b(?:diferencia\w*|compar\w*|todas|todos|ambos|ambas|las dos|los dos)\b"
SUGGEST = r"\b(?:recomiend\w*|alternativas?|opciones?|cual me sirve|que productos|que equipos|que tienen|que me sugieres)\b"


def clean(t):
    return " ".join(re.findall(r"[a-z0-9]+", normalizar(str(t or ""))))


def tema(texto):
    for name, (pattern, _) in TEMAS.items():
        if re.search(r"\b(?:" + pattern + r")\b", texto):
            return name
    return ""


def url_ficha(raw, tienda=False):
    if not isinstance(raw, str) or re.search(r"[\s\\<>\[\]]", raw):
        return ""
    try:
        url = urlsplit(raw)
    except ValueError:
        return ""
    hosts = {"drchoice.cl", "doctorchoice.cl", "www.drchoice.cl", "www.doctorchoice.cl"}
    if tienda:
        hosts = {"tienda.drchoice.cl", "tienda.doctorchoice.cl"}
    if (
        url.scheme == "https"
        and url.netloc.lower() in hosts
        and re.fullmatch(r"/(?:producto|productos|product)/[^/]+/?", url.path)
    ):
        return raw.split("#")[0].split("?")[0]
    return ""


def key(p):
    return clean(p.get("nombre"))


def tokens(t):
    return {
        w
        for w in clean(t).split()
        if len(w) > 2
        and w
        not in "una las los web que para con del mas sus tiene tengo este esta necesito quiero como cual cuanto producto productos busco equipo equipos donde quiero tienen comprar por uso link precio modelo modelos opciones pueden ver son tienen tambien entre todos todas cotizar solo hay sirve soporte gracias hola marca tras consulta".split()
    }


def completar_enlaces(productos, carpeta):
    """Recupera solo enlaces de tienda que Excel guarda detrás de un título."""
    pendientes = {}
    for i, p in enumerate(productos):
        archivo = p.get("_archivo")
        if (
            p.get("_fuente") == "excel"
            and clean(p.get("canal_tienda_online")) == "si"
            and not p.get("url_tienda_online")
            and p.get("titulo_tienda_online")
            and type(p.get("_fila_excel")) is int
            and isinstance(archivo, str)
            and Path(archivo).name == archivo
            and archivo.lower().endswith(".xlsx")
        ):
            pendientes.setdefault(archivo, []).append(i)
    salida = list(productos)
    for archivo, indices in pendientes.items():
        libro = None
        try:
            from openpyxl import load_workbook

            ruta = Path(carpeta) / archivo
            if not ruta.is_file() or ruta.is_symlink():
                continue
            libro = load_workbook(ruta, data_only=True, keep_links=False)
            hoja = libro.active
            for fila in hoja.iter_rows(max_row=min(hoja.max_row, 12)):
                columnas = {clean(c.value): c.column for c in fila if c.value}
                if {
                    "nombre",
                    "url tol",
                    "url web",
                    "se puede comprar en tienda online",
                } <= columnas.keys():
                    break
            else:
                continue
            for i in indices:
                p = productos[i]
                n = p["_fila_excel"]
                if not 0 < n <= hoja.max_row:
                    continue
                celda = hoja.cell(n, columnas["url tol"])
                if (
                    not celda.hyperlink
                    or clean(hoja.cell(n, columnas["nombre"]).value) != key(p)
                    or clean(
                        hoja.cell(
                            n, columnas["se puede comprar en tienda online"]
                        ).value
                    )
                    != "si"
                    or clean(celda.value) != clean(p["titulo_tienda_online"])
                    or not url_ficha(p.get("url_web"))
                    or url_ficha(hoja.cell(n, columnas["url web"]).value)
                    != url_ficha(p["url_web"])
                ):
                    continue
                destino = url_ficha(celda.hyperlink.target, tienda=True)
                if destino:
                    salida[i] = dict(p, url_tienda_online=destino)
        except Exception as exc:
            # Una planilla dañada no debe dejar a José fuera de servicio.
            print("Enlace de tienda sin verificar", type(exc).__name__)
        finally:
            if libro is not None:
                libro.close()
    return salida


class Catalogo:
    def __init__(self, productos):
        self.rows = {}
        self.by_url = {}
        self.by_word = {}
        for raw in productos:
            if (
                not key(raw)
                or clean(raw.get("estado")) in {"inactivo", "descontinuado", "retirado"}
                or raw.get("activo") is False
            ):
                continue
            web = url_ficha(raw.get("url_web"))
            shop = url_ficha(raw.get("url_tienda_online"), True)
            if clean(raw.get("canal_tienda_online")) in {
                "no",
                "false",
                "0",
                "se arrienda",
            }:
                shop = ""
            ident = self.by_url.get(web.rstrip("/"), key(raw))
            if web:
                self.by_url[web.rstrip("/")] = ident
            if not isinstance(raw.get("nombre"), str) or re.search(
                r"[$@]|https?://|\bstock\b|\bCLP\b", raw["nombre"], re.I
            ):
                continue
            item = dict(raw, web=web, shop=shop, id=ident)
            prev = self.rows.get(ident)
            if prev:
                if prev["shop"] and shop and prev["shop"] != shop:
                    item["shop"] = ""
                    item["conflicto"] = True
                elif prev.get("conflicto"):
                    item.update(shop="", conflicto=True)
                else:
                    item["shop"] = shop or prev["shop"]
                item["web"] = web or prev["web"]
            self.rows[ident] = item
        for ident, p in self.rows.items():
            p["words"] = tokens(ident + " " + str(p.get("marca") or ""))
            for word in p["words"]:
                self.by_word.setdefault(word, set()).add(ident)

    def grupo(self, nombre):
        if nombre not in TEMAS:
            return []
        grupo = [p for p in self.rows.values() if re.search(TEMAS[nombre][1], p["id"])]
        # La base también contiene fichas históricas con variantes del mismo modelo.
        # Evitar mezclar fuentes al contar, comparar o resolver una referencia.
        tabulares = [p for p in grupo if p.get("_fuente") == "excel"]
        return tabulares or grupo

    def match(self, text, group=""):
        words = tokens(text)
        candidates = self.grupo(group) if group else list(self.rows.values())
        if group == "bandas elásticas" and re.search(
            r"\b(?:con|sin) latex\b", clean(text)
        ):
            variant = re.search(r"\b(?:con|sin) latex\b", clean(text))[0]
            candidates = [p for p in candidates if variant in p["id"]]
            if len(candidates) == 1:
                return candidates[0]
        if group == "rodillos" and "blackroll" in words:
            candidates = [p for p in candidates if "blackroll" in p["words"]]
        # Un término específico, no el primer resultado semántico ni la primera tienda.
        exact = [
            p for p in candidates if " " + p["id"] + " " in " " + clean(text) + " "
        ]
        if exact:
            return max(exact, key=lambda p: len(p["id"])) if len(exact) == 1 else None
        hits = [(len(p["words"] & words), p) for p in candidates if p["words"] & words]
        if not hits:
            return None
        top = max(n for n, _ in hits)
        winners = [p for n, p in hits if n == top]
        if len(winners) != 1:
            return None
        p = winners[0]
        unique = [
            w
            for w in words & p["words"]
            if len(self.by_word[w]) == 1 and w in p["id"].split()
        ]
        if group == "rodillos" and "blackroll" in words and len(candidates) == 1:
            return p
        generic = {
            "muneca",
            "rodilla",
            "tobillo",
            "pie",
            "guante",
            "trotadora",
            "rodillo",
            "pesas",
            "recuperacion",
            "mano",
            "compresion",
            "rodillera",
            "cervical",
            "inmovilizar",
            "ejercitar",
            "terapia",
            "correr",
            "rehabilitacion",
            "entrenamiento",
            "ventas",
            "hospital",
            "falla",
            "salud",
            "centro",
            "compra",
            "movilidad",
            "talla",
            "ejercicio",
            "muscular",
            "botas",
            "onda",
            "ondas",
            "choque",
            "tobillera",
            "profesional",
            "clinica",
            "medico",
            "rodillos",
            "cinta",
            "deporte",
            "codo",
            "muñequera",
            "munequera",
            "ortesis",
        }
        unique = [w for w in unique if w not in generic and len(w) >= 4]
        if not unique and not (words & p["words"] - generic):
            return None
        # Una coincidencia de varias palabras como «MOTOmed Loop» se
        # evalúa dentro de su familia. Otras familias también usan «Loop».
        if unique or (
            top >= 2
            and any(
                w in p["id"].split()
                and sum(w in otro["words"] for otro in candidates) <= 3
                for w in (words & p["words"]) - generic
            )
        ):
            return p
        return None

    def seleccion(self, ids):
        return [self.rows[i] for i in ids if i in self.rows]


def por_modelo(rows):
    seen = set()
    result = []
    for p in rows:
        m = re.search(
            r"\b(masterpuls (?:one|ultra)|motomed loop|pluto med|quasar fitness|pulsar 3p)\b",
            p["id"],
        )
        ident = m[0] if m else p["id"]
        if ident not in seen:
            result.append(p)
            seen.add(ident)
    return result


def titulo_ficha(p):
    """Separa la marca para mostrarla, sin modificar el nombre ni el id del catálogo."""
    nombre = " ".join(p["nombre"].split())
    marca = " ".join(str(p.get("marca") or "").split())
    if (
        not marca
        or clean(marca) in {"n a", "sin marca", "sin dato", "no aplica"}
        or re.search(r"[$@]|https?://|stock|precio|…|\.{3}|\bCLP\b", marca, re.I)
    ):
        return nombre

    # «HUR» es una palabra en «Cardio HUR». «Saebo» forma parte de «SaeboGlove».
    patron = r"(?<!\w)" + re.escape(marca) + r"(?:[®™])?(?!\w)"
    coincidencia = re.search(patron, nombre, re.I)
    if not coincidencia:
        return f"{nombre} · {marca}"
    base = nombre[: coincidencia.start()].strip(" ,·:–—-")
    modelo = nombre[coincidencia.end() :].strip(" ,·:–—-")
    if not base:
        return f"{modelo} · {marca}" if modelo else nombre
    # No separar nombres comerciales compuestos, como «MOTOmed Loop».
    base = re.sub(r"\s+de$", "", base, flags=re.I)
    return (
        f"{base} · {nombre[coincidencia.start() :]}" if modelo else f"{base} · {marca}"
    )


def descripcion_breve(p):
    """Usa una frase completa y segura. Si no cabe, intenta el campo alternativo."""
    if "masterpuls one" in p["id"] and "radial" in clean(
        p.get("especificaciones_tecnicas")
    ):
        return "Equipo de ondas de choque radiales."

    for campo in ("descripcion", "aplicaciones_terapias"):
        raw = p.get(campo)
        if not isinstance(raw, str):
            continue
        texto = " ".join(raw.split())
        frase = re.split(r"(?<=[.!?])\s+", texto, maxsplit=1)[0]
        if not frase or re.search(
            r"[$@]|https?|stock|precio|disponib|el mejor|el mas|lider|mas avanzado|mas versatil|"
            r"transforma|innovador|vanguardia|#1|numero uno|\bclp\b|\bpesos\b|…|\.{3}",
            normalizar(frase),
        ):
            continue

        # En algunas fichas la oración inicial repite nombre, serie y marca.
        nombre = p["nombre"].strip()
        if frase.casefold().startswith(nombre.casefold()):
            resto = frase[len(nombre) :]
            sujeto = re.fullmatch(
                r"(?: series)?(?: de [^,.;:]{1,40})? es un(?:a)? (.+)", resto, re.I
            )
            if sujeto:
                frase = sujeto[1][0].upper() + sujeto[1][1:]
        frase = re.sub(
            r" diseñad[ao] para satisfacer las exigencias de ",
            " para ",
            frase,
            flags=re.I,
        )
        if (
            len(frase) > 215
            or frase.endswith((",", ";", ":", "–", "—", "-"))
            or re.search(
                r"\b(para|por|con|de|del|y|o|que|un|una|en|la|el|los|las)$",
                clean(frase),
            )
        ):
            continue
        return frase if frase.endswith((".", "!", "?")) else frase + "."
    return ""


def listado(rows, total=False, comparar=False, intro=""):
    if not rows:
        return "No encuentro una ficha que lo confirme en nuestro catálogo. ¿Me compartes el nombre exacto o el enlace?"
    if total:
        n = len(rows)
        rows = por_modelo(rows)
        grupo = f"{n} fichas" if n != 1 else "1 ficha"
        intro = (
            f"Encontré {grupo} en nuestro catálogo. La cantidad en la web puede variar."
        )
        if n != len(rows):
            opciones = f"{len(rows)} opciones" if len(rows) != 1 else "1 opción"
            intro = f"Encontré {grupo} en nuestro catálogo. Agrupé las que repiten el mismo modelo en {opciones}."
    if not intro:
        opciones = "esta opción" if len(rows) == 1 else "estas opciones"
        intro = f"Encontré {opciones} en nuestro catálogo."

    # Si el detalle desborda el mensaje, conservar primero los nombres y las marcas.
    titulos = [f"{i}. {titulo_ficha(p)}" for i, p in enumerate(rows, 1)]
    limite = 1370
    if comparar:
        detalles = [
            f"{titulo} — {desc}" if (desc := descripcion_breve(p)) else titulo
            for titulo, p in zip(titulos, rows)
        ]
        completo = "\n".join([intro, *detalles])
        if len(completo) <= limite:
            return completo
    salida = "\n".join([intro, *titulos])
    if len(salida) <= limite:
        return salida
    aviso = "Hay más fichas. ¿Qué característica te interesa para acotar la lista?"
    lineas = [intro]
    for titulo in titulos:
        if len("\n".join([*lineas, titulo, aviso])) > limite:
            break
        lineas.append(titulo)
    return "\n".join([*lineas, aviso])
