"""
Bronze Layer — Raw ingestion.

Reads each source file and writes one JSON per file to bronze/data/.
No cleaning or transformation happens here — only raw extraction.

PDFs  → pdfplumber (text per page)
PNGs  → pytesseract OCR (Spanish language pack)
"""

import json
import shutil
import sys
from pathlib import Path

import pdfplumber
from PIL import Image
import pytesseract

# Ruta de tesseract: la del sistema (Docker/Linux) o la de Homebrew en macOS
pytesseract.pytesseract.tesseract_cmd = shutil.which("tesseract") or "/opt/homebrew/bin/tesseract"

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import SOURCE_DIR, BRONZE_DATA, SOURCE_IMAGES, all_pdf_paths


def _extract_pdf(filepath: Path) -> dict:
    pages = []
    with pdfplumber.open(filepath) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            # Also try to extract tables as text
            tables = page.extract_tables() or []
            table_text = ""
            for table in tables:
                for row in table:
                    if row:
                        table_text += " | ".join(str(c or "").strip() for c in row) + "\n"
            pages.append({
                "page_num": i,
                "text": text,
                "table_text": table_text,
            })
    return {"filename": filepath.name, "type": "pdf", "pages": pages}


def _extract_image(filepath: Path) -> dict:
    import subprocess
    # Call tesseract directly — avoids pytesseract's stdin/binary stderr bug on macOS
    result = subprocess.run(
        [pytesseract.pytesseract.tesseract_cmd, str(filepath), "stdout", "-l", "spa"],
        capture_output=True,
    )
    if result.returncode != 0:
        # Fallback: try without lang flag
        result = subprocess.run(
            [pytesseract.pytesseract.tesseract_cmd, str(filepath), "stdout"],
            capture_output=True,
        )
    text = result.stdout.decode("utf-8", errors="replace")
    return {
        "filename": filepath.name,
        "type": "image",
        "pages": [{"page_num": 1, "text": text, "table_text": ""}],
    }


def run():
    BRONZE_DATA.mkdir(parents=True, exist_ok=True)
    processed, skipped = 0, 0

    for path in all_pdf_paths():
        if not path.exists():
            print(f"  [WARN] No encontrado: {path}")
            skipped += 1
            continue
        out = BRONZE_DATA / (path.stem + ".json")
        # Caché: si el JSON ya existe y es más nuevo que el PDF, no se re-extrae
        if out.exists() and out.stat().st_mtime >= path.stat().st_mtime:
            print(f"  [Bronze] PDF  = {out.name}  (en caché)")
            processed += 1
            continue
        try:
            data = _extract_pdf(path)
        except Exception as exc:
            print(f"  [ERROR] {path.name}: {exc}")
            skipped += 1
            continue
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        total_chars = sum(len(p["text"]) + len(p["table_text"]) for p in data["pages"])
        print(f"  [Bronze] PDF  → {out.name}  ({len(data['pages'])} págs, {total_chars:,} chars)")
        processed += 1

    for name in SOURCE_IMAGES:
        path = SOURCE_DIR / name
        if not path.exists():
            print(f"  [WARN] No encontrado: {path}")
            skipped += 1
            continue
        data = _extract_image(path)
        safe_stem = path.stem.replace(" ", "_")
        out = BRONZE_DATA / (safe_stem + ".json")
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        total_chars = len(data["pages"][0]["text"])
        print(f"  [Bronze] IMG  → {out.name}  ({total_chars:,} chars)")
        processed += 1

    print(f"\n  Bronze: {processed} archivos procesados, {skipped} omitidos")
    return processed
