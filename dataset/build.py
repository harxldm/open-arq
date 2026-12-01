"""
Dataset Layer — Pares pregunta/respuesta para fine-tuning (formato chat JSONL).

1. build_chunks(): agrupa los bloques Silver consecutivos de una misma fuente en
   fragmentos de ~1.500–3.000 caracteres (lo usa prepare_lotes.py para elegir cuáles
   se convierten en pares).
2. Los pares se escribieron por lotes en dataset/data/pares/lote_XXX.jsonl
   (0 a 3 pares en español por fragmento, aunque el libro esté en inglés).
3. Este script valida, deduplica y separa train/eval POR FRAGMENTO (semilla 42),
   para que ninguna pregunta de evaluación salga de un texto visto en entrenamiento.

Salidas en dataset/data/:
  train.jsonl   {"messages": [system, user, assistant], "fuente": ..., "pagina": ...}
  eval.jsonl    ~5 % (mín. 100)

Uso:  python dataset/build.py
"""

import argparse
import json
import random
import re
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent

# El libro de microservicios está en ES y EN; se usa solo la versión en español.
EXCLUDE_SOURCES = {"NET-Microservices-Architecture-Containerized-EN.pdf"}

MIN_CHARS, MAX_CHARS = 1500, 3000
EVAL_RATIO, EVAL_MIN = 0.05, 100
SEED = 42

SYSTEM_PROMPT = (
    "Eres un experto en arquitectura de software. Respondes en español, de forma "
    "clara, precisa y estructurada, explicando conceptos, trade-offs y ejemplos."
)

BANNED = re.compile(r"(según el (texto|fragmento|documento|libro)|el fragmento|el autor)", re.I)


def build_chunks(silver_path: Path) -> list:
    rows = [json.loads(l) for l in silver_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    chunks, buf, cur_src, start_page = [], [], None, None

    def flush():
        text = "\n\n".join(buf).strip()
        if len(text) >= 400:  # fragmentos muy pequeños no dan buenas preguntas
            chunks.append({"fuente": cur_src, "pagina": start_page, "texto": text[:MAX_CHARS + 500]})

    for r in rows:
        if r["fuente"] in EXCLUDE_SOURCES or r["tipo_fuente"] == "image":
            continue
        if r["fuente"] != cur_src or sum(len(b) for b in buf) >= MIN_CHARS:
            if buf:
                flush()
            buf, cur_src, start_page = [], r["fuente"], r["pagina"]
        buf.append(r["texto_limpio"])
    if buf:
        flush()
    for i, c in enumerate(chunks):
        c["chunk_id"] = i
    return chunks


def valid_pair(p: dict) -> bool:
    q, a = p["pregunta"].strip(), p["respuesta"].strip()
    n = len(a.split())
    return 5 <= len(q.split()) <= 60 and 50 <= n <= 400 and not BANNED.search(q + " " + a)


def to_example(p: dict, chunk: dict) -> dict:
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": p["pregunta"].strip()},
            {"role": "assistant", "content": p["respuesta"].strip()},
        ],
        "fuente": chunk["fuente"],
        "pagina": chunk["pagina"],
        "chunk_id": chunk["chunk_id"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--silver", default=str(BASE_DIR / "silver" / "data" / "silver_bloques.jsonl"))
    ap.add_argument("--out", default=str(BASE_DIR / "dataset" / "data"))
    args = ap.parse_args()

    out_dir = Path(args.out)
    chunks = build_chunks(Path(args.silver))
    print(f"  [Dataset] {len(chunks)} fragmentos en Silver")

    # Pares por fragmento: dataset/data/pares/lote_XXX.jsonl  {"chunk_id", "fuente", "pagina", "pares"}
    done = {}
    for f in sorted((out_dir / "pares").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["chunk_id"]] = rec
    chunks = [c for c in chunks if c["chunk_id"] in done]
    print(f"  [Dataset] Fragmentos con pares: {len(done)}")

    # Construir ejemplos, deduplicar preguntas y separar train/eval por fragmento
    by_id = {c["chunk_id"]: c for c in chunks}
    seen_q, examples, rejected = set(), [], 0
    for cid, rec in sorted(done.items()):
        if cid not in by_id:
            continue
        for p in rec["pares"]:
            key = re.sub(r"\W+", " ", p["pregunta"].lower()).strip()
            if not valid_pair(p) or key in seen_q:
                rejected += 1
                continue
            seen_q.add(key)
            examples.append(to_example(p, by_id[cid]))

    chunk_ids = sorted({e["chunk_id"] for e in examples})
    random.Random(SEED).shuffle(chunk_ids)
    eval_ids, n_eval = set(), 0
    target = max(EVAL_MIN, int(len(examples) * EVAL_RATIO))
    per_chunk = {}
    for e in examples:
        per_chunk[e["chunk_id"]] = per_chunk.get(e["chunk_id"], 0) + 1
    for cid in chunk_ids:
        if n_eval >= target:
            break
        eval_ids.add(cid)
        n_eval += per_chunk[cid]

    train = [e for e in examples if e["chunk_id"] not in eval_ids]
    evals = [e for e in examples if e["chunk_id"] in eval_ids]
    random.Random(SEED).shuffle(train)
    for name, data in (("train.jsonl", train), ("eval.jsonl", evals)):
        with (out_dir / name).open("w", encoding="utf-8") as f:
            for e in data:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

    sources = {}
    for e in examples:
        sources[e["fuente"]] = sources.get(e["fuente"], 0) + 1
    print(f"\n  [Dataset] Pares válidos: {len(examples)}  (descartados: {rejected})")
    print(f"  [Dataset] train.jsonl: {len(train)}  |  eval.jsonl: {len(evals)}")
    for src, cnt in sorted(sources.items(), key=lambda x: -x[1]):
        print(f"    {cnt:5d}  {src}")


if __name__ == "__main__":
    main()
