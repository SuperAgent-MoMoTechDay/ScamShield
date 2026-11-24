from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import date
import json
from pathlib import Path
from typing import Any
import unicodedata

DEFAULT_CONFIG_PATH = Path(__file__).resolve().with_name("rule_config.json")


@dataclass
class TriggeredRule:
    rule_id: str
    severity: str
    title: str
    detail: str
    evidence_fields: list[str] = field(default_factory=list)
    verification_item: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "evidence_fields": list(self.evidence_fields),
        }


def load_rule_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def to_dict(data: Any) -> dict[str, Any]:
    if is_dataclass(data) and not isinstance(data, type):
        return asdict(data)
    if isinstance(data, dict):
        return data
    raise TypeError(f"Expected dict or dataclass analysis object, got {type(data).__name__}")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFC", str(value)).strip().lower()
    return " ".join(text.split())


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return False


def parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def contains_any_keyword(text: Any, keywords: list[str]) -> bool:
    norm = normalize_text(text)
    if not norm:
        return False
    return any(normalize_text(kw) in norm for kw in keywords)
