"""Lee fichas locales sin consultar la web, iniciar FastAPI ni modificar archivos."""

import json
import sys
from pathlib import Path

from catalogo import Catalogo, completar_enlaces, por_modelo


def revisar(path):
    content = json.loads(Path(path).read_text(encoding="utf8"))
    rows = content if isinstance(content, list) else content["productos"]
    c = Catalogo(completar_enlaces(rows, Path(path).resolve().parent / "data"))
    print("Fuente", path)
    print("Filas", len(rows), "| Fichas agrupadas", len(c.rows))
    print("Con URL de ficha", sum(bool(r["web"]) for r in c.rows.values()))
    print("Con URL de tienda", sum(bool(r["shop"]) for r in c.rows.values()))
    print(
        "Conflictos de enlace de compra",
        sum(bool(r.get("conflicto")) for r in c.rows.values()),
    )
    for group in ("trotadoras", "ondas de choque", "rodillos", "muñeca"):
        subset = c.grupo(group)
        print("\n", group, len(subset), "fichas,", len(por_modelo(subset)), "opciones")
        for p in subset:
            print(
                "  ",
                p["nombre"],
                "|",
                p["web"] or "sin URL web",
                "|",
                p["shop"] or "sin URL de compra",
            )
    print("\nEste diagnóstico no prueba vigencia ni disponibilidad.")
    if not any(r["web"] for r in c.rows.values()) or not c.grupo("trotadoras"):
        print(
            "Revisar la incorporación de las columnas web del Excel antes de validar con el cliente."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(
        revisar(sys.argv[1] if len(sys.argv) > 1 else "knowledge_base.json")
    )
