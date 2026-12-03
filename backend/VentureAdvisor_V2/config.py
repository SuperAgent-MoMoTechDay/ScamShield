import os
from dataclasses import dataclass
from backend.document_extractor.ocr_llm import OCR_API_BASE_URL
from backend.document_extractor.summarize import DEEPSEEK_API_URL, DEEPSEEK_MODEL


@dataclass(frozen=True)
class Config:
    deepseek_base: str
    deepseek_model: str
    deepseek_key: str
    sol_base: str
    sol_model: str
    sol_key: str
    timeout: int = 600
    max_active: int = 2
    max_daily: int = 20
    max_tokens: int = 16000
    web_max_tokens: int = 32000


def settings() -> Config:
    return Config(
        deepseek_base=DEEPSEEK_API_URL.removesuffix("/chat/completions"),
        deepseek_model=DEEPSEEK_MODEL,
        deepseek_key=os.getenv("LLM_API_KEY", ""),
        sol_base=OCR_API_BASE_URL,
        sol_model="gpt-6.2-sol",
        sol_key=os.getenv("OPENAI_API_KEY", ""),
    )
