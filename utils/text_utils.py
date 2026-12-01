import re
import hashlib
import unicodedata


_DOUBLED = re.compile(r"\b(?:(\S)\1){2,}\S*")
_DOUBLED_SINGLE = re.compile(r"(?<=\s)(oo|yy|aa|ee|uu)(?=\s)")


def _undouble(m: "re.Match") -> str:
    w = m.group(0)
    # "LLooss" → "Los": solo si TODAS las letras vienen en pares (texto en negrita mal extraído)
    if len(w) % 2 == 0 and all(w[i] == w[i + 1] for i in range(0, len(w), 2)):
        return w[::2]
    return w


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _DOUBLED.sub(_undouble, text)
    text = _DOUBLED_SINGLE.sub(lambda m: m.group(1)[0], text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Remove lines that are only page numbers
    text = re.sub(r"(?m)^\s*\d{1,3}\s*$", "", text)
    return text.strip()


def hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def split_into_blocks(text: str, min_length: int = 40) -> list:
    paragraphs = re.split(r"\n{2,}", text)
    return [p.strip() for p in paragraphs if len(p.strip()) >= min_length]


CATEGORY_KEYWORDS = {
    "atributo": [
        "disponibilidad", "rendimiento", "seguridad", "mantenibilidad",
        "modificabilidad", "interoperabilidad", "iso 25010", "iso/iec",
        "característica de calidad", "atributo de calidad", "confiabilidad",
        "flexibilidad", "funcionalidad", "usabilidad", "desempeño",
        "reliability", "performance", "maintainability", "escalabilidad",
        "testeabilidad", "reusabilidad", "eficiencia de desempeño",
        "idoneidad funcional", "seguridad operativa",
    ],
    "escenario": [
        "estímulo", "estimulo", "fuente del estímulo", "fuente del estimulo",
        "artefacto", "entorno", "medida de respuesta", "medida",
        "escenario", "utility tree", "árbol de utilidad",
        "importancia", "dificultad", "h, m, l",
    ],
    "decision": [
        "decisión arquitectónica", "decision arquitectonica",
        "alternativa", "consecuencia", "adr-", "razón", "razon",
        "elección", "eleccion", "se decidió", "se decide",
        "alternativas consideradas", "decisiones",
    ],
    "principio": [
        "principio de diseño", "principio de diseno",
        "principio", "regla permanente", "guía permanente",
        "guia permanente", "convención", "lineamiento",
        "principios", "design principle",
    ],
    "patron_estilo": [
        "patrón", "patron", "estilo arquitectónico", "estilo arquitectonico",
        "capas", "microservicio", "mvc", "monolito", "cliente-servidor",
        "pipe", "filtro", "despliegue", "colaboración", "dependencia",
        "layered", "microservices", "monolith", "deployment",
        "hexagonal", "event-driven", "cqrs", "pub-sub",
        "problema", "contexto", "solución", "consecuencias",
    ],
}


def categorize_block(text: str) -> str:
    text_lower = text.lower()
    scores = {cat: 0 for cat in CATEGORY_KEYWORDS}
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in text_lower:
                scores[cat] += 1
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "general"


def extract_labeled_field(text: str, labels: list, next_labels: list = None) -> str:
    """Extract the value after a label pattern like 'Label: value' or 'Label\nvalue'."""
    text_lower = text.lower()
    for label in labels:
        # Try "Label: value" on same line
        pattern = rf"(?i){re.escape(label)}\s*[:\-–]\s*(.+?)(?=\n|$)"
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            if val:
                return val
        # Try "Label\nvalue" (label on its own line, value on next)
        pattern2 = rf"(?i){re.escape(label)}\s*\n\s*(.+?)(?=\n|$)"
        m2 = re.search(pattern2, text, re.IGNORECASE)
        if m2:
            val = m2.group(1).strip()
            if val:
                return val
    return ""


# ── Filtros de ruido y detección de idioma (para libros completos) ────────────

_CODE_HINTS = re.compile(
    r"(public |private |protected |class \w+|namespace |using System|var \w+ =|"
    r"=>|\breturn\b.*;|\bawait\b|services\.Add|app\.Use|docker-compose|apiVersion:|"
    r"<\w+[^>]*>|\{\s*$|^\s*\}|;\s*$)",
    re.MULTILINE,
)
_TOC_LINE = re.compile(r"(\.{4,}|…{2,})\s*\d+\s*$|^\s*\S.{0,80}\s\d{1,3}\s*$", re.MULTILINE)
_LEGAL = re.compile(
    r"(all rights reserved|todos los derechos reservados|isbn|copyright ©|©\s*\d{4}|"
    r"this document is provided|without warranty|trademarks? of|marcas comerciales)",
    re.IGNORECASE,
)

_ES_WORDS = {"de", "la", "que", "el", "en", "los", "las", "una", "por", "con", "para",
             "del", "se", "es", "como", "más", "sus", "pero", "también", "puede"}
_EN_WORDS = {"the", "of", "and", "to", "in", "is", "that", "for", "with", "as", "are",
             "this", "be", "by", "on", "or", "can", "it", "an", "which"}


def detect_language(text: str) -> str:
    words = re.findall(r"[a-záéíóúñ]+", text.lower())
    es = sum(w in _ES_WORDS for w in words)
    en = sum(w in _EN_WORDS for w in words)
    if es == en == 0:
        return "otro"
    return "es" if es >= en else "en"


def noise_reason(text: str) -> str:
    """Devuelve el motivo si el bloque es ruido (código, índice, legal…), o '' si es útil."""
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return "vacio"
    letters = sum(c.isalpha() for c in text)
    if letters / max(len(text), 1) < 0.55:
        return "pocas_letras"
    if len(_CODE_HINTS.findall(text)) >= max(2, len(lines) * 0.3):
        return "codigo"
    if len(_TOC_LINE.findall(text)) >= max(3, len(lines) * 0.5):
        return "indice"
    if _LEGAL.search(text) and len(text) < 1500:
        return "legal"
    if "lorem ipsum" in text.lower():
        return "plantilla"
    if len(re.findall(r"https?://", text)) >= 3:
        return "enlaces"
    if len(text.split()) < 12:
        return "muy_corto"
    return ""


_CODE_LINE = re.compile(
    r"^\s*(public |private |protected |internal |static |class \w+|namespace |using [\w.]+;|"
    r"var \w+ ?=|return\b|await\b|services\.|app\.|builder\.|import |from \w+ import|"
    r"[{}\[\]();]+\s*$|//|/\*|\*/|<\/?\w+[^>]*>|\$ |> )"
    r"|[;{]\s*$|=>|\w+\(\)\s*[;{]?\s*$",
)
_URL_LINE = re.compile(r"^\s*(\S+\s+)?https?://\S+\s*$|^\s*https?://")


def strip_noise_lines(text: str) -> str:
    """Quita líneas de código, URLs y basura sin descartar el resto del texto del bloque."""
    kept = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            kept.append("")
            continue
        letters = sum(c.isalpha() for c in s)
        if _CODE_LINE.search(s) or _URL_LINE.search(s) or letters / len(s) < 0.5:
            continue
        kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
