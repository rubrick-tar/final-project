import re
import math
from datetime import date
from pathlib import Path

from sqlalchemy import case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LegalPassage

LEGAL_DIR = Path(__file__).resolve().parents[2] / "data" / "legal"
MAX_PART = 2000
HEADING = {
    "articles": re.compile(r"^Стаття (\d+(?:-\d+)?)\.\s*(.*)$"),
    "points": re.compile(r"^(\d+(?:-\d+)?)\.\s+(.*)$"),
}
STOP_WORDS = {
    "який", "яка", "яке", "які", "яких", "чого", "коли", "чому", "хто", "щоб", "або", "його", "вона", "вони",
    "може", "можна", "мене", "мені", "треба", "потрібно", "якщо", "також", "після", "перед", "через", "між",
}
SECTION = re.compile(r"^(Розділ [IVXLC]+)\.")
LIST_TITLE = "ПЕРЕЛІК"
MAX_WEIGHT = 4.0
WORDS = re.compile(r"[^\W_]{3,}", re.UNICODE)
DEFECT = ["недолі", "гаран"]
RELATED = {
    "повернути": ["обмін", "розірв"],
    "повернення": ["обмін", "розірв"],
    "гроші": ["розірв"],
    "кошти": ["розірв"],
    "зламався": DEFECT,
    "зламалася": DEFECT,
    "перестав": DEFECT,
    "перестала": DEFECT,
    "працює": DEFECT,
    "несправний": DEFECT,
    "несправність": DEFECT,
    "поломка": DEFECT,
    "брак": DEFECT,
    "дефект": DEFECT,
    "ремонт": ["недолі"],
    "чек": ["розрахун"],
    "онлайн": ["електр", "дистан"],
    "інтернет": ["електр", "дистан"],
}


def read_act(path: Path) -> tuple[dict, str]:
    head, _, body = path.read_text(encoding="utf-8").partition("\n\n")
    meta = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    return meta, body


def split_part(text: str) -> list[str]:
    parts, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) + 1 > MAX_PART:
            parts.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts


def parse_act(path: Path) -> list[dict]:
    meta, body = read_act(path)
    pattern = HEADING[meta["structure"]]
    label = "Стаття" if meta["structure"] == "articles" else "п."
    blocks, current, section = [], None, ""
    lines = body.split("\n")
    for index, line in enumerate(lines):
        found = SECTION.match(line)
        if found:
            section = f"{found.group(1)}, "
        match = pattern.match(line)
        if line == LIST_TITLE and meta["structure"] == "points" and index + 1 < len(lines):
            current = {"article": f"{section}Перелік", "heading": lines[index + 1][:255], "lines": [line]}
            blocks.append(current)
        elif match:
            current = {"article": f"{section}{label} {match.group(1)}", "heading": match.group(2)[:255] if meta["structure"] == "articles" else "", "lines": [line]}
            blocks.append(current)
        elif current is not None:
            current["lines"].append(line)
    rows = []
    for block in blocks:
        for index, text in enumerate(split_part("\n".join(block["lines"])), start=1):
            rows.append(
                {
                    "source": meta["source"],
                    "number": meta["number"],
                    "status": meta["status"],
                    "article": block["article"],
                    "part": index,
                    "heading": block["heading"],
                    "text": text,
                    "checked_on": date.fromisoformat(meta["checked"]),
                    "source_url": meta["url"],
                }
            )
    return rows


def load_rows(directory: Path = LEGAL_DIR) -> list[dict]:
    rows = []
    for path in sorted(directory.glob("*.txt")):
        rows.extend(parse_act(path))
    for position, row in enumerate(rows):
        row["position"] = position
    return rows


async def sync_legal_texts(db: AsyncSession, directory: Path = LEGAL_DIR) -> int:
    rows = load_rows(directory)
    await db.execute(delete(LegalPassage))
    db.add_all(LegalPassage(**row) for row in rows)
    await db.commit()
    return len(rows)


def stem(word: str) -> str:
    return word[:5] if len(word) >= 6 else word[:4]


SYNONYMS = {stem(word): related for word, related in RELATED.items()}


def query_terms(query: str) -> list[str]:
    terms = []
    for word in WORDS.findall(query.lower()):
        if word in STOP_WORDS:
            continue
        for item in [stem(word), *SYNONYMS.get(stem(word), [])]:
            if item not in terms:
                terms.append(item)
    return terms[:16]


def term_match(term: str, weight: str = ""):
    return LegalPassage.search.op("@@")(func.to_tsquery("simple", f"{term}:*{weight}"))


async def term_weights(db: AsyncSession, terms: list[str]) -> dict[str, float]:
    if not terms:
        return {}
    total = await db.scalar(select(func.count()).select_from(LegalPassage))
    counts = (await db.execute(select(*[func.count().filter(term_match(term)) for term in terms]))).one()
    return {term: min(math.log((total + 1) / (count + 1)), MAX_WEIGHT) for term, count in zip(terms, counts) if count}


async def search_passages(db: AsyncSession, query: str, status: str, limit: int) -> list[LegalPassage]:
    weights = await term_weights(db, query_terms(query))
    if not weights:
        return []
    score = sum(
        case((term_match(term), weight), else_=0) + case((term_match(term, "A"), 2 * weight), else_=0)
        for term, weight in weights.items()
    )
    statement = (
        select(LegalPassage)
        .where(LegalPassage.status == status, score > 0)
        .order_by(score.desc(), LegalPassage.position)
        .limit(limit)
    )
    return list((await db.scalars(statement)).all())


async def has_legal_texts(db: AsyncSession) -> bool:
    return bool(await db.scalar(select(func.count()).select_from(LegalPassage)))

