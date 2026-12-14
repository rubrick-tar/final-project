from datetime import date

from sqlalchemy import func, select

from app.models import LegalPassage
from app.services import legal
from tests.helpers import login
from tests.test_agent_email_tools import run, script
from tests.test_email_draft import provider

__all__ = ["provider", "script"]

ACT = """source: Test Law
number: 1-X
status: active
checked: 2026-12-14
url: https://example.com/law
structure: articles

Preamble that is dropped.
Стаття 1. First
Body one.
Стаття 2. Second
{Editorial note}
Body two.
"""


def write_act(directory, name, text):
    (directory / name).write_text(text, encoding="utf-8")


def test_parse_act_splits_by_article_and_drops_preamble(tmp_path):
    write_act(tmp_path, "act.txt", ACT)

    rows = legal.parse_act(tmp_path / "act.txt")

    assert [(row["article"], row["heading"]) for row in rows] == [("Стаття 1", "First"), ("Стаття 2", "Second")]
    assert rows[0]["status"] == "active" and rows[0]["checked_on"] == date(2026, 12, 14)


def test_long_article_is_split_into_numbered_parts(tmp_path):
    long_body = "\n".join(f"Рядок {index} " + "а" * 90 for index in range(60))
    write_act(tmp_path, "act.txt", ACT.replace("Body one.", long_body))

    rows = [row for row in legal.parse_act(tmp_path / "act.txt") if row["article"] == "Стаття 1"]

    assert len(rows) > 1 and [row["part"] for row in rows] == list(range(1, len(rows) + 1))
    assert all(len(row["text"]) <= legal.MAX_PART + 200 for row in rows)


def test_points_are_labelled_with_their_section(tmp_path):
    text = ACT.replace("articles", "points").replace("Стаття 1. First", "Розділ I. Загальні\n1. Перший пункт").replace("Стаття 2. Second", "Розділ II. Інші\n1. Другий пункт")
    write_act(tmp_path, "act.txt", text)

    rows = legal.parse_act(tmp_path / "act.txt")

    assert [row["article"] for row in rows] == ["Розділ I, п. 1", "Розділ II, п. 1"]


def test_query_terms_cut_endings_and_drop_filler():
    assert legal.query_terms("Коли можна повернути товар належної якості?") == ["повер", "обмін", "розірв", "това", "належ", "якост"]
    assert legal.query_terms("чи не та") == []


async def test_sync_replaces_rows_and_is_repeatable(session_maker):
    async with session_maker() as db:
        first = await legal.sync_legal_texts(db)
        second = await legal.sync_legal_texts(db)
        count = await db.scalar(select(func.count()).select_from(LegalPassage))

    assert first == second == count > 300


async def ranked(session_maker, query, status="active", limit=5):
    async with session_maker() as db:
        await legal.sync_legal_texts(db)
        return await legal.search_passages(db, query, status, limit)


async def test_search_finds_the_right_acts(session_maker):
    returns = await ranked(session_maker, "обмін товару належної якості протягом чотирнадцяти днів")
    assert any(item.number == "1023-XII" and item.article == "Стаття 9" for item in returns)

    repair = await ranked(session_maker, "гарантійний ремонт технічно складних побутових товарів")
    assert any(item.number == "1251" for item in repair)

    online = await ranked(session_maker, "електронний договір укладення покупець продавець")
    assert any(item.number == "675-VIII" for item in online)

    defects = await ranked(session_maker, "недоліки товару строк виявлення продавець відповідає")
    assert any(item.number == "435-IV" for item in defects)


async def test_search_finds_the_articles_for_everyday_situations(session_maker):
    expected = {
        "повернення товару належної якості 14 днів": ("1023-XII", "Стаття 9"),
        "Товар перестав працювати через місяць після покупки": ("435-IV", "Стаття 680"),
        "недолік товару вимоги споживача безоплатний ремонт заміна": ("1023-XII", "Стаття 8"),
        "право відмови від договору укладеного дистанційно": ("1023-XII", "Стаття 13"),
        "які товари не підлягають обміну": ("172", None),
    }
    for query, (number, article) in expected.items():
        found = await ranked(session_maker, query, limit=6)
        assert any(item.number == number and article in (None, item.article) for item in found), query


async def test_lists_become_their_own_passages(tmp_path):
    text = ACT.replace("articles", "points").replace("Стаття 1. First", "1. Перший").replace("Стаття 2. Second", "ПЕРЕЛІК\nтоварів, що не підлягають обміну\nХарчові продукти")
    write_act(tmp_path, "act.txt", text)

    rows = legal.parse_act(tmp_path / "act.txt")

    assert rows[-1]["article"] == "Перелік" and rows[-1]["heading"] == "товарів, що не підлягають обміну"


async def test_search_keeps_statuses_apart(session_maker):
    active = await ranked(session_maker, "обмін товару належної якості", "active")
    pending = await ranked(session_maker, "обмін товару належної якості", "pending")

    assert active and all(item.status == "active" for item in active)
    assert pending and all(item.status == "pending" for item in pending)


async def test_search_with_no_match_or_no_words_is_empty(session_maker):
    assert await ranked(session_maker, "zzzz qqqq") == []
    assert await ranked(session_maker, "?! 12") == []


async def test_tool_returns_passages_with_sources(client, session_maker, script):
    _, headers = await login(client)
    async with session_maker() as db:
        await legal.sync_legal_texts(db)

    result = await run(client, headers, script, "search_legal_texts", query="повернення товару належної якості")

    first = result["passages"][0]
    assert {"source", "number", "article", "text", "status", "url", "checked_on"} <= set(first)
    assert len(result["passages"]) <= legal_limit()


def legal_limit():
    from app.agent.tools.legal_tools import IN_FORCE_LIMIT, PENDING_LIMIT

    return IN_FORCE_LIMIT + PENDING_LIMIT


async def test_tool_tells_when_the_base_is_empty_or_nothing_matches(client, session_maker, script):
    _, headers = await login(client)
    assert (await run(client, headers, script, "search_legal_texts", query="повернення")).startswith("The legal text base is empty")

    async with session_maker() as db:
        await legal.sync_legal_texts(db)
    assert (await run(client, headers, script, "search_legal_texts", query="zzzz")).startswith("No matching passage")
