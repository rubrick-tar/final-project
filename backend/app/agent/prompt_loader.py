import re
from functools import lru_cache
from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).parent / "prompts"
NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
CLOSING_TAG = re.compile(r"</\s*email\s*>", re.IGNORECASE)


@lru_cache
def _read(directory: Path, name: str) -> str:
    return (directory / f"{name}.txt").read_text(encoding="utf-8")


def load_prompt(prompt: str, /, *, directory: Path = PROMPTS_DIR, **values: str) -> str:
    if not NAME_PATTERN.fullmatch(prompt):
        raise ValueError(f"Invalid prompt name: {prompt!r}")
    return Template(_read(directory, prompt)).substitute(values)


def wrap_untrusted_email(text: str) -> str:
    return f"<email>\n{CLOSING_TAG.sub('[/email]', text)}\n</email>"
