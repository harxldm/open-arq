"""
Medallion Pipeline — Arquitectura de Software

Orchestrates the layers in sequence:
  Bronze  →  raw extraction (PDF text + OCR images)
  Silver  →  cleaning, noise filter, dedup, categorization (JSONL)

Las salidas de Silver alimentan el dataset (dataset/) y el índice RAG (api/rag.py).

Usage:
    python pipeline.py
"""

import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))


def _banner(layer: str, description: str):
    width = 60
    print()
    print("=" * width)
    print(f"  {layer}")
    print(f"  {description}")
    print("=" * width)


def main():
    start = time.time()
    print("\n  MEDALLION PIPELINE — Arquitectura de Software")
    print(f"  Proyecto: {BASE_DIR}")

    # ── Bronze ──────────────────────────────────────────────────────────────
    _banner("BRONZE  —  Extracción cruda", "PDFs → texto por página  |  PNGs → OCR")
    from bronze.ingest import run as bronze_run
    bronze_run()

    # ── Silver ──────────────────────────────────────────────────────────────
    _banner("SILVER  —  Limpieza y categorización", "Normalización · Deduplicación · Clasificación")
    from silver.clean import run as silver_run
    silver_run()

    # ── Summary ─────────────────────────────────────────────────────────────
    elapsed = time.time() - start
    print()
    print("=" * 60)
    print("  PIPELINE COMPLETADO")
    print(f"  Tiempo total: {elapsed:.1f}s")
    print("  Siguiente paso: python api/rag.py --build  (reconstruye el índice RAG)")
    print("=" * 60)


if __name__ == "__main__":
    main()
