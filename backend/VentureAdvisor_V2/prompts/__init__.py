from pathlib import Path

PROMPT_VERSION = "v2.4"


def read_prompt(name: str) -> str:
    return Path(__file__).with_name(name).read_text(encoding="utf-8").strip()
