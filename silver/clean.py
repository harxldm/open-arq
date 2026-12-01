"""
Silver Layer — Cleaning, normalization and categorization.

Reads all JSON files from bronze/data/, applies text cleaning,
splits into logical blocks, deduplicates by content hash, and
assigns a semantic category to each block.

Output: silver/data/silver_bloques.jsonl  (una línea JSON por bloque)
Campos: id_bloque | fuente | tipo_fuente | pagina | texto_limpio | categoria | idioma | hash_texto

Los bloques de ruido (código, índices, avisos legales, enlaces) se descartan.
"""

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import BRONZE_DATA, SILVER_DATA
from utils.text_utils import (
    clean_text, hash_text, split_into_blocks, categorize_block,
    detect_language, noise_reason, strip_noise_lines,
)


def _process_page(page: dict) -> list:
    """Return cleaned text blocks from a single page dict."""
    combined = page.get("text", "") + "\n\n" + page.get("table_text", "")
    # Primero se quitan líneas de código/URLs; así una página con algo de código
    # conserva su texto explicativo en vez de descartarse completa.
    return split_into_blocks(strip_noise_lines(clean_text(combined)))


def run() -> pd.DataFrame:
    SILVER_DATA.mkdir(parents=True, exist_ok=True)
    rows = []
    block_id = 1
    seen_hashes: set = set()
    discarded: dict = {}

    for json_file in sorted(BRONZE_DATA.glob("*.json")):
        data = json.loads(json_file.read_text(encoding="utf-8"))
        filename = data["filename"]
        file_type = data["type"]

        for page in data["pages"]:
            page_num = page["page_num"]
            for block in _process_page(page):
                h = hash_text(block)
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                reason = noise_reason(block)
                if reason:
                    discarded[reason] = discarded.get(reason, 0) + 1
                    continue
                rows.append({
                    "id_bloque": block_id,
                    "fuente": filename,
                    "tipo_fuente": file_type,
                    "pagina": page_num,
                    "texto_limpio": block,
                    "categoria": categorize_block(block),
                    "idioma": detect_language(block),
                    "hash_texto": h,
                })
                block_id += 1

    df = pd.DataFrame(rows)
    out = SILVER_DATA / "silver_bloques.jsonl"
    df.to_json(out, orient="records", lines=True, force_ascii=False)
    old_csv = SILVER_DATA / "silver_bloques.csv"
    if old_csv.exists():
        old_csv.unlink()  # formato anterior, reemplazado por JSONL
    print(f"  [Silver] {len(df)} bloques útiles → {out}")
    print(f"  [Silver] Descartados por ruido: {sum(discarded.values())}  {discarded}")

    if not df.empty:
        print(f"    idiomas: {df['idioma'].value_counts().to_dict()}")
        dist = df["categoria"].value_counts()
        for cat, count in dist.items():
            print(f"    {cat:20s}: {count}")

    return df
