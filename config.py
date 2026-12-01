import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
# Carpeta con el material original (PDF e imágenes). No se sube al repositorio.
SOURCE_DIR = Path(os.getenv("FUENTES_DIR", Path.home() / "Downloads"))

# Carpeta con los libros de arquitectura: se procesan TODOS los PDFs que contenga.
BOOKS_DIR = SOURCE_DIR / "Arquitectura"

BRONZE_DATA  = BASE_DIR / "bronze"  / "data"
SILVER_DATA  = BASE_DIR / "silver"  / "data"
DATASET_DATA = BASE_DIR / "dataset" / "data"

# Material original del curso (en SOURCE_DIR)
SOURCE_PDFS = [
    "Atributos_Calidad_Escenarios_Utility_Tree.pdf",
    "Concepto_Arquitectura_y_Rol_Arquitecto.pdf",
    "Estilos_Patrones_Diseno_Arquitectonico-1.pdf",
    "Estilos_Patrones_Diseno_Arquitectonico-2.pdf",
]

SOURCE_IMAGES = [f"Resumen Utility Tree-{i}.png" for i in range(2, 11)]


def all_pdf_paths() -> list:
    """PDFs del curso + todos los PDFs de la carpeta de libros."""
    paths = [SOURCE_DIR / name for name in SOURCE_PDFS]
    if BOOKS_DIR.exists():
        paths += sorted(BOOKS_DIR.glob("*.pdf"))
    return paths
