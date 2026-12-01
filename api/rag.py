"""
Recuperación (RAG) sobre el conocimiento propio, con SQLite FTS5 (BM25).

Índice: api/data/conocimiento.db, construido a partir de
  - silver/data/silver_bloques.jsonl    (fragmentos de los libros/cursos)
  - dataset/data/pares/lote_*.jsonl     (pares pregunta-respuesta curados, en español)

Construir / reconstruir:   python3 rag.py --build
Probar una búsqueda:       python3 rag.py "¿Qué es un ADR?"
"""

import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
DB_PATH = HERE / "data" / "conocimiento.db"
SILVER = ROOT / "silver" / "data" / "silver_bloques.jsonl"
PARES_DIR = ROOT / "dataset" / "data" / "pares"

MAX_CHARS_DOC = 1500  # recorte por fragmento al indexar

STOPWORDS = set("""
a al algo algun alguna algunas alguno algunos ante antes como con contra cual cuales cuando de del
desde donde dos el ella ellas ellos en entre era es esa esas ese eso esos esta estas este esto estos
fue fueron ha han hay hace hacer la las le les lo los mas me mi mis mucho muy no nos o otra otro para
pero poco por porque que quien se sea segun ser si sin sobre son su sus tambien tan te tiene tienen
todo todos tu un una unas uno unos y ya cómo qué cuál cuáles cuándo dónde quién por qué explica
explicame dime diferencia diferencias entre puedo debo sirve significa ejemplo ejemplos
puede pueden podria seria ser estar esta estan tambien tiene tienen hay cosa algo vale entonces
mejor bien otro otra otros otras aqui alla eso esto asi
the of and to in is are for on with what how why which
""".split())


def _connect():
    return sqlite3.connect(DB_PATH)


def build_index() -> int:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = _connect()
    conn.execute(
        "CREATE VIRTUAL TABLE docs USING fts5("
        " titulo, texto, fuente UNINDEXED, pagina UNINDEXED, tipo UNINDEXED,"
        " tokenize='unicode61 remove_diacritics 2')"
    )
    n = 0
    if SILVER.exists():
        with open(SILVER, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                texto = (r.get("texto_limpio") or "").strip()
                if len(texto) < 200:
                    continue
                conn.execute(
                    "INSERT INTO docs VALUES (?,?,?,?,?)",
                    ("", texto[:MAX_CHARS_DOC], r.get("fuente", ""), r.get("pagina"), "fragmento"),
                )
                n += 1
    for lote in sorted(PARES_DIR.glob("lote_*.jsonl")):
        with open(lote, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                for p in r.get("pares", []):
                    conn.execute(
                        "INSERT INTO docs VALUES (?,?,?,?,?)",
                        (p["pregunta"], p["respuesta"], r.get("fuente", ""), r.get("pagina"), "par"),
                    )
                    n += 1
    conn.commit()
    conn.close()
    return n


def _sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _terminos(pregunta: str) -> list[str]:
    palabras = re.findall(r"\w+", pregunta.lower())
    terminos = [w for w in palabras if len(w) > 2 and _sin_tildes(w) not in STOPWORDS]
    # siglas cortas importantes (ADR, DDD, SOA, API...)
    terminos += [w for w in re.findall(r"\b[A-Z]{2,5}\b", pregunta) if w.lower() not in terminos]
    return list(dict.fromkeys(t.lower() for t in terminos))


def _query(pregunta: str) -> str:
    return " OR ".join(f'"{t}"' for t in _terminos(pregunta))


def buscar(pregunta: str, k: int = 3, max_chars: int = 1500, tema: str = "") -> list[dict]:
    """Devuelve hasta k documentos relevantes, recortando el total a max_chars.
    tema: texto de la conversación previa (p. ej. la pregunta anterior). Primero se buscan
    documentos que traten a la vez la pregunta actual Y el tema; luego se completa con el resto."""
    q = _query(pregunta)
    if not DB_PATH.exists():
        return []
    q_tema = _query(tema) if tema else ""
    consultas = []
    if q and q_tema:
        consultas.append(f"({q}) AND ({q_tema})")
    if q or q_tema:
        consultas.append(" OR ".join(x for x in (q, q_tema) if x))
    conn = _connect()
    rows, vistos = [], set()
    for consulta in consultas:
        # Ponderamos más el título (las preguntas curadas) que el cuerpo.
        for row in conn.execute(
            "SELECT rowid, titulo, texto, fuente, pagina, tipo FROM docs WHERE docs MATCH ?"
            " ORDER BY bm25(docs, 3.0, 1.0) LIMIT ?",
            (consulta, k),
        ):
            if row[0] not in vistos and len(rows) < k:
                vistos.add(row[0])
                rows.append(row[1:])
    conn.close()
    out, usados = [], 0
    for titulo, texto, fuente, pagina, tipo in rows:
        cuerpo = f"P: {titulo}\nR: {texto}" if tipo == "par" else texto
        resto = max_chars - usados
        if resto < 200:
            break
        cuerpo = cuerpo[:resto]
        usados += len(cuerpo)
        out.append({"texto": cuerpo, "fuente": fuente, "pagina": pagina, "tipo": tipo})
    return out



def resumen_indice() -> dict:
    """Cuántos documentos hay en el índice, por tipo (para el health check)."""
    conn = _connect()
    filas = conn.execute("SELECT tipo, COUNT(*) FROM docs GROUP BY tipo").fetchall()
    conn.close()
    return {tipo: n for tipo, n in filas}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--build":
        print(f"Indexados {build_index()} documentos en {DB_PATH}")
    else:
        pregunta = " ".join(sys.argv[1:]) or "¿Qué es un ADR?"
        for d in buscar(pregunta):
            print(f"--- [{d['tipo']}] {d['fuente']} p.{d['pagina']}\n{d['texto'][:400]}\n")
