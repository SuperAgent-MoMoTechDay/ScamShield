"""LangChain LCEL chains for ScamShield Chatbot (2-tier prompts loaded from prompts/*.md)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import Runnable

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"

MODULE_QA_PROMPT_FILES: dict[str, str] = {
    "real-estate": "modules/real_estate_qa.md",
    "fraud": "modules/fraud_qa.md",
    "venture": "modules/venture_qa.md",
    "stock": "modules/stock_qa.md",
    "gold": "modules/gold_qa.md",
    "cashflow": "modules/cashflow_qa.md",
}

_GENERAL_MODULE_HINTS: dict[str, str] = {
    "real-estate": (
        "Người dùng đang trao đổi trong phiên thuộc phân hệ **Thẩm định Bất động sản** (`/real-estate`). "
        "Ưu tiên trả lời trọng tâm về sổ đỏ/sổ hồng, hợp đồng đặt cọc/mua bán nhà đất, 5 nhóm pháp lý "
        "(chủ sở hữu, thế chấp, tranh chấp, quy hoạch, điều kiện chuyển nhượng) và quy trình xác minh trước khi đặt cọc."
    ),
    "fraud": (
        "Người dùng đang trao đổi trong phiên thuộc phân hệ **Kiểm tra hợp đồng & Cảnh báo lừa đảo** (`/fraud-detection`). "
        "Ưu tiên trả lời trọng tâm về điều khoản rủi ro trong hợp đồng đầu tư/góp vốn, lao động/tuyển dụng, thuê nhà "
        "và cách xác minh pháp nhân, mã số thuế, dấu hiệu lừa đảo trước khi ký hoặc chuyển tiền."
    ),
    "venture": (
        "Người dùng đang trao đổi trong phiên thuộc phân hệ **Tư vấn khởi nghiệp & Ý tưởng đầu tư** (`/venture-advisor`). "
        "Ưu tiên trả lời trọng tâm về kiểm chứng ý tưởng vốn nhỏ, chi phí ẩn, mô phỏng Monte Carlo, ngân sách thử nghiệm tối đa "
        "và nhận diện bẫy CTV làm nhiệm vụ/đa cấp/Ponzi."
    ),
    "stock": (
        "Người dùng đang trao đổi trong phiên thuộc phân hệ **Phân tích Cổ phiếu VN50** (`/stock`). "
        "Ưu tiên trả lời trọng tâm về sức khỏe cơ bản 4 trụ cột từ BCTC, rủi ro định lượng (độ êm giá, biến động, VaR/CVaR), "
        "quy tắc lô chẵn 100 cổ phiếu và độ phù hợp với quỹ dự phòng/dòng tiền cá nhân. Không khuyến nghị mua/bán chắc thắng."
    ),
    "gold": (
        "Người dùng đang trao đổi trong phiên thuộc phân hệ **Thị trường Vàng** (`/gold`). "
        "Ưu tiên trả lời trọng tâm về chênh lệch mua–bán (spread), mức tăng để hòa vốn, khung thời gian nắm giữ, "
        "biến động giá vàng và tác động tới thanh khoản/quỹ dự phòng cá nhân."
    ),
    "cashflow": (
        "Người dùng đang trao đổi trong phiên thuộc phân hệ **Hồ sơ Dòng tiền cá nhân**. "
        "Ưu tiên trả lời trọng tâm về 6 chỉ số thu chi – nợ – thanh khoản, quỹ dự phòng 6 tháng, tỷ lệ trả nợ DTI "
        "và hạn mức đầu tư an toàn."
    ),
}


@lru_cache(maxsize=32)
def load_prompt_text(filename: str) -> str:
    """Read and cache a Markdown system prompt from `backend/chatbot/prompts/`."""
    path = PROMPTS_DIR / filename
    return path.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=16)
def load_report_qa_system_prompt(module: str = "generic") -> str:
    """Compose 2-tier system prompt: Base Core (`report_qa_system.md`) + Module Playbook."""
    base_prompt = load_prompt_text("report_qa_system.md")
    module_file = MODULE_QA_PROMPT_FILES.get(module)
    if not module_file:
        return base_prompt
    module_prompt = load_prompt_text(module_file)
    return f"{base_prompt}\n\n{module_prompt}"


def _escape_template_braces(text: str) -> str:
    return text.replace("{", "{{").replace("}", "}}")


def build_report_qa_prompt(module: str = "generic") -> ChatPromptTemplate:
    """ChatPromptTemplate for Function 2: grounded Report Q&A with 10-message history.

    Merges Base Core instructions, module-specific playbook, and `{report_context}`
    into a single system message so OpenAI-compatible proxies that only honor the
    first system message always receive the complete prompt and report context.
    """
    system_prompt = _escape_template_braces(load_report_qa_system_prompt(module))
    combined_system = (
        f"{system_prompt}\n\n"
        "### BỐI CẢNH BÁO CÁO ĐÃ NHẬP (CHỈ DÙNG DỮ LIỆU DƯỚI ĐÂY)\n"
        "{report_context}"
    )
    return ChatPromptTemplate.from_messages(
        [
            ("system", combined_system),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{question}"),
        ]
    )


def build_report_qa_chain(llm: BaseChatModel, module: str = "generic") -> Runnable:
    """Build standard LCEL chain: `report_qa_prompt(module) | llm | StrOutputParser()`."""
    return build_report_qa_prompt(module) | llm | StrOutputParser()


def build_module_router_prompt() -> ChatPromptTemplate:
    """ChatPromptTemplate for optional LLM fallback of Function 1 (module routing)."""
    system_prompt = load_prompt_text("module_router_system.md")
    return ChatPromptTemplate.from_messages(
        [
            SystemMessage(content=system_prompt),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{question}"),
        ]
    )


def build_module_router_chain(llm: BaseChatModel) -> Runnable:
    """Build standard LCEL chain for LLM-assisted module detection."""
    return build_module_router_prompt() | llm | StrOutputParser()


def build_general_assistant_prompt(
    context_module: str | None = None,
) -> ChatPromptTemplate:
    """ChatPromptTemplate for general ScamShield guidance, optionally scoped to a module."""
    system_prompt = load_prompt_text("general_assistant_system.md")
    module_hint = _GENERAL_MODULE_HINTS.get(context_module or "")
    if module_hint:
        system_prompt = (
            f"{system_prompt}\n\n"
            "### NGỮ CẢNH PHÂN HỆ HIỆN TẠI\n"
            f"{module_hint}\n"
            "- Hiện chưa có báo cáo cụ thể nào được đính kèm trong phiên này: hãy trả lời rõ ràng, thiết thực câu hỏi của người dùng "
            "theo đúng nghiệp vụ phân hệ trên, không bịa số liệu thị trường/pháp lý cụ thể, và nhắc ngắn gọn cách tải/chạy phân tích "
            "khi cần thẩm định hồ sơ thực tế."
        )
    return ChatPromptTemplate.from_messages(
        [
            SystemMessage(content=system_prompt),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{question}"),
        ]
    )


def build_general_assistant_chain(
    llm: BaseChatModel,
    context_module: str | None = None,
) -> Runnable:
    """Build standard LCEL chain for general guidance with 10-message memory."""
    return build_general_assistant_prompt(context_module) | llm | StrOutputParser()
