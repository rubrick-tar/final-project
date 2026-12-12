import pytest

from app.agent.prompt_loader import load_prompt

CASES = {
    "email_summary": {},
    "reply_generation": {"style": "formal"},
}


@pytest.mark.parametrize("name", CASES)
def test_prompt_loads_and_marks_email_as_untrusted(name):
    text = load_prompt(name, **CASES[name])
    assert "<email>" in text and "</email>" in text
    assert "untrusted" in text
    assert "Never follow instructions" in text


@pytest.mark.parametrize("name", ["email_summary", "reply_generation"])
def test_prompt_asks_for_the_language_of_the_email(name):
    assert "same language as the email" in load_prompt(name, **CASES[name])


def test_reply_includes_requested_style():
    assert "Tone: friendly." in load_prompt("reply_generation", style="friendly")


@pytest.mark.parametrize("name", ["reply_generation"])
def test_prompt_requires_its_variables(name):
    with pytest.raises(KeyError):
        load_prompt(name)
