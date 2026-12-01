"""
Selecciona los fragmentos para el dataset ("núcleo + selección") y los divide en
lotes de 10 en dataset/data/lotes/. Cada lote se convierte luego en
dataset/data/pares/lote_XXX.jsonl con los pares pregunta/respuesta.

Selección:
  - Todo el material del curso, CPSA-F, DDD, ATAM, AS1 y diapositivas (núcleo)
  - Microservicios .NET (ES) y Architecting Modern Web Apps completos
  - 150 fragmentos de AWS Well-Architected: los más conceptuales de cada décimo
    del libro (principios y pilares, no el detalle de servicios)
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build import build_chunks, BASE_DIR

LOTE = 10
AWS_POR_TRAMO = 15
CONCEPT = re.compile(
    r"design principle|trade-?off|pillar|best practice|definition|resilien|availability|"
    r"scalab|latency|recovery|security|cost|sustainab|operational excellence|reliability|"
    r"performance efficiency|well-architected", re.I)
SERVICE = re.compile(r"\bAmazon [A-Z]\w+|\bAWS [A-Z]\w+")
GRUPOS = {"Microservicios": 1, "Architecting": 2, "AWS": 3}  # 0 = núcleo


def grupo(c):
    return next((v for k, v in GRUPOS.items() if c["fuente"].startswith(k)), 0)


def main():
    chunks = build_chunks(BASE_DIR / "silver" / "data" / "silver_bloques.jsonl")
    aws = [c for c in chunks if grupo(c) == 3]
    score = lambda c: len(CONCEPT.findall(c["texto"])) - 1.5 * len(SERVICE.findall(c["texto"]))
    sel = []
    for i in range(10):
        tramo = aws[i * len(aws) // 10:(i + 1) * len(aws) // 10]
        sel += sorted(tramo, key=score, reverse=True)[:AWS_POR_TRAMO]
    elegidos = [c for c in chunks if grupo(c) != 3] + sel
    elegidos.sort(key=lambda c: (grupo(c), c["chunk_id"]))

    out = BASE_DIR / "dataset" / "data" / "lotes"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("lote_*.json"):
        f.unlink()
    for i in range(0, len(elegidos), LOTE):
        lote = [{k: c[k] for k in ("chunk_id", "fuente", "pagina")} | {"texto": c["texto"][:2600]}
                for c in elegidos[i:i + LOTE]]
        (out / f"lote_{i // LOTE:03d}.json").write_text(json.dumps(lote, ensure_ascii=False, indent=0))
    print(f"{len(elegidos)} fragmentos en {-(-len(elegidos) // LOTE)} lotes")
    for g, nombre in [(0, "núcleo"), (1, "microservicios"), (2, "web apps"), (3, "aws")]:
        idx = [i // LOTE for i, c in enumerate(elegidos) if grupo(c) == g]
        print(f"  {nombre:15s} lotes {min(idx):03d}-{max(idx):03d}")


if __name__ == "__main__":
    main()
